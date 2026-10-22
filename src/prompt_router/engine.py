from __future__ import annotations

import shlex
from typing import Any

from .classifier import apply_preference, classify
from .enhancer import enhance
from .models import RoutePlan


def _apply_tier_override(classification: Any, tier_override: str | None) -> tuple[Any, list[str]]:
    """Apply an explicit user tier choice while preserving high-risk visibility."""
    if tier_override is None:
        return classification, []
    if tier_override not in {"economy", "balanced", "quality"}:
        raise ValueError("tier override must be economy, balanced, or quality")
    if classification.tier == "quality" and tier_override != "quality":
        return classification, ["The requested lower tier was not applied because this task is marked high-impact or complex."]
    if tier_override == classification.tier:
        return classification, []
    return (
        type(classification)(
            task_kind=classification.task_kind,
            tier=tier_override,
            confidence=classification.confidence,
            signals=[*classification.signals, f"user tier override: {tier_override}"],
            requires_review=True,
        ),
        ["A user tier override changed the policy recommendation; review the requested model before execution."],
    )


def build_plan(
    target: str,
    raw_prompt: str,
    config: dict[str, Any],
    *,
    tier_override: str | None = None,
    model_override: str | None = None,
) -> RoutePlan:
    prompt = raw_prompt.strip()
    if not prompt:
        raise ValueError("A non-empty prompt is required.")

    classification = apply_preference(classify(prompt, config), config["policy"]["mode"])
    classification, override_warnings = _apply_tier_override(classification, tier_override)
    target_config = config["targets"][target]
    configured_model = target_config["models"][classification.tier]
    if model_override is not None and not model_override.strip():
        raise ValueError("model override must be a non-empty model identifier")
    model = model_override.strip() if model_override else configured_model
    enhanced = enhance(prompt, classification, config)

    invocation = [target_config["command"], "--model", model, enhanced.text]
    warnings: list[str] = [*override_warnings]
    if classification.requires_review:
        warnings.append("This route is intentionally marked for review because the task is ambiguous or high-impact.")
    warnings.extend(enhanced.warnings)
    warnings.append(
        f"Model availability is account- and CLI-version-specific. Verify '{model}' before relying on unattended execution."
    )
    if model_override:
        warnings.append("The requested model override is not availability-checked by Relay; the provider may reject or reroute it.")

    return RoutePlan(
        target=target,
        command=target_config["command"],
        selected_model=model,
        model_source="user-override" if model_override else "policy",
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
