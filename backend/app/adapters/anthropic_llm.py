"""Claude behind LlmPort. Invoice text leaves this machine: use made-up invoices only."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import anthropic

from app.ports.llm import LlmError, LlmStep, ToolCall, ToolResults, ToolSpec, Turn

DEFAULT_MODEL = "claude-opus-5-6"

# USD per million input / output tokens, checked 2026-12-10. Unlisted models report no cost.
_PRICES: Dict[str, Tuple[float, float]] = {
    "claude-opus-5-6": (4.0, 20.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-haiku-5-5": (0.1, 0.5),
}


class AnthropicLlm:
    reads_pages = False  # only the text is sent
    runs_on = "cloud"

    def __init__(self, model: str = DEFAULT_MODEL, client: Optional[anthropic.Anthropic] = None) -> None:
        self.model = model
        # Credentials come from the environment or an `ant auth login` profile, never from this app
        self._client = client or anthropic.Anthropic(timeout=60.0, max_retries=1)

    def next_step(self, system: str, tools: Sequence[ToolSpec], history: Sequence[Turn]) -> LlmStep:
        try:
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=8000,
                system=system,
                tools=[
                    {"name": t.name, "description": t.description, "input_schema": t.input_schema, "strict": True}
                    for t in tools
                ],
                messages=[self._message(turn) for turn in history],
                output_config={"effort": "medium"},
                # If a safety classifier declines the request, the API retries it on another model
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise LlmError("The AI provider rejected the credentials.") from exc
        except anthropic.RateLimitError as exc:
            raise LlmError("The AI provider is rate limiting requests.") from exc
        except anthropic.APIStatusError as exc:
            raise LlmError(f"The AI provider returned an error ({exc.status_code}).") from exc
        except anthropic.APIConnectionError as exc:
            raise LlmError("The AI provider could not be reached.") from exc
        except TypeError as exc:
            # The SDK reports missing credentials this way; any other TypeError is a bug worth seeing
            if "authentication" not in str(exc):
                raise
            raise LlmError("The AI provider has no credentials configured.") from exc

        # Any other stop reason can carry an incomplete tool call, so none of its calls may run
        if response.stop_reason not in {"tool_use", "end_turn"}:
            raise LlmError(f"The model stopped early ({response.stop_reason}).")
        calls = [ToolCall(b.id, b.name, b.input) for b in response.content if b.type == "tool_use"]
        return LlmStep(
            tool_calls=calls if response.stop_reason == "tool_use" else [],
            raw=response.content,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cost_usd=self._cost(response),
            served_by=response.model,
        )

    @staticmethod
    def _cost(response: Any) -> Optional[float]:
        price = _PRICES.get(response.model)
        if price is None:
            return None
        return (response.usage.input_tokens * price[0] + response.usage.output_tokens * price[1]) / 1_000_000

    @staticmethod
    def _message(turn: Turn) -> Dict[str, Any]:
        if isinstance(turn, str):
            return {"role": "user", "content": turn}
        if isinstance(turn, LlmStep):
            return {"role": "assistant", "content": turn.raw}
        results: List[Dict[str, Any]] = [
            {"type": "tool_result", "tool_use_id": r.call_id, "content": r.content, "is_error": r.is_error}
            for r in turn.results
        ]
        return {"role": "user", "content": results}
