from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .engine import build_plan


def run_fixture_evaluation(path: str | Path, config: dict[str, Any]) -> dict[str, Any]:
    fixtures_path = Path(path)
    cases: list[dict[str, Any]] = []
    for line in fixtures_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        fixture = json.loads(line)
        plan = build_plan(fixture["target"], fixture["prompt"], config)
        cases.append(
            {
                "target": fixture["target"],
                "expected_tier": fixture["expected_tier"],
                "actual_tier": plan.classification.tier,
                "passed": plan.classification.tier == fixture["expected_tier"],
            }
        )

    passed = sum(case["passed"] for case in cases)
    return {"cases": cases, "passed": passed, "total": len(cases), "accuracy": passed / len(cases) if cases else 0.0}
