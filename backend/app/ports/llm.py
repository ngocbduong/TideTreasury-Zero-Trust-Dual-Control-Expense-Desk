"""Port for the language model. The model sees text, or pages if it asks for them, and requests tools by name."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Sequence, Tuple, Union


class LlmError(RuntimeError):
    """The model is unavailable, refused, or returned something unusable. The run stops safely."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: Dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: Any


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    content: str
    is_error: bool = False
    pages: Tuple[bytes, ...] = ()  # JPEG pages, only for a model with reads_pages


@dataclass(frozen=True)
class LlmStep:
    """One model turn. `raw` is the provider's own content, passed back unchanged on the next turn."""

    tool_calls: List[ToolCall]
    raw: Any = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Optional[float] = 0.0
    served_by: str = ""


@dataclass(frozen=True)
class ToolResults:
    results: List[ToolResult] = field(default_factory=list)


# Append-only: the opening user message, then alternating model turns and tool results
Turn = Union[str, LlmStep, ToolResults]


class LlmPort(Protocol):
    model: str
    reads_pages: bool
    runs_on: str  # "rules" (no AI), "local" or "cloud"

    def next_step(self, system: str, tools: Sequence[ToolSpec], history: Sequence[Turn]) -> LlmStep: ...
