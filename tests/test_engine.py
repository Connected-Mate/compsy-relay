import unittest

from prompt_router.config import load_config
from prompt_router.engine import build_plan


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()

    def test_codex_plan_uses_configured_economy_model(self):
        plan = build_plan("codex", "Rename a variable in app.py.", self.config)
        self.assertEqual(plan.selected_model, "gpt-5.4-mini")
        self.assertEqual(plan.invocation[:3], ["codex", "--model", "gpt-5.4-mini"])

    def test_complex_prompt_is_structured_without_local_model(self):
        plan = build_plan("claude", "Design and implement a migration plan for our API.", self.config)
        self.assertEqual(plan.prompt.method, "heuristic")
        self.assertIn("## User request", plan.prompt.text)
        self.assertFalse(plan.prompt.local_processing_used)

    def test_settings_style_complex_request_uses_quality_tier(self):
        plan = build_plan("claude", "Draft an implementation-ready settings architecture and privacy policy for a routing product.", self.config)
        self.assertEqual(plan.selected_model, "opus")

    def test_empty_prompt_is_rejected(self):
        with self.assertRaises(ValueError):
            build_plan("codex", "  ", self.config)
