"""Privacy-preserving benchmark records and conservative A/B summaries.

The module intentionally refuses to turn a handful of provider responses into a
marketing claim.  It records opaque task identifiers and aggregate usage only;
raw prompts, completions, API keys, and provider transcripts are not part of
the benchmark schema.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class BenchmarkError(ValueError):
    """Raised when a benchmark record cannot support an honest comparison."""


USAGE_KEYS = {
    "input_tokens": ("input_tokens", "inputTokens"),
    "cached_input_tokens": ("cached_input_tokens", "cachedInputTokens", "cache_read_tokens", "cacheReadInputTokens"),
    "cache_creation_tokens": (
        "cache_creation_tokens",
        "cache_creation_input_tokens",
        "cacheCreationInputTokens",
        "cache_write_tokens",
        "cacheWriteInputTokens",
    ),
    "output_tokens": ("output_tokens", "outputTokens"),
    "reasoning_output_tokens": ("reasoning_output_tokens", "reasoningOutputTokens"),
    "total_tokens": ("total_tokens", "totalTokens"),
}


def benchmark_schema() -> dict[str, Any]:
    """Return a JSON-serialisable schema example, with no invented results."""
    return {
        "format": "compsy-relay-benchmark-v1 JSONL",
        "one_record_per_line": {
            "task_id": "opaque-task-001",
            "condition": "baseline or relay",
            "target": "codex or claude",
            "model": "actual model reported by the provider when available",
            "success": True,
            "quality_passed": True,
            "usage": {
                "input_tokens": 0,
                "cached_input_tokens": 0,
                "cache_creation_tokens": 0,
                "output_tokens": 0,
                "reasoning_output_tokens": 0,
                "total_tokens": 0,
            },
            "cost_usd": 0.0,
            "latency_ms": 0,
        },
        "privacy": "Do not include raw prompts, completions, credentials, repository paths, or provider session IDs.",
        "interpretation": "A report is descriptive only. Token savings require paired tasks with non-inferior quality; no result proves the router is always correct.",
    }


def _number(value: Any, field: str, *, integer: bool = False) -> float | int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise BenchmarkError(f"{field} must be a non-negative number")
    if integer and int(value) != value:
        raise BenchmarkError(f"{field} must be a non-negative integer")
    return int(value) if integer else float(value)


def normalise_usage(raw_usage: dict[str, Any] | None) -> dict[str, int] | None:
    """Normalize Codex snake_case and Claude camelCase usage fields."""
    if raw_usage is None:
        return None
    if not isinstance(raw_usage, dict):
        raise BenchmarkError("usage must be an object when supplied")
    normalized: dict[str, int] = {}
    for normalized_key, aliases in USAGE_KEYS.items():
        value = next((raw_usage[key] for key in aliases if key in raw_usage), None)
        parsed = _number(value, f"usage.{normalized_key}", integer=True)
        if parsed is not None:
            normalized[normalized_key] = parsed
    if not normalized:
        raise BenchmarkError("usage must contain at least one recognised token field")
    return normalized


def total_tokens(usage: dict[str, int] | None) -> int | None:
    """Use provider total where supplied, otherwise a transparent derived sum."""
    if not usage:
        return None
    if "total_tokens" in usage:
        return usage["total_tokens"]
    components = (
        "input_tokens",
        "cached_input_tokens",
        "cache_creation_tokens",
        "output_tokens",
        "reasoning_output_tokens",
    )
    return sum(usage.get(key, 0) for key in components)


def normalise_record(record: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(record, dict):
        raise BenchmarkError("Each JSONL row must be an object")
    task_id = record.get("task_id")
    if not isinstance(task_id, str) or not task_id.strip():
        raise BenchmarkError("task_id must be a non-empty opaque string")
    condition = record.get("condition")
    if condition not in {"baseline", "relay"}:
        raise BenchmarkError("condition must be 'baseline' or 'relay'")
    target = record.get("target")
    if target not in {"codex", "claude"}:
        raise BenchmarkError("target must be 'codex' or 'claude'")
    model = record.get("model")
    if not isinstance(model, str) or not model.strip():
        raise BenchmarkError("model must be a non-empty string")
    for field in ("success", "quality_passed"):
        if not isinstance(record.get(field), bool):
            raise BenchmarkError(f"{field} must be true or false")
    normalized = {
        "task_id": task_id.strip(),
        "condition": condition,
        "target": target,
        "model": model.strip(),
        "success": record["success"],
        "quality_passed": record["quality_passed"],
        "usage": normalise_usage(record.get("usage")),
    }
    for field in ("cost_usd", "latency_ms"):
        value = _number(record.get(field), field, integer=field == "latency_ms")
        if value is not None:
            normalized[field] = value
    return normalized


def read_records(path: str | Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    source = Path(path)
    try:
        lines = source.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError as exc:
        raise BenchmarkError(f"Benchmark file not found: {source}") from exc
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise BenchmarkError(f"Invalid JSON on line {line_number}: {exc.msg}") from exc
        try:
            record = normalise_record(raw)
        except BenchmarkError as exc:
            raise BenchmarkError(f"Invalid benchmark record on line {line_number}: {exc}") from exc
        identity = (record["task_id"], record["condition"])
        if identity in seen:
            raise BenchmarkError(f"Duplicate condition for task_id {record['task_id']!r}")
        seen.add(identity)
        records.append(record)
    if not records:
        raise BenchmarkError("Benchmark file has no records")
    return records


def _sum_optional(records: list[dict[str, Any]], key: str) -> float | int | None:
    values = [record[key] for record in records if key in record]
    return sum(values) if values else None


def _mean_optional(records: list[dict[str, Any]], key: str) -> float | None:
    values = [float(record[key]) for record in records if key in record]
    return sum(values) / len(values) if values else None


def _aggregate(records: list[dict[str, Any]]) -> dict[str, Any]:
    token_values = [total_tokens(record["usage"]) for record in records]
    known_token_values = [value for value in token_values if value is not None]
    return {
        "records": len(records),
        "reported_total_tokens": sum(known_token_values) if known_token_values else None,
        "records_with_usage": len(known_token_values),
        "reported_cost_usd": _sum_optional(records, "cost_usd"),
        "records_with_cost": sum("cost_usd" in record for record in records),
        "mean_latency_ms": _mean_optional(records, "latency_ms"),
    }


def benchmark_report(path: str | Path) -> dict[str, Any]:
    """Compare same-task baseline and Relay results without overstating evidence."""
    records = read_records(path)
    by_task: dict[str, dict[str, dict[str, Any]]] = {}
    for record in records:
        by_task.setdefault(record["task_id"], {})[record["condition"]] = record

    paired: list[tuple[dict[str, Any], dict[str, Any]]] = []
    incomplete_task_ids: list[str] = []
    rejected_task_ids: list[str] = []
    for task_id, conditions in by_task.items():
        baseline = conditions.get("baseline")
        relay = conditions.get("relay")
        if baseline is None or relay is None:
            incomplete_task_ids.append(task_id)
            continue
        if baseline["target"] != relay["target"]:
            rejected_task_ids.append(task_id)
            continue
        paired.append((baseline, relay))

    quality_qualified = [
        (baseline, relay)
        for baseline, relay in paired
        if baseline["success"] and baseline["quality_passed"] and relay["success"] and relay["quality_passed"]
    ]
    quality_regressions = [
        baseline["task_id"]
        for baseline, relay in paired
        if baseline["success"] and baseline["quality_passed"] and not (relay["success"] and relay["quality_passed"])
    ]
    baseline_records = [baseline for baseline, _relay in quality_qualified]
    relay_records = [relay for _baseline, relay in quality_qualified]
    baseline_totals = _aggregate(baseline_records)
    relay_totals = _aggregate(relay_records)

    token_savings: dict[str, Any] | None = None
    baseline_tokens = baseline_totals["reported_total_tokens"]
    relay_tokens = relay_totals["reported_total_tokens"]
    if baseline_tokens is not None and relay_tokens is not None and len(baseline_records) == baseline_totals["records_with_usage"] == relay_totals["records_with_usage"]:
        saved = baseline_tokens - relay_tokens
        token_savings = {
            "baseline_reported_total_tokens": baseline_tokens,
            "relay_reported_total_tokens": relay_tokens,
            "delta_tokens": saved,
            "percent_change": (saved / baseline_tokens) if baseline_tokens else None,
            "interpretation": "Positive delta means fewer reported tokens for Relay on quality-qualified paired tasks; it is not a causal or general guarantee.",
        }

    cost_savings: dict[str, Any] | None = None
    baseline_cost = baseline_totals["reported_cost_usd"]
    relay_cost = relay_totals["reported_cost_usd"]
    if (
        baseline_cost is not None
        and relay_cost is not None
        and len(baseline_records) == baseline_totals["records_with_cost"] == relay_totals["records_with_cost"]
    ):
        cost_savings = {
            "baseline_cost_usd": baseline_cost,
            "relay_cost_usd": relay_cost,
            "delta_usd": baseline_cost - relay_cost,
            "percent_change": ((baseline_cost - relay_cost) / baseline_cost) if baseline_cost else None,
        }

    return {
        "format": "compsy-relay-benchmark-report-v1",
        "records": len(records),
        "paired_tasks": len(paired),
        "quality_qualified_pairs": len(quality_qualified),
        "quality_regression_task_ids": quality_regressions,
        "incomplete_task_ids": sorted(incomplete_task_ids),
        "rejected_task_ids": sorted(rejected_task_ids),
        "baseline": baseline_totals,
        "relay": relay_totals,
        "token_savings": token_savings,
        "cost_savings": cost_savings,
        "conclusion": (
            "No token-savings conclusion: record matched baseline and Relay runs with quality evaluation first."
            if not token_savings
            else "Descriptive paired result only. It does not prove that Relay saves tokens for other tasks, users, models, or future versions."
        ),
        "quality_conclusion": (
            "A quality regression exists; do not enable automatic routing for the affected policy."
            if quality_regressions
            else "No observed regression among qualified pairs, but non-inferiority is not statistically established by this report."
        ),
    }


def _usage_from_model_usage(model_usage: Any) -> dict[str, int] | None:
    if not isinstance(model_usage, dict):
        return None
    aggregate: dict[str, int] = {}
    for usage in model_usage.values():
        if not isinstance(usage, dict):
            continue
        normalized = normalise_usage(usage)
        if normalized:
            for key, value in normalized.items():
                aggregate[key] = aggregate.get(key, 0) + value
    return aggregate or None


def usage_from_headless_output(target: str, output: str) -> tuple[dict[str, int] | None, float | None, str | None]:
    """Extract aggregate usage from documented Codex/Claude headless JSON.

    The parser is intentionally best-effort: a CLI version may change its
    result schema, in which case it returns no usage rather than inventing a
    number.  The raw provider output is never persisted by this module.
    """
    objects: list[dict[str, Any]] = []
    if target == "codex":
        for line in output.splitlines():
            try:
                decoded = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(decoded, dict):
                objects.append(decoded)
    else:
        try:
            decoded = json.loads(output)
            objects = [decoded] if isinstance(decoded, dict) else []
        except json.JSONDecodeError:
            for line in output.splitlines():
                try:
                    decoded = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(decoded, dict):
                    objects.append(decoded)

    for item in reversed(objects):
        usage = item.get("usage")
        if isinstance(usage, dict):
            try:
                normalized = normalise_usage(usage)
            except BenchmarkError:
                normalized = None
            if normalized:
                cost = _number(item.get("total_cost_usd"), "total_cost_usd")
                model = item.get("model") if isinstance(item.get("model"), str) else None
                return normalized, cost, model
        model_usage = _usage_from_model_usage(item.get("modelUsage", item.get("model_usage")))
        if model_usage:
            cost = _number(item.get("total_cost_usd"), "total_cost_usd")
            model = item.get("model") if isinstance(item.get("model"), str) else None
            return model_usage, cost, model
    return None, None, None


def append_headless_record(
    path: str | Path,
    *,
    task_id: str,
    condition: str,
    target: str,
    selected_model: str,
    returncode: int,
    output: str,
    latency_ms: int,
    quality_passed: bool,
) -> dict[str, Any]:
    """Append one intentionally prompt-free headless run result to JSONL."""
    usage, cost, actual_model = usage_from_headless_output(target, output)
    record: dict[str, Any] = {
        "task_id": task_id,
        "condition": condition,
        "target": target,
        "model": actual_model or selected_model,
        "success": returncode == 0,
        "quality_passed": quality_passed,
        "usage": usage,
        "latency_ms": latency_ms,
        "recorded_at": datetime.now(UTC).isoformat(),
    }
    if cost is not None:
        record["cost_usd"] = cost
    # Record generation is an explicit --record action.  Do not create a
    # parent directory implicitly: a typo must fail before writing elsewhere.
    destination = Path(path)
    if not destination.parent.is_dir():
        raise BenchmarkError(f"Record directory does not exist: {destination.parent}")
    with destination.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record
