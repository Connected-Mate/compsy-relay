import copy
import json
import unittest
from unittest.mock import MagicMock, patch
from urllib.request import ProxyHandler

from prompt_router.classifier import classify
from prompt_router.config import load_config
from prompt_router.enhancer import MAX_LOCAL_RESPONSE_BYTES, enhance, parse_local_json_response
from prompt_router.privacy import sensitive_markers


class PrivacyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()

    def test_detects_api_key_shape(self):
        key = "sk-" + "a" * 24
        self.assertIn("OpenAI-style API key", sensitive_markers(f"Here is {key}"))

    def test_detects_additional_provider_token_shapes(self):
        samples = {
            "Anthropic API key": "sk-ant-" + "a" * 24,
            "GitHub token": "github_pat_" + "a" * 24,
            "GitLab token": "glpat-" + "a" * 24,
            "Slack token": "xoxb-" + "a" * 24,
        }
        for expected, token in samples.items():
            with self.subTest(expected=expected):
                self.assertIn(expected, sensitive_markers(f"Never process {token}"))

    def test_local_mode_does_not_send_sensitive_prompt(self):
        config = copy.deepcopy(self.config)
        config["policy"]["enhancer"] = "local"
        config["policy"]["local_prompt_processing_allowed"] = True
        # Keep this task outside the bounded-task fast path so this test
        # verifies the secret guard itself rather than the no-local-work rule.
        prompt = "Audit this security credential: sk-" + "a" * 24
        result = enhance(prompt, classify(prompt, config), config)
        self.assertFalse(result.local_processing_used)
        self.assertTrue(any("possible OpenAI-style API key" in warning for warning in result.warnings))

    def test_local_json_parser_accepts_reasoning_prefix(self):
        response = '<think>plan the rewrite</think>\n```json\n{"enhanced_prompt":"Bonjour"}\n```'
        self.assertEqual(parse_local_json_response(response)["enhanced_prompt"], "Bonjour")

    def test_local_json_parser_skips_an_unrelated_json_object_when_key_is_required(self):
        response = '{"status":"thinking"}\n{"enhanced_prompt":"Bonjour"}'
        self.assertEqual(parse_local_json_response(response, required_key="enhanced_prompt")["enhanced_prompt"], "Bonjour")

    def test_bounded_prompt_bypasses_local_model_even_after_consent(self):
        config = copy.deepcopy(self.config)
        config["policy"]["enhancer"] = "local"
        config["policy"]["local_prompt_processing_allowed"] = True
        with patch("prompt_router.enhancer.build_opener") as build_opener:
            result = enhance("Explain this error?", classify("Explain this error?", config), config)
        self.assertEqual(result.method, "unchanged")
        self.assertFalse(result.local_processing_used)
        build_opener.assert_not_called()

    def test_local_rewrite_is_enveloped_with_the_original_source_of_truth(self):
        config = copy.deepcopy(self.config)
        config["policy"]["enhancer"] = "local"
        config["policy"]["local_prompt_processing_allowed"] = True
        prompt = "Design an API migration with a rollback plan."
        response = MagicMock()
        response.read.return_value = json.dumps(
            {"response": '{"enhanced_prompt":"Create a staged API migration and validate rollback."}'}
        ).encode("utf-8")
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with patch("prompt_router.enhancer.build_opener", return_value=opener) as build_opener:
            result = enhance(prompt, classify(prompt, config), config)
        self.assertTrue(result.local_processing_used)
        self.assertIn(prompt, result.text)
        self.assertIn("Local structured draft — verify before use", result.text)
        self.assertIn("Create a staged API migration", result.text)
        response.read.assert_called_once_with(MAX_LOCAL_RESPONSE_BYTES + 1)
        self.assertEqual(build_opener.call_count, 1)
        proxy_handler = next(handler for handler in build_opener.call_args.args if isinstance(handler, ProxyHandler))
        self.assertEqual(proxy_handler.proxies, {})

    def test_localhost_alias_and_non_loopback_endpoint_are_refused_without_a_request(self):
        config = copy.deepcopy(self.config)
        config["policy"]["enhancer"] = "local"
        config["policy"]["local_prompt_processing_allowed"] = True
        prompt = "Design an API migration with a rollback plan."
        for endpoint in ("http://localhost:11435", "https://127.0.0.1:11435", "http://example.invalid:11435"):
            with self.subTest(endpoint=endpoint), patch("prompt_router.enhancer.build_opener") as build_opener:
                config["local_model"]["base_url"] = endpoint
                result = enhance(prompt, classify(prompt, config), config)
            self.assertFalse(result.local_processing_used)
            self.assertIn("direct loopback HTTP URL", result.warnings[0])
            build_opener.assert_not_called()
