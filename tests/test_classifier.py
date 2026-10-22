import unittest

from prompt_router.classifier import apply_preference, classify
from prompt_router.config import load_config


class ClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()

    def test_short_bounded_question_routes_economy(self):
        result = classify("Explain this TypeScript error?", self.config)
        self.assertEqual(result.tier, "economy")
        self.assertEqual(result.task_kind, "bounded-task")

    def test_security_work_routes_quality_and_review(self):
        result = classify("Audit the auth flow for a security vulnerability.", self.config)
        self.assertEqual(result.tier, "quality")
        self.assertTrue(result.requires_review)

    def test_architecture_work_routes_quality(self):
        result = classify("Design the architecture for a migration and write a rollback plan.", self.config)
        self.assertEqual(result.tier, "quality")

    def test_economy_preference_does_not_downgrade_risk(self):
        high_risk = classify("Find security vulnerabilities in authentication.", self.config)
        result = apply_preference(high_risk, "economy")
        self.assertEqual(result.tier, "quality")

    def test_author_does_not_false_positive_as_authentication(self):
        result = classify("Rename the author label in the footer.", self.config)

        self.assertEqual(result.tier, "economy")
        self.assertFalse(any("high-impact" in signal for signal in result.signals))

    def test_benchmarking_does_not_false_positive_as_benchmark(self):
        result = classify("Rename the benchmarking label in the sidebar.", self.config)

        self.assertEqual(result.tier, "economy")
        self.assertNotIn("complex-task vocabulary", " ".join(result.signals))

    def test_french_rechercheur_does_not_false_positive_as_recherche(self):
        result = classify("Renommer la fiche du chercheur dans le menu.", self.config)

        self.assertEqual(result.tier, "economy")
