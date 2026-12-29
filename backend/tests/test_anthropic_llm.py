"""The Claude adapter against a fake HTTP server: request shape, tool round trip and failures. No network."""

from __future__ import annotations

import json

import anthropic
import httpx2
import pytest

from app.adapters.anthropic_llm import AnthropicLlm
from app.application.agent_tools import TOOL_SPECS
from app.ports.llm import LlmError, ToolResult, ToolResults


def _reply(content, stop_reason, model="claude-opus-5-6"):
    return httpx2.Response(200, json={
        "id": "msg_1", "type": "message", "role": "assistant", "model": model, "content": content,
        "stop_reason": stop_reason, "stop_sequence": None, "usage": {"input_tokens": 1000, "output_tokens": 100},
    })


def _llm(*responses):
    queue, requests = list(responses), []

    def handler(request):
        requests.append(json.loads(request.content))
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    client = anthropic.Anthropic(
        api_key="test", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(handler))
    )
    return AnthropicLlm(client=client), requests


THINKING = {"type": "thinking", "thinking": "", "signature": "sig"}
CALL = {"type": "tool_use", "id": "toolu_1", "name": "read_invoice", "input": {}}


def test_tool_round_trip_replays_the_model_turn_unchanged():
    llm, requests = _llm(_reply([THINKING, CALL], "tool_use"), _reply([{"type": "text", "text": "Done"}], "end_turn"))
    first = llm.next_step("system", TOOL_SPECS, ["go"])
    assert [(c.id, c.name, c.input) for c in first.tool_calls] == [("toolu_1", "read_invoice", {})]
    assert (first.input_tokens, first.output_tokens) == (1000, 100)
    assert first.cost_usd == pytest.approx(0.006)

    second = llm.next_step("system", TOOL_SPECS, ["go", first, ToolResults([ToolResult("toolu_1", "text", True)])])
    assert second.tool_calls == []
    sent = requests[1]["messages"]
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert sent[1]["content"] == [THINKING, CALL]
    assert sent[2]["content"] == [
        {"type": "tool_result", "tool_use_id": "toolu_1", "content": "text", "is_error": True}
    ]
    assert all(t["strict"] and t["input_schema"]["additionalProperties"] is False for t in requests[0]["tools"])


@pytest.mark.parametrize("reason", ["max_tokens", "refusal", "schema_enforcement_failed"])
def test_tool_calls_of_an_interrupted_turn_never_run(reason):
    llm, _ = _llm(_reply([CALL], reason))
    with pytest.raises(LlmError):
        llm.next_step("s", TOOL_SPECS, ["go"])


@pytest.mark.parametrize(
    "failure",
    [
        *(httpx2.Response(code, json={"type": "error", "error": {"type": "x", "message": "secret detail"}})
          for code in (400, 401, 429, 500)),
        httpx2.ConnectError("down"),
    ],
    ids=["400", "401", "429", "500", "offline"],
)
def test_provider_errors_become_llm_errors_without_leaking_details(failure):
    llm, _ = _llm(failure)
    with pytest.raises(LlmError) as err:
        llm.next_step("s", TOOL_SPECS, ["go"])
    assert "secret" not in str(err.value)


def test_unknown_model_reports_no_cost_instead_of_a_wrong_one():
    llm, _ = _llm(_reply([CALL], "tool_use", model="some-new-model"))
    assert llm.next_step("s", TOOL_SPECS, ["go"]).cost_usd is None


def test_missing_credentials_are_reported_as_a_configuration_problem(monkeypatch):
    llm, _ = _llm()

    def refuse(**_):
        raise TypeError("Could not resolve authentication method.")

    monkeypatch.setattr(llm._client.beta.messages, "create", refuse)
    with pytest.raises(LlmError, match="no credentials"):
        llm.next_step("s", TOOL_SPECS, ["go"])
