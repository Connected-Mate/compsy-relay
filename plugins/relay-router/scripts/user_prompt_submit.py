#!/usr/bin/env python3
"""Codex hook: add a non-authoritative Relay route recommendation.

This hook deliberately cannot mutate the user prompt or model.  It imports the
project-local router only when the plugin is run from this source checkout.  It
does not log prompts and exits silently if the surrounding lab is unavailable.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def _project_root() -> Path | None:
    explicit = os.environ.get("RELAY_PROJECT_ROOT")
    if explicit:
        root = Path(explicit)
        if (root / "src" / "prompt_router").is_dir():
            return root

    plugin_root = os.environ.get("PLUGIN_ROOT")
    if plugin_root:
        plugin_path = Path(plugin_root).resolve()
        for candidate in (plugin_path, *plugin_path.parents):
            if (candidate / "src" / "prompt_router").is_dir():
                return candidate
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return 0

    prompt = event.get("prompt") or event.get("user_prompt") or ""
    if not isinstance(prompt, str) or not prompt.strip():
        return 0

    root = _project_root()
    if root is None:
        return 0

    try:
        sys.path.insert(0, str(root / "src"))
        from prompt_router.classifier import apply_preference, classify
        from prompt_router.config import load_config

        config = load_config(root / "config" / "router.toml")
        decision = apply_preference(classify(prompt, config), config["policy"]["mode"])
        model = config["targets"]["codex"]["models"][decision.tier]
    except Exception:  # Hooks must fail open and never block a user prompt.
        return 0

    advice = (
        "Relay advisory only — the original prompt and current model remain unchanged. "
        f"Detected {decision.task_kind}; suggested tier: {decision.tier} ({model}). "
        "Use the project-local `bin/relay plan codex` command to inspect or override the route."
    )
    output = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": advice,
        }
    }
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
