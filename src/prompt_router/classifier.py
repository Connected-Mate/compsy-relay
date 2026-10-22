from __future__ import annotations

import re
from collections.abc import Iterable

from .models import Classification


def _contains_any(text: str, terms: Iterable[str]) -> list[str]:
    """Match configured task terms as words, not arbitrary substrings.

    A substring rule made `author` look like `auth`, which is especially bad
    when the result spends more on a high-risk model.  The expression works for
    Unicode word characters as well as English/French multi-word terms.
    """
    return [
        term
        for term in terms
        if re.search(r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)", text, flags=re.IGNORECASE)
    ]


def classify(prompt: str, config: dict) -> Classification:
    text = prompt.casefold()
    routing = config["routing"]
    security_hits = _contains_any(text, routing["security_keywords"])
    architecture_hits = _contains_any(text, routing["architecture_keywords"])
    simple_hits = _contains_any(text, routing["simple_keywords"])
    signals: list[str] = []

    if security_hits:
        signals.append("sensitive/high-impact topic: " + ", ".join(security_hits[:3]))
        return Classification(
            task_kind="high-risk",
            tier="quality",
            confidence=0.92,
            signals=signals,
            requires_review=True,
        )

    code_markers = len(re.findall(r"```|\b(?:stack trace|traceback|exception|test|diff)\b", text))
    long_prompt = len(prompt) >= 900
    multi_step = len(re.findall(r"\b(?:and|then|after|ensuite|puis|avec)\b", text)) >= 3

    if architecture_hits or long_prompt or multi_step or code_markers >= 3:
        if architecture_hits:
            signals.append("complex-task vocabulary: " + ", ".join(architecture_hits[:3]))
        if long_prompt:
            signals.append("long prompt")
        if multi_step:
            signals.append("multiple dependent steps")
        if code_markers >= 3:
            signals.append("substantial technical context")
        return Classification(
            task_kind="complex-engineering",
            tier="quality",
            confidence=0.81 if architecture_hits else 0.69,
            signals=signals,
            requires_review=not bool(architecture_hits),
        )

    if simple_hits or (len(prompt) < 220 and "?" in prompt):
        if simple_hits:
            signals.append("bounded/simple-task vocabulary: " + ", ".join(simple_hits[:3]))
        else:
            signals.append("short question")
        return Classification(
            task_kind="bounded-task",
            tier="economy",
            confidence=0.78,
            signals=signals,
        )

    return Classification(
        task_kind="standard-engineering",
        tier="balanced",
        confidence=0.62,
        signals=["no strong high-risk or simple-task signal"],
        requires_review=True,
    )


def apply_preference(classification: Classification, preference: str) -> Classification:
    """Apply an explicit user preference without allowing risky down-routing."""
    if classification.tier == "quality":
        return classification
    if preference == "quality":
        return Classification(
            task_kind=classification.task_kind,
            tier="quality",
            confidence=classification.confidence,
            signals=[*classification.signals, "user quality preference"],
            requires_review=classification.requires_review,
        )
    if preference == "economy" and classification.tier == "balanced":
        return Classification(
            task_kind=classification.task_kind,
            tier="economy",
            confidence=classification.confidence,
            signals=[*classification.signals, "user economy preference"],
            requires_review=True,
        )
    return classification
