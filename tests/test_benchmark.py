import json
import tempfile
import unittest
from pathlib import Path

from prompt_router.benchmark import append_headless_record, benchmark_report, benchmark_schema, usage_from_headless_output


class BenchmarkTests(unittest.TestCase):
    def _write_records(self, directory: Path, records: list[dict]) -> Path:
        path = directory / "runs.jsonl"
        path.write_text("\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8")
        return path

    def test_schema_declares_prompt_free_paired_measurement(self):
        schema = benchmark_schema()

        self.assertEqual(schema["format"], "compsy-relay-benchmark-v1 JSONL")
        self.assertEqual(schema["one_record_per_line"]["condition"], "baseline or relay")
        self.assertIn("raw prompts", schema["privacy"])
        self.assertIn("no result proves", schema["interpretation"])

    def test_headless_codex_jsonl_usage_is_parsed_from_final_event(self):
        output = "\n".join(
            (
                json.dumps({"type": "thread.started", "thread_id": "private-session"}),
                json.dumps(
                    {
                        "type": "turn.completed",
                        "model": "gpt-5.6-luna",
                        "usage": {"input_tokens": 21, "cached_input_tokens": 3, "output_tokens": 9, "total_tokens": 30},
                        "total_cost_usd": 0.0125,
                    }
                ),
            )
        )

        usage, cost, model = usage_from_headless_output("codex", output)

        self.assertEqual(usage, {"input_tokens": 21, "cached_input_tokens": 3, "output_tokens": 9, "total_tokens": 30})
        self.assertEqual(cost, 0.0125)
        self.assertEqual(model, "gpt-5.6-luna")

    def test_headless_claude_model_usage_is_normalised_and_aggregated(self):
        output = json.dumps(
            {
                "type": "result",
                "model": "claude-haiku",
                "modelUsage": {
                    "claude-haiku": {"inputTokens": 12, "cacheReadInputTokens": 4, "outputTokens": 8},
                    "claude-sonnet": {"inputTokens": 7, "outputTokens": 2},
                },
                "total_cost_usd": 0.004,
            }
        )

        usage, cost, model = usage_from_headless_output("claude", output)

        self.assertEqual(usage, {"input_tokens": 19, "cached_input_tokens": 4, "output_tokens": 10})
        self.assertEqual(cost, 0.004)
        self.assertEqual(model, "claude-haiku")

    def test_report_computes_descriptive_savings_only_for_quality_qualified_pairs(self):
        records = [
            {
                "task_id": "opaque-one",
                "condition": "baseline",
                "target": "codex",
                "model": "gpt-5.6-terra",
                "success": True,
                "quality_passed": True,
                "usage": {"total_tokens": 100},
                "cost_usd": 0.10,
                "latency_ms": 100,
            },
            {
                "task_id": "opaque-one",
                "condition": "relay",
                "target": "codex",
                "model": "gpt-5.6-luna",
                "success": True,
                "quality_passed": True,
                "usage": {"total_tokens": 70},
                "cost_usd": 0.06,
                "latency_ms": 80,
            },
            {
                "task_id": "opaque-two",
                "condition": "baseline",
                "target": "claude",
                "model": "sonnet",
                "success": True,
                "quality_passed": True,
                "usage": {"total_tokens": 60},
                "cost_usd": 0.08,
                "latency_ms": 120,
            },
            {
                "task_id": "opaque-two",
                "condition": "relay",
                "target": "claude",
                "model": "haiku",
                "success": True,
                "quality_passed": True,
                "usage": {"total_tokens": 55},
                "cost_usd": 0.05,
                "latency_ms": 90,
            },
        ]
        with tempfile.TemporaryDirectory() as temporary:
            report = benchmark_report(self._write_records(Path(temporary), records))

        self.assertEqual(report["records"], 4)
        self.assertEqual(report["paired_tasks"], 2)
        self.assertEqual(report["quality_qualified_pairs"], 2)
        self.assertEqual(report["token_savings"]["baseline_reported_total_tokens"], 160)
        self.assertEqual(report["token_savings"]["relay_reported_total_tokens"], 125)
        self.assertEqual(report["token_savings"]["delta_tokens"], 35)
        self.assertAlmostEqual(report["token_savings"]["percent_change"], 35 / 160)
        self.assertIn("not prove", report["conclusion"])

    def test_report_with_quality_failure_does_not_claim_token_savings(self):
        records = [
            {
                "task_id": "opaque-regression",
                "condition": "baseline",
                "target": "codex",
                "model": "gpt-5.6-terra",
                "success": True,
                "quality_passed": True,
                "usage": {"total_tokens": 100},
            },
            {
                "task_id": "opaque-regression",
                "condition": "relay",
                "target": "codex",
                "model": "gpt-5.6-luna",
                "success": True,
                "quality_passed": False,
                "usage": {"total_tokens": 10},
            },
        ]
        with tempfile.TemporaryDirectory() as temporary:
            report = benchmark_report(self._write_records(Path(temporary), records))

        self.assertIsNone(report["token_savings"])
        self.assertEqual(report["quality_regression_task_ids"], ["opaque-regression"])
        self.assertIn("No token-savings conclusion", report["conclusion"])

    def test_headless_record_keeps_opaque_metrics_but_never_raw_output(self):
        output = json.dumps(
            {
                "type": "turn.completed",
                "model": "gpt-5.6-luna",
                "usage": {"input_tokens": 12, "output_tokens": 3},
                "message": "TOP_SECRET_RAW_PROMPT_MUST_NOT_BE_SAVED",
            }
        )
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "runs.jsonl"
            record = append_headless_record(
                destination,
                task_id="opaque-append",
                condition="relay",
                target="codex",
                selected_model="fallback-model",
                returncode=0,
                output=output,
                latency_ms=42,
                quality_passed=True,
            )
            written = destination.read_text(encoding="utf-8")

        self.assertEqual(record["model"], "gpt-5.6-luna")
        self.assertEqual(record["usage"], {"input_tokens": 12, "output_tokens": 3})
        self.assertIn('"task_id": "opaque-append"', written)
        self.assertNotIn("TOP_SECRET_RAW_PROMPT_MUST_NOT_BE_SAVED", written)

