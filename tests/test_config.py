import copy
import unittest

from prompt_router.config import ConfigError, DEFAULT_CONFIG_PATH, _validate, load_config, project_root_for_config


class ConfigValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()

    def test_external_command_override_is_rejected(self):
        config = copy.deepcopy(self.config)
        config["targets"]["codex"]["command"] = "/tmp/not-codex"
        with self.assertRaises(ConfigError):
            _validate(config, DEFAULT_CONFIG_PATH)

    def test_state_directory_must_stay_relative(self):
        config = copy.deepcopy(self.config)
        config["execution"]["codex_state_dir"] = "../../.codex"
        with self.assertRaises(ConfigError):
            _validate(config, DEFAULT_CONFIG_PATH)

    def test_timeout_must_be_bounded(self):
        config = copy.deepcopy(self.config)
        config["local_model"]["timeout_seconds"] = 121
        with self.assertRaises(ConfigError):
            _validate(config, DEFAULT_CONFIG_PATH)

    def test_state_directory_must_live_under_private_state_root(self):
        config = copy.deepcopy(self.config)
        config["execution"]["codex_state_dir"] = "another-directory/codex-home"
        with self.assertRaises(ConfigError):
            _validate(config, DEFAULT_CONFIG_PATH)

    def test_config_project_root_uses_config_parent_convention(self):
        self.assertEqual(project_root_for_config(DEFAULT_CONFIG_PATH), DEFAULT_CONFIG_PATH.parents[1])
