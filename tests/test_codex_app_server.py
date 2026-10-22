import io
import json
import unittest
from unittest.mock import patch

from prompt_router.codex_app_server import discover_models


class _FakeProcess:
    def __init__(self, messages: list[dict]):
        self.stdin = io.StringIO()
        self.stdout = io.StringIO("".join(json.dumps(message) + "\n" for message in messages))
        self.stderr = io.StringIO()
        self.returncode = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 0

    def wait(self, timeout=None):
        self.returncode = 0
        return 0

    def kill(self):
        self.returncode = -9


class CodexAppServerTests(unittest.TestCase):
    def test_discovery_initialises_then_normalises_model_list_without_starting_a_turn(self):
        process = _FakeProcess(
            [
                {"jsonrpc": "2.0", "id": 1, "result": {"codexHome": "/private/project/.state/codex-home"}},
                {"jsonrpc": "2.0", "method": "remoteControl/status/changed", "params": {}},
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "result": {
                        "data": [
                            {
                                "id": "gpt-5.6-luna",
                                "model": "gpt-5.6-luna",
                                "displayName": "GPT-5.6 Luna",
                                "hidden": False,
                                "isDefault": True,
                                "defaultReasoningEffort": "medium",
                                "supportedReasoningEfforts": [{"reasoningEffort": "low"}, {"reasoningEffort": "medium"}],
                                "serviceTiers": [{"id": "priority"}],
                            }
                        ],
                        "nextCursor": None,
                    },
                },
            ]
        )
        with patch("prompt_router.codex_app_server.subprocess.Popen", return_value=process) as popen:
            result = discover_models("codex", {"RELAY_PROJECT_ROOT": "/private/project"})

        self.assertEqual(popen.call_args.args[0], ["codex", "app-server", "--stdio"])
        self.assertEqual(result["source"], "codex-app-server/model-list")
        self.assertEqual(len(result["models"]), 1)
        model = result["models"][0]
        self.assertEqual(model["id"], "gpt-5.6-luna")
        self.assertEqual(model["supported_reasoning_efforts"], ["low", "medium"])
        self.assertEqual(model["service_tiers"], ["priority"])
        sent = process.stdin.getvalue()
        self.assertIn('"method": "initialize"', sent)
        self.assertIn('"method": "initialized"', sent)
        self.assertIn('"method": "model/list"', sent)
        self.assertNotIn('"method": "turn/start"', sent)
