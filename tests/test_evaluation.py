import unittest

from prompt_router.config import DEFAULT_CONFIG_PATH, load_config
from prompt_router.evaluation import run_fixture_evaluation


class EvaluationTests(unittest.TestCase):
    def test_fixture_suite_passes(self):
        result = run_fixture_evaluation(DEFAULT_CONFIG_PATH.parent / "evaluation-fixtures.jsonl", load_config())
        self.assertEqual(result["passed"], result["total"])
