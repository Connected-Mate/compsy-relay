import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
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
        self.assertEqual(invocation[:3], ["codex", "--model", "gpt-5.6-luna"])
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

    def test_models_recommendation_command_emits_machine_readable_catalog_data(self):
        overview = {
            "catalog": {"runtime": "Ollama on a direct loopback endpoint", "purpose": "local helpers only"},
            "models": [],
            "runtime": {"reachable": False, "installed_models": [], "error": "not running"},
            "recommendation": {
                "host": {"system": "darwin", "machine": "arm64", "memory_gib": 16},
                "selected": {"id": "qwen3:1.7b", "recommendation": "Use as a conservative trial."},
                "fits_recommendation": True,
                "warning": "A starting point only.",
            },
            "important_limit": "Never substitutes a provider model.",
        }
        with patch("prompt_router.cli.local_model_overview", return_value=overview) as local_model_overview:
            code, stdout, stderr = self._run("models", "recommend", "--memory-gib", "16", "--json")

        self.assertEqual(code, 0, stderr)
        self.assertEqual(json.loads(stdout)["recommendation"]["selected"]["id"], "qwen3:1.7b")
        local_model_overview.assert_called_once()
        self.assertEqual(local_model_overview.call_args.args[1], 16)

    def test_models_install_is_a_preview_without_explicit_execute(self):
        overview = {
            "recommendation": {"selected": {"id": "qwen3:4b"}},
            "runtime": {"installed_models": []},
        }
        with (
            patch("prompt_router.cli.local_model_overview", return_value=overview),
            patch("prompt_router.cli.subprocess.run") as run,
        ):
            code, stdout, stderr = self._run("models", "install", "qwen3:4b", "--json")

        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertFalse(payload["installed"])
        self.assertFalse(payload["will_execute"])
        run.assert_not_called()

    def test_models_install_runs_the_project_local_installer_only_after_execute(self):
        overview = {
            "recommendation": {"selected": {"id": "qwen3:4b"}},
            "runtime": {"installed_models": []},
        }
        with (
            patch("prompt_router.cli.local_model_overview", return_value=overview),
            patch("prompt_router.cli.subprocess.run", return_value=SimpleNamespace(returncode=0)) as run,
        ):
            code, _stdout, stderr = self._run("models", "install", "qwen3:4b", "--execute")

        self.assertEqual(code, 0, stderr)
        self.assertEqual(run.call_args.args[0][-1], "qwen3:4b")
        self.assertTrue(run.call_args.args[0][0].endswith("bin/pull-local-model"))
        self.assertFalse(run.call_args.kwargs["check"])

    def test_provider_models_codex_discovery_marks_configured_candidates_without_a_turn(self):
        discovery = {
            "source": "codex-app-server/model-list",
            "models": [
                {"id": "gpt-5.6-luna", "model": "gpt-5.6-luna"},
                {"id": "gpt-5.6-terra", "model": "gpt-5.6-terra"},
                {"id": "gpt-5.6-sol", "model": "gpt-5.6-sol"},
            ],
            "invalid_protocol_lines": 0,
            "limitation": "No model turn was started.",
        }
        with patch("prompt_router.cli.discover_models", return_value=discovery) as discover:
            code, stdout, stderr = self._run("provider-models", "codex", "--discover", "--json")

        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["discovery"]["status"], "completed")
        self.assertTrue(all(payload["discovery"]["candidate_listed"].values()))
        discover.assert_called_once()

    def test_provider_models_claude_does_not_spend_a_request_to_probe_aliases(self):
        code, stdout, stderr = self._run("provider-models", "claude", "--discover", "--json")

        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["discovery"]["status"], "not-implemented")
        self.assertIn("will not spend", payload["discovery"]["limitation"])

    def test_headless_invocations_use_bounded_target_specific_surfaces(self):
        config = load_config()
        root = DEFAULT_CONFIG_PATH.parents[1]
        codex = build_plan("codex", "Explain this error?", config)
        claude = build_plan("claude", "Explain this error?", config)

        codex_invocation = _invocation_for_execution(codex, root, headless=True)
        claude_invocation = _invocation_for_execution(claude, root, headless=True, max_budget_usd=0.25)

        self.assertEqual(codex_invocation[:6], ["codex", "exec", "--ephemeral", "--json", "--model", "gpt-5.6-luna"])
        self.assertIn("--print", claude_invocation)
        self.assertIn("--no-session-persistence", claude_invocation)
        self.assertIn("--output-format", claude_invocation)
        self.assertIn("json", claude_invocation)
        self.assertEqual(claude_invocation[claude_invocation.index("--max-budget-usd") + 1], "0.25")

    def test_recording_requires_headless_execution_and_pair_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            record_path = os.path.join(temporary, "runs.jsonl")
            code, _stdout, stderr = self._run("run", "codex", "--execute", "--record", record_path, "Explain this error?")
            self.assertEqual(code, 2)
            self.assertIn("--record requires --headless", stderr)

            code, _stdout, stderr = self._run(
                "run", "codex", "--execute", "--headless", "--record", record_path, "Explain this error?"
            )
        self.assertEqual(code, 2)
        self.assertIn("--record requires both --task-id and --condition", stderr)

    def test_headless_record_runs_the_codex_exec_surface_and_persists_no_prompt(self):
        completed = SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                {
                    "type": "turn.completed",
                    "model": "gpt-5.6-luna",
                    "usage": {"input_tokens": 11, "output_tokens": 4, "total_tokens": 15},
                    "message": "RAW_PROMPT_MUST_NOT_BE_WRITTEN",
                }
            ),
            stderr="",
        )
        with tempfile.TemporaryDirectory() as temporary:
            record_path = os.path.join(temporary, "runs.jsonl")
            with (
                patch("prompt_router.cli.shutil.which", return_value="/usr/bin/codex"),
                patch("prompt_router.cli.subprocess.run", return_value=completed) as run,
            ):
                code, _stdout, stderr = self._run(
                    "run",
                    "codex",
                    "--execute",
                    "--headless",
                    "--record",
                    record_path,
                    "--task-id",
                    "opaque-cli-test",
                    "--condition",
                    "relay",
                    "--quality-passed",
                    "Explain this error?",
                )
            written = Path(record_path).read_text(encoding="utf-8")

        self.assertEqual(code, 0, stderr)
        invocation = run.call_args.args[0]
        self.assertEqual(invocation[:4], ["codex", "exec", "--ephemeral", "--json"])
        self.assertTrue(run.call_args.kwargs["capture_output"])
        self.assertIn('"task_id": "opaque-cli-test"', written)
        self.assertNotIn("RAW_PROMPT_MUST_NOT_BE_WRITTEN", written)
