from __future__ import annotations

import shlex
from typing import Any

from .classifier import apply_preference, classify
from .enhancer import enhance
from .models import RoutePlan


def build_plan(target: str, raw_prompt: str, config: dict[str, Any]) -> RoutePlan:
    prompt = raw_prompt.strip()
    if not prompt:
        raise ValueError("A non-empty prompt is required.")

    classification = apply_preference(classify(prompt, config), config["policy"]["mode"])
    target_config = config["targets"][target]
    model = target_config["models"][classification.tier]
    enhanced = enhance(prompt, classification, config)

    invocation = [target_config["command"], "--model", model, enhanced.text]
    warnings: list[str] = []
    if classification.requires_review:
        warnings.append("This route is intentionally marked for review because the task is ambiguous or high-impact.")
    warnings.extend(enhanced.warnings)
    warnings.append(
        f"Model availability is account- and CLI-version-specific. Verify '{model}' before relying on unattended execution."
    )

    return RoutePlan(
        target=target,
        command=target_config["command"],
        selected_model=model,
        classification=classification,
        prompt=enhanced,
        raw_prompt_chars=len(prompt),
        invocation=invocation,
        warnings=warnings,
    )


def command_preview(plan: RoutePlan, *, include_prompt: bool = False) -> str:
    """Render an invocation without putting user text in terminal history by default."""
    invocation = plan.invocation
    if not include_prompt:
        invocation = [*plan.invocation[:3], f"<prompt redacted: {len(plan.prompt.text)} chars>"]
    return shlex.join(invocation)
