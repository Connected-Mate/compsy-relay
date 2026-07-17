import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from prompt_router.config import DEFAULT_CONFIG_PATH


ROOT = DEFAULT_CONFIG_PATH.parents[1]


class HookTests(unittest.TestCase):
    def _run_hook(self, script: Path, environment: dict[str, str]) -> dict:
        process = subprocess.run(
            [sys.executable, str(script)],
            input=json.dumps({"prompt": "Design an authentication migration with a rollback plan."}),
            text=True,
            capture_output=True,
            env={**os.environ, **environment},
            check=True,
        )
        self.assertEqual(process.stderr, "")
        return json.loads(process.stdout)

    def test_codex_hook_is_advisory(self):
        plugin = ROOT / "plugins" / "relay-router"
        result = self._run_hook(plugin / "scripts" / "user_prompt_submit.py", {"PLUGIN_ROOT": str(plugin)})
        context = result["hookSpecificOutput"]["additionalContext"]
        self.assertIn("original prompt and current model remain unchanged", context)
        self.assertIn("quality", context)

    def test_claude_hook_is_advisory(self):
        script = ROOT / "integrations" / "claude-code" / "hooks" / "user_prompt_submit.py"
        result = self._run_hook(script, {"RELAY_PROJECT_ROOT": str(ROOT)})
        context = result["hookSpecificOutput"]["additionalContext"]
        self.assertIn("no prompt/model mutation occurred", context)
        self.assertIn("quality", context)
