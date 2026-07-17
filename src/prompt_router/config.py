from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "router.toml"


class ConfigError(ValueError):
    """Raised when a routing configuration cannot safely be used."""


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = Path(path) if path else DEFAULT_CONFIG_PATH
    try:
        with config_path.open("rb") as handle:
            config = tomllib.load(handle)
    except FileNotFoundError as exc:
        raise ConfigError(f"Configuration not found: {config_path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {config_path}: {exc}") from exc

    _validate(config, config_path)
    return config


def project_root_for_config(path: str | Path) -> Path:
    """Resolve the project boundary associated with a configuration file.

    The source checkout convention is `project/config/router.toml`.  Keeping
    this resolution tied to the selected config means an installed console
    script can still operate on a cloned, project-local lab without putting its
    state beside the Python package in site-packages.
    """
    config_path = Path(path).resolve()
    if config_path.parent.name == "config":
        return config_path.parent.parent
    return config_path.parent


def _validate(config: dict[str, Any], config_path: Path) -> None:
    if not isinstance(config, dict):
        raise ConfigError(f"{config_path}: the TOML root must be a table")
    for key in ("policy", "local_model", "targets", "routing"):
        if not isinstance(config.get(key), dict):
            raise ConfigError(f"{config_path}: missing [{key}] table")

    policy = config["policy"]
    if policy.get("mode") not in {"economy", "balanced", "quality"}:
        raise ConfigError("policy.mode must be economy, balanced, or quality")
    if policy.get("enhancer") not in {"off", "heuristic", "local"}:
        raise ConfigError("policy.enhancer must be off, heuristic, or local")
    if not isinstance(policy.get("local_prompt_processing_allowed"), bool):
        raise ConfigError("policy.local_prompt_processing_allowed must be true or false")
    max_chars = policy.get("max_prompt_chars_for_local_model")
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or max_chars <= 0:
        raise ConfigError("policy.max_prompt_chars_for_local_model must be a positive integer")

    local_model = config["local_model"]
    if not isinstance(local_model.get("base_url"), str) or not local_model["base_url"]:
        raise ConfigError("local_model.base_url must be a non-empty URL string")
    if not isinstance(local_model.get("model"), str) or not local_model["model"].strip():
        raise ConfigError("local_model.model must be a non-empty string")
    timeout = local_model.get("timeout_seconds")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0 or timeout > 120:
        raise ConfigError("local_model.timeout_seconds must be a number between 0 and 120")

    for target in ("codex", "claude"):
        entry = config["targets"].get(target)
        if not isinstance(entry, dict):
            raise ConfigError(f"targets.{target} is required")
        command = entry.get("command")
        if command != target:
            raise ConfigError(f"targets.{target}.command must be exactly '{target}'")
        models = entry.get("models")
        if not isinstance(models, dict) or any(not models.get(tier) for tier in ("economy", "balanced", "quality")):
            raise ConfigError(f"targets.{target}.models requires economy, balanced, and quality")
        if any(not isinstance(models[tier], str) or not models[tier].strip() for tier in ("economy", "balanced", "quality")):
            raise ConfigError(f"targets.{target}.models must contain non-empty strings")

    routing = config["routing"]
    for key in ("security_keywords", "architecture_keywords", "simple_keywords"):
        values = routing.get(key)
        if not isinstance(values, list) or not values or not all(isinstance(value, str) and value for value in values):
            raise ConfigError(f"routing.{key} must be a non-empty list of strings")

    execution = config.get("execution", {})
    if not isinstance(execution, dict):
        raise ConfigError("execution must be a table when present")
    if "isolate_codex_state" in execution and not isinstance(execution["isolate_codex_state"], bool):
        raise ConfigError("execution.isolate_codex_state must be true or false")
    if "sanitize_environment" in execution and not isinstance(execution["sanitize_environment"], bool):
        raise ConfigError("execution.sanitize_environment must be true or false")
    state_dir = execution.get("codex_state_dir", ".state/codex-home")
    state_path = Path(state_dir) if isinstance(state_dir, str) else None
    if (
        state_path is None
        or not state_dir
        or state_path.is_absolute()
        or ".." in state_path.parts
        or not state_path.parts
        or state_path.parts[0] != ".state"
    ):
        raise ConfigError("execution.codex_state_dir must be a relative path under .state in the Relay project")


def target_config(config: dict[str, Any], target: str) -> dict[str, Any]:
    try:
        return config["targets"][target]
    except KeyError as exc:
        raise ConfigError(f"Unknown target: {target}") from exc
