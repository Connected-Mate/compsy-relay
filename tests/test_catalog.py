import json
import unittest
from unittest.mock import MagicMock, patch
from urllib.request import ProxyHandler

from prompt_router.catalog import load_local_catalog, local_model_overview, local_runtime_status, recommend_profile
from prompt_router.config import load_config


class LocalModelCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_local_catalog()
        cls.config = load_config()

    def test_recommendation_uses_conservative_memory_thresholds(self):
        expectations = {
            16: "qwen3:1.7b",
            24: "qwen3:4b",
            32: "qwen3:8b",
        }
        for memory_gib, expected in expectations.items():
            with self.subTest(memory_gib=memory_gib):
                recommendation = recommend_profile(self.catalog, memory_gib)
                self.assertEqual(recommendation["selected"]["id"], expected)
                self.assertTrue(recommendation["fits_recommendation"])

    def test_low_memory_falls_back_to_smallest_profile_with_a_warning(self):
        recommendation = recommend_profile(self.catalog, 4)

        self.assertEqual(recommendation["selected"]["id"], "qwen3:0.6b")
        self.assertFalse(recommendation["fits_recommendation"])
        self.assertIn("No profile", recommendation["warning"])

    def test_loopback_status_lists_installed_tags_without_proxy_inheritance(self):
        response = MagicMock()
        response.read.return_value = json.dumps(
            {"models": [{"name": "qwen3:4b"}, {"name": "qwen3:0.6b"}, {"name": "qwen3:4b"}]}
        ).encode("utf-8")
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response

        with patch("prompt_router.catalog.build_opener", return_value=opener) as build_opener:
            status = local_runtime_status("http://127.0.0.1:11435")

        self.assertTrue(status["reachable"])
        self.assertEqual(status["installed_models"], ["qwen3:0.6b", "qwen3:4b"])
        self.assertIsNone(status["error"])
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:11435/api/tags")
        self.assertEqual(request.get_method(), "GET")
        proxy_handler = next(handler for handler in build_opener.call_args.args if isinstance(handler, ProxyHandler))
        self.assertEqual(proxy_handler.proxies, {})

    def test_non_loopback_status_is_rejected_before_any_request(self):
        with patch("prompt_router.catalog.build_opener") as build_opener:
            status = local_runtime_status("http://localhost:11435")

        self.assertFalse(status["reachable"])
        self.assertIn("direct loopback HTTP URL", status["error"])
        build_opener.assert_not_called()

    def test_overview_marks_the_configured_model_installed_from_loopback_status(self):
        runtime = {
            "endpoint": "http://127.0.0.1:11435",
            "reachable": True,
            "installed_models": ["qwen3:4b"],
            "error": None,
        }
        with patch("prompt_router.catalog.local_runtime_status", return_value=runtime):
            overview = local_model_overview(self.config, memory_gib=24)

        configured = next(profile for profile in overview["models"] if profile["configured"])
        self.assertEqual(configured["id"], "qwen3:4b")
        self.assertTrue(configured["installed"])
        self.assertEqual(overview["recommendation"]["selected"]["id"], "qwen3:4b")

