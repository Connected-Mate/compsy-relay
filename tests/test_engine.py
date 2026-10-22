import unittest

from prompt_router.config import load_config
from prompt_router.engine import build_plan


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()

    def test_codex_plan_uses_configured_economy_model(self):
        plan = build_plan("codex", "Rename a variable in app.py.", self.config)
        self.assertEqual(plan.selected_model, "gpt-5.6-luna")
        self.assertEqual(plan.invocation[:3], ["codex", "--model", "gpt-5.6-luna"])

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

    def test_explicit_quality_tier_can_promote_a_low_risk_task_for_review(self):
        plan = build_plan("codex", "Explain this error?", self.config, tier_override="quality")

        self.assertEqual(plan.classification.tier, "quality")
        self.assertEqual(plan.selected_model, "gpt-5.6-sol")
        self.assertTrue(plan.classification.requires_review)
        self.assertIn("user tier override: quality", plan.classification.signals)
        self.assertTrue(any("override changed" in warning for warning in plan.warnings))

    def test_explicit_lower_tier_cannot_downgrade_high_risk_route(self):
        plan = build_plan(
            "codex",
            "Audit the authentication flow for a security vulnerability.",
            self.config,
            tier_override="economy",
        )

        self.assertEqual(plan.classification.tier, "quality")
        self.assertEqual(plan.selected_model, "gpt-5.6-sol")
        self.assertTrue(any("not applied" in warning for warning in plan.warnings))

    def test_provider_model_override_is_visible_and_not_presented_as_verified(self):
        plan = build_plan("claude", "Explain this error?", self.config, model_override="custom-account-model")

        self.assertEqual(plan.selected_model, "custom-account-model")
        self.assertEqual(plan.model_source, "user-override")
        self.assertEqual(plan.invocation[:3], ["claude", "--model", "custom-account-model"])
        self.assertTrue(any("not availability-checked" in warning for warning in plan.warnings))

    def test_blank_provider_model_override_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "non-empty"):
            build_plan("codex", "Explain this error?", self.config, model_override="   ")
