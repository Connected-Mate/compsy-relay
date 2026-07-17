import unittest
import copy

from prompt_router.cli import _execution_environment
from prompt_router.config import DEFAULT_CONFIG_PATH, load_config


class IsolationTests(unittest.TestCase):
    def test_codex_environment_is_project_local(self):
        env = _execution_environment("codex", load_config())
        root = DEFAULT_CONFIG_PATH.parents[1]
        self.assertIsNotNone(env)
        self.assertEqual(env["CODEX_HOME"], str(root / ".state" / "codex-home"))
        self.assertEqual(env["CODEX_SQLITE_HOME"], str(root / ".state" / "codex-home" / "sqlite"))
        self.assertEqual(env["RELAY_PROJECT_ROOT"], str(root))

    def test_claude_environment_only_exposes_the_project_for_its_local_hook(self):
        env = _execution_environment("claude", load_config())
        root = DEFAULT_CONFIG_PATH.parents[1]
        self.assertIsNotNone(env)
        self.assertEqual(env["RELAY_PROJECT_ROOT"], str(root))
        self.assertNotIn("CODEX_HOME", env)
        self.assertNotIn("CODEX_SQLITE_HOME", env)

    def test_state_directory_cannot_escape_project_at_runtime(self):
        config = copy.deepcopy(load_config())
        config["execution"]["codex_state_dir"] = "../outside"
        with self.assertRaises(RuntimeError):
            _execution_environment("codex", config)
