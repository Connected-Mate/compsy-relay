from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Classification:
    task_kind: str
    tier: str
    confidence: float
    signals: list[str] = field(default_factory=list)
    requires_review: bool = False


@dataclass(frozen=True)
class PromptResult:
    text: str
    method: str
    local_processing_used: bool
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RoutePlan:
    target: str
    command: str
    selected_model: str
    model_source: str
    classification: Classification
    prompt: PromptResult
    raw_prompt_chars: int
    invocation: list[str]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self, *, include_prompt: bool = False) -> dict[str, Any]:
        """Serialize a plan without leaking prompt text unless requested.

        Route plans are commonly pasted into issue trackers or terminal logs.
        Keeping the user text out of the default JSON makes the safe behaviour
        the convenient one; the CLI exposes an explicit `--show-prompt` opt-in
        when the full preview is genuinely needed.
        """
        data = asdict(self)
        if include_prompt:
            return data
        data["prompt"]["text"] = "<redacted>"
        data["prompt"]["text_redacted"] = True
        data["prompt"]["text_chars"] = len(self.prompt.text)
        data["invocation"] = [*self.invocation[:3], f"<prompt redacted: {len(self.prompt.text)} chars>"]
        return data
