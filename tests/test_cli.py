import contextlib
import io
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from prompt_router.cli import _execution_environment, _invocation_for_execution, main
from prompt_router.config import DEFAULT_CONFIG_PATH, load_config
from prompt_router.engine import build_plan


class CliTests(unittest.TestCase):
    def _run(self, *argv: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(list(argv))
        return code, stdout.getvalue(), stderr.getvalue()

    def test_options_before_prompt_are_supported_and_json_is_redacted(self):
        code, stdout, stderr = self._run("plan", "codex", "--json", "Rename", "a", "variable.")
        self.assertEqual(code, 0, stderr)
        plan = json.loads(stdout)
        self.assertEqual(plan["prompt"]["text"], "<redacted>")
        self.assertTrue(plan["prompt"]["text_redacted"])
        self.assertIn("<prompt redacted:", plan["invocation"][-1])

    def test_show_prompt_requires_explicit_opt_in(self):
        code, stdout, stderr = self._run("plan", "codex", "--json", "--show-prompt", "Rename", "a", "variable.")
        self.assertEqual(code, 0, stderr)
        plan = json.loads(stdout)
        self.assertIn("Rename a variable.", plan["prompt"]["text"])

    def test_execute_option_before_prompt_reaches_subprocess(self):
        with (
            patch("prompt_router.cli.shutil.which", return_value="/usr/bin/codex"),
            patch("prompt_router.cli.subprocess.run", return_value=SimpleNamespace(returncode=0)) as run,
        ):
            code, _stdout, stderr = self._run("run", "codex", "--execute", "Explain", "this", "error?")
        self.assertEqual(code, 0, stderr)
        invocation = run.call_args.args[0]
        self.assertEqual(invocation[:3], ["codex", "--model", "gpt-5.4-mini"])
        self.assertIn("Explain this error?", invocation[-1])

    def test_unknown_flag_is_not_silently_added_to_prompt(self):
        with self.assertRaises(SystemExit) as exited:
            main(["plan", "codex", "--not-a-real-option", "hello"])
        self.assertEqual(exited.exception.code, 2)

    def test_isolated_codex_environment_removes_provider_credentials_and_proxies(self):
        config = load_config()
        with patch.dict(
            os.environ,
            {
                "OPENAI_API_KEY": "should-not-inherit",
                "ANTHROPIC_API_KEY": "should-not-inherit",
                "HTTPS_PROXY": "http://proxy.invalid:8080",
            },
            clear=False,
        ):
            environment = _execution_environment("codex", config)
        self.assertIsNotNone(environment)
        for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "HTTPS_PROXY"):
            self.assertNotIn(name, environment)

    def test_claude_execution_attaches_only_project_local_hook_settings(self):
        config = load_config()
        plan = build_plan("claude", "Explain this error?", config)
        invocation = _invocation_for_execution(plan, DEFAULT_CONFIG_PATH.parents[1])
        self.assertEqual(
            invocation[:5],
            [
                "claude",
                "--setting-sources",
                "project",
                "--settings",
                str(DEFAULT_CONFIG_PATH.parents[1] / "integrations" / "claude-code" / "settings.json"),
            ],
        )
        self.assertIn("--model", invocation)
