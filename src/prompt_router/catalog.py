"""Local-model catalogue and loopback-only runtime inspection.

The catalogue deliberately describes *helper* models only.  These models can
classify or structure a prompt locally; they are never substituted for Codex or
Claude provider models.  Keeping this distinction in code makes the UI less
likely to imply that downloading a Qwen model changes a user's provider plan.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import tomllib
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .config import PROJECT_ROOT


CATALOG_PATH = PROJECT_ROOT / "config" / "local-model-profiles.toml"
_GIB = 1024**3
_MAX_TAGS_RESPONSE_BYTES = 256_000


class CatalogError(ValueError):
    """Raised when the project-local local-model catalogue is malformed."""


class _NoRedirect(HTTPRedirectHandler):
    """Do not let a loopback check follow a redirect to a network host."""

    def redirect_request(self, request: Request, fp: Any, code: int, message: str, headers: Any, newurl: str) -> None:
        return None


def load_local_catalog(path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate the static, versioned helper-model catalogue."""
    catalog_path = Path(path) if path else CATALOG_PATH
    try:
        with catalog_path.open("rb") as handle:
            catalog = tomllib.load(handle)
    except FileNotFoundError as exc:
        raise CatalogError(f"Local-model catalogue not found: {catalog_path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise CatalogError(f"Invalid local-model catalogue {catalog_path}: {exc}") from exc

    metadata = catalog.get("catalog")
    models = catalog.get("models")
    if not isinstance(metadata, dict) or not isinstance(models, dict) or not models:
        raise CatalogError("Local-model catalogue requires [catalog] and at least one [models.*] profile")

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    required = ("id", "role", "recommended_memory_gib", "download_note", "recommendation")
    for key, raw_profile in models.items():
        if not isinstance(key, str) or not isinstance(raw_profile, dict):
            raise CatalogError("Every local-model profile must be a TOML table")
        if any(not isinstance(raw_profile.get(field), str) or not raw_profile[field].strip() for field in ("id", "role", "download_note", "recommendation")):
            raise CatalogError(f"Local-model profile {key} has a missing text field")
        memory = raw_profile.get("recommended_memory_gib")
        rank = raw_profile.get("rank")
        if isinstance(memory, bool) or not isinstance(memory, int) or memory <= 0:
            raise CatalogError(f"Local-model profile {key}.recommended_memory_gib must be a positive integer")
        if isinstance(rank, bool) or not isinstance(rank, int) or rank <= 0:
            raise CatalogError(f"Local-model profile {key}.rank must be a positive integer")
        platforms = raw_profile.get("platforms", [])
        if not isinstance(platforms, list) or not all(isinstance(item, str) and item.strip() for item in platforms):
            raise CatalogError(f"Local-model profile {key}.platforms must be a list of non-empty strings")
        model_id = raw_profile["id"].strip()
        if model_id in seen_ids:
            raise CatalogError(f"Local-model catalogue contains duplicate model id {model_id!r}")
        seen_ids.add(model_id)
        normalized.append(
            {
                "key": key,
                "id": model_id,
                "role": raw_profile["role"].strip(),
                "recommended_memory_gib": memory,
                "download_note": raw_profile["download_note"].strip(),
                "recommendation": raw_profile["recommendation"].strip(),
                "rank": rank,
                "license_note": str(raw_profile.get("license_note", "Review the upstream model terms before redistribution.")).strip(),
                "platforms": platforms,
            }
        )

    if not isinstance(metadata.get("runtime"), str) or not metadata["runtime"].strip():
        raise CatalogError("local-model catalogue [catalog].runtime must be non-empty text")
    return {
        "runtime": metadata["runtime"].strip(),
        "purpose": str(metadata.get("purpose", "Local helper models only.")).strip(),
        "models": sorted(normalized, key=lambda profile: (profile["rank"], profile["id"])),
    }


def profile_for_id(catalog: dict[str, Any], model_id: str) -> dict[str, Any] | None:
    """Return the explicitly catalogued profile for an Ollama model tag."""
    return next((profile for profile in catalog["models"] if profile["id"] == model_id), None)


def detect_memory_gib() -> int | None:
    """Return a conservative whole-GiB RAM estimate without installing tools."""
    try:
        if platform.system() == "Darwin":
            completed = subprocess.run(
                ["sysctl", "-n", "hw.memsize"],
                check=False,
                capture_output=True,
                text=True,
                timeout=1,
            )
            if completed.returncode == 0:
                return max(1, int(int(completed.stdout.strip()) // _GIB))
        if hasattr(os, "sysconf"):
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            return max(1, int((pages * page_size) // _GIB))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return None


def host_summary(memory_gib: int | None = None) -> dict[str, Any]:
    """Expose portable hardware facts for a recommendation, never as a fit guarantee."""
    detected = detect_memory_gib() if memory_gib is None else memory_gib
    if isinstance(detected, bool) or not isinstance(detected, int) or detected <= 0:
        detected = None
    return {
        "system": platform.system().lower() or "unknown",
        "machine": platform.machine().lower() or "unknown",
        "memory_gib": detected,
    }


def recommend_profile(catalog: dict[str, Any], memory_gib: int | None = None) -> dict[str, Any]:
    """Choose the largest conservative profile whose recommendation fits RAM.

    This is deliberately an installation recommendation, not a quality claim.
    Context length, active applications, and GPU memory can still make a model
    unsuitable, so callers must retain the explanatory warning.
    """
    host = host_summary(memory_gib)
    available = host["memory_gib"]
    profiles = catalog["models"]
    fitting = [profile for profile in profiles if available is not None and profile["recommended_memory_gib"] <= available]
    # Prefer the earliest catalogue profile when two options need the same
    # memory.  Gemma is deliberately an alternative evaluation, not an
    # automatic fallback over the Qwen profile used by this lab.
    selected = max(fitting, key=lambda profile: (profile["recommended_memory_gib"], -profile["rank"])) if fitting else profiles[0]
    return {
        "host": host,
        "selected": selected,
        "fits_recommendation": bool(fitting),
        "warning": (
            "No profile has a conservative recommendation for the detected memory; use heuristic mode or test the smallest profile."
            if not fitting
            else "This is a conservative starting point, not a performance or quality guarantee."
        ),
    }


def _validated_loopback_endpoint(base_url: str) -> str:
    parsed = urlparse(base_url.rstrip("/"))
    try:
        port = parsed.port
    except ValueError:
        port = None
    if (
        parsed.scheme != "http"
        or parsed.hostname not in {"127.0.0.1", "::1"}
        or parsed.username is not None
        or parsed.password is not None
        or port is None
        or not 1 <= port <= 65535
        or parsed.path not in {"", "/"}
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        raise CatalogError("Local runtime endpoint is not a direct loopback HTTP URL")
    return f"{base_url.rstrip('/')}/api/tags"


def local_runtime_status(base_url: str) -> dict[str, Any]:
    """Read only `/api/tags` from the configured loopback runtime.

    Proxy inheritance and redirects are explicitly disabled.  This function
    never starts a runtime, pulls a model, or contacts an external registry.
    """
    result: dict[str, Any] = {
        "endpoint": base_url,
        "reachable": False,
        "installed_models": [],
        "error": None,
    }
    try:
        tags_url = _validated_loopback_endpoint(base_url)
        opener = build_opener(ProxyHandler({}), _NoRedirect())
        with opener.open(Request(tags_url, method="GET"), timeout=1.5) as response:
            raw = response.read(_MAX_TAGS_RESPONSE_BYTES + 1)
        if len(raw) > _MAX_TAGS_RESPONSE_BYTES:
            raise CatalogError("Local runtime tags response exceeded the safety limit")
        decoded = json.loads(raw.decode("utf-8"))
        models = decoded.get("models")
        if not isinstance(models, list):
            raise CatalogError("Local runtime returned an invalid tags response")
        names = sorted(
            {
                item.get("name")
                for item in models
                if isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"].strip()
            }
        )
        result["reachable"] = True
        result["installed_models"] = names
    except (CatalogError, URLError, OSError, TimeoutError, UnicodeDecodeError, ValueError) as exc:
        result["error"] = str(exc)
    return result


def local_model_overview(
    config: dict[str, Any],
    memory_gib: int | None = None,
    *,
    catalog_path: str | Path | None = None,
) -> dict[str, Any]:
    """Build the safe, human- and machine-readable `relay models` response."""
    catalog = load_local_catalog(catalog_path)
    runtime = local_runtime_status(config["local_model"]["base_url"])
    configured = config["local_model"]["model"]
    installed = set(runtime["installed_models"])
    recommendation = recommend_profile(catalog, memory_gib)
    models = [
        {
            **profile,
            "installed": profile["id"] in installed,
            "configured": profile["id"] == configured,
        }
        for profile in catalog["models"]
    ]
    return {
        "catalog": {"runtime": catalog["runtime"], "purpose": catalog["purpose"]},
        "models": models,
        "runtime": runtime,
        "recommendation": recommendation,
        "important_limit": "A local helper model only classifies or structures prompts. It does not replace Codex or Claude provider models.",
    }
