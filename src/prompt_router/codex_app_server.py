"""Small, version-tolerant Codex App Server client for model discovery.

This is intentionally limited to the documented `initialize` and `model/list`
methods.  It does not send a user prompt, start a turn, copy credentials, or
attempt to impersonate Codex's native interactive UI.  A future persistent
router can build on the same official App Server surface for per-turn routing.
"""

from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
from typing import Any


class AppServerError(RuntimeError):
    """Raised when the local Codex App Server cannot provide a model catalogue."""


def _reader(stream: Any, messages: queue.Queue[dict[str, Any]], invalid_lines: queue.Queue[str]) -> None:
    for raw_line in iter(stream.readline, ""):
        line = raw_line.strip()
        if not line:
            continue
        try:
            decoded = json.loads(line)
        except json.JSONDecodeError:
            invalid_lines.put(line[:240])
            continue
        if isinstance(decoded, dict):
            messages.put(decoded)


def _request(
    process: subprocess.Popen[str],
    messages: queue.Queue[dict[str, Any]],
    request_id: int,
    method: str,
    params: dict[str, Any],
    timeout_seconds: float,
) -> dict[str, Any]:
    if process.stdin is None:
        raise AppServerError("Codex App Server stdin is unavailable")
    process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}) + "\n")
    process.stdin.flush()
    deadline = time.monotonic() + timeout_seconds
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AppServerError(f"Timed out waiting for Codex App Server {method}")
        try:
            message = messages.get(timeout=min(remaining, 0.2))
        except queue.Empty:
            if process.poll() is not None:
                raise AppServerError(f"Codex App Server exited before replying to {method}")
            continue
        if message.get("id") != request_id:
            # Notifications such as remoteControl/status/changed are expected
            # during initialize and do not affect this narrow discovery flow.
            continue
        error = message.get("error")
        if error:
            detail = error.get("message") if isinstance(error, dict) else str(error)
            raise AppServerError(f"Codex App Server {method} failed: {detail}")
        result = message.get("result")
        if not isinstance(result, dict):
            raise AppServerError(f"Codex App Server {method} returned an invalid result")
        return result


def _notify_initialized(process: subprocess.Popen[str]) -> None:
    if process.stdin is None:
        raise AppServerError("Codex App Server stdin is unavailable")
    process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "initialized"}) + "\n")
    process.stdin.flush()


def _normalise_model(raw: dict[str, Any]) -> dict[str, Any] | None:
    model_id = raw.get("id")
    model = raw.get("model")
    if not isinstance(model_id, str) or not model_id.strip() or not isinstance(model, str) or not model.strip():
        return None
    efforts = raw.get("supportedReasoningEfforts")
    normalized_efforts = [
        item.get("reasoningEffort")
        for item in efforts
        if isinstance(item, dict) and isinstance(item.get("reasoningEffort"), str)
    ] if isinstance(efforts, list) else []
    service_tiers = raw.get("serviceTiers")
    normalized_tiers = [
        item.get("id")
        for item in service_tiers
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    ] if isinstance(service_tiers, list) else []
    return {
        "id": model_id,
        "model": model,
        "display_name": raw.get("displayName") if isinstance(raw.get("displayName"), str) else model_id,
        "is_default": bool(raw.get("isDefault", False)),
        "hidden": bool(raw.get("hidden", False)),
        "default_reasoning_effort": raw.get("defaultReasoningEffort") if isinstance(raw.get("defaultReasoningEffort"), str) else None,
        "supported_reasoning_efforts": normalized_efforts,
        "service_tiers": normalized_tiers,
    }


def discover_models(
    command: str,
    environment: dict[str, str] | None,
    *,
    timeout_seconds: float = 5.0,
) -> dict[str, Any]:
    """Discover current Codex model metadata via its local App Server.

    This runs no model turn.  The returned list is an account/client catalogue
    signal, not a promise that a later authenticated execution will succeed or
    that the service will not reroute a request.
    """
    if timeout_seconds <= 0:
        raise AppServerError("App Server timeout must be positive")
    try:
        process = subprocess.Popen(
            [command, "app-server", "--stdio"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=environment,
        )
    except FileNotFoundError as exc:
        raise AppServerError(f"Codex command not found: {command}") from exc

    messages: queue.Queue[dict[str, Any]] = queue.Queue()
    invalid_lines: queue.Queue[str] = queue.Queue()
    try:
        if process.stdout is None:
            raise AppServerError("Codex App Server stdout is unavailable")
        threading.Thread(target=_reader, args=(process.stdout, messages, invalid_lines), daemon=True).start()
        _request(
            process,
            messages,
            1,
            "initialize",
            {
                "clientInfo": {"name": "compsy-relay", "version": "0.3.0"},
                "capabilities": {"experimentalApi": True},
            },
            timeout_seconds,
        )
        _notify_initialized(process)

        cursor: str | None = None
        models: list[dict[str, Any]] = []
        request_id = 2
        while True:
            params: dict[str, Any] = {"limit": 100, "includeHidden": False}
            if cursor is not None:
                params["cursor"] = cursor
            result = _request(process, messages, request_id, "model/list", params, timeout_seconds)
            request_id += 1
            data = result.get("data")
            if not isinstance(data, list):
                raise AppServerError("Codex App Server model/list returned no model array")
            models.extend(normalized for item in data if isinstance(item, dict) and (normalized := _normalise_model(item)) is not None)
            next_cursor = result.get("nextCursor")
            if next_cursor is None:
                break
            if not isinstance(next_cursor, str) or not next_cursor or next_cursor == cursor:
                raise AppServerError("Codex App Server returned an invalid model-list cursor")
            cursor = next_cursor
        return {
            "source": "codex-app-server/model-list",
            "models": models,
            "invalid_protocol_lines": invalid_lines.qsize(),
            "limitation": "Discovery starts no model turn. It does not prove provider authentication, future model availability, actual routing, or token savings.",
        }
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=1)
