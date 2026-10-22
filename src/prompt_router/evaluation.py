from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .engine import build_plan


def run_fixture_evaluation(path: str | Path, config: dict[str, Any]) -> dict[str, Any]:
    fixtures_path = Path(path)
    cases: list[dict[str, Any]] = []
    tier_confusion: dict[str, dict[str, int]] = {}
    review_checked = 0
    review_passed = 0
    for line_number, line in enumerate(fixtures_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            fixture = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid fixture JSON on line {line_number}: {exc.msg}") from exc
        required = ("target", "prompt", "expected_tier")
        if any(not isinstance(fixture.get(key), str) or not fixture[key] for key in required):
            raise ValueError(f"Fixture line {line_number} requires non-empty target, prompt, and expected_tier strings")
        plan = build_plan(fixture["target"], fixture["prompt"], config)
        tier_passed = plan.classification.tier == fixture["expected_tier"]
        task_kind_expected = fixture.get("expected_task_kind")
        task_kind_passed = task_kind_expected is None or plan.classification.task_kind == task_kind_expected
        review_expected = fixture.get("expected_review")
        if review_expected is not None and not isinstance(review_expected, bool):
            raise ValueError(f"Fixture line {line_number}.expected_review must be true or false")
        review_passed_case = review_expected is None or plan.classification.requires_review == review_expected
        if review_expected is not None:
            review_checked += 1
            review_passed += int(review_passed_case)
        tier_confusion.setdefault(fixture["expected_tier"], {})[plan.classification.tier] = (
            tier_confusion.setdefault(fixture["expected_tier"], {}).get(plan.classification.tier, 0) + 1
        )
        cases.append(
            {
                "id": fixture.get("id", f"line-{line_number}"),
                "target": fixture["target"],
                "expected_tier": fixture["expected_tier"],
                "actual_tier": plan.classification.tier,
                "expected_task_kind": task_kind_expected,
                "actual_task_kind": plan.classification.task_kind,
                "expected_review": review_expected,
                "actual_review": plan.classification.requires_review,
                "passed": tier_passed and task_kind_passed and review_passed_case,
            }
        )

    passed = sum(case["passed"] for case in cases)
    return {
        "protocol": "deterministic-policy-fixtures-v2",
        "cases": cases,
        "passed": passed,
        "total": len(cases),
        "accuracy": passed / len(cases) if cases else 0.0,
        "tier_confusion": tier_confusion,
        "review_accuracy": review_passed / review_checked if review_checked else None,
        "interpretation": "This checks agreement with versioned human labels for the deterministic policy. It does not measure provider answer quality, model availability, token savings, or universal routing correctness.",
    }
