#!/usr/bin/env python3
"""Claude Code hook that emits Relay advice without mutating the user prompt."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return 0
    prompt = event.get("prompt") or ""
    root_value = os.environ.get("RELAY_PROJECT_ROOT")
    if not isinstance(prompt, str) or not prompt.strip() or not root_value:
        return 0

    try:
        root = Path(root_value).resolve()
        sys.path.insert(0, str(root / "src"))
        from prompt_router.classifier import apply_preference, classify
        from prompt_router.config import load_config

        config = load_config(root / "config" / "router.toml")
        decision = apply_preference(classify(prompt, config), config["policy"]["mode"])
        model = config["targets"]["claude"]["models"][decision.tier]
    except Exception:  # Fail open: a convenience hook must never block Claude.
        return 0

    message = (
        "Relay advisory only — no prompt/model mutation occurred. "
        f"Suggested tier: {decision.tier} ({model}); task: {decision.task_kind}. "
        "For a routed first turn, review `bin/relay plan claude` first."
    )
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit",
                    "additionalContext": message,
                }
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
