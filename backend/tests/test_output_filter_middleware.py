"""Tests for OutputFilterMiddleware — per-user output rule evaluation."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from deerflow.agents.middlewares.output_filter_middleware import OutputFilterMiddleware
from deerflow.user_config.models import OutputRule, UserPipelineConfig


@pytest.fixture
def mock_user_config(monkeypatch):
    config = UserPipelineConfig()
    fake_service = MagicMock()
    fake_service.get_config = MagicMock(return_value=config)
    monkeypatch.setattr(
        "deerflow.agents.middlewares.output_filter_middleware.get_user_config_service",
        lambda: fake_service,
    )
    monkeypatch.setattr(
        "deerflow.agents.middlewares.output_filter_middleware.resolve_runtime_user_id",
        lambda _runtime: "test-user",
    )
    return config


@pytest.fixture
def mock_llm(monkeypatch):
    response_holder = {"content": json.dumps({"action": "pass", "reason": "ok"})}

    fake_model = MagicMock()
    fake_model.invoke = MagicMock(side_effect=lambda _msgs: MagicMock(content=response_holder["content"]))
    monkeypatch.setattr(
        "deerflow.models.create_chat_model",
        lambda _name=None, **_kwargs: fake_model,
    )
    return response_holder


def _state_with_ai_response(text: str) -> dict:
    return {"messages": [HumanMessage(content="ask"), AIMessage(content=text)]}


def test_no_rules_no_op(mock_user_config):
    middleware = OutputFilterMiddleware()
    result = middleware.after_agent(_state_with_ai_response("hi"), runtime=None)
    assert result is None


def test_tool_call_response_is_passthrough(mock_user_config):
    mock_user_config.output_filter_rules = [OutputRule(id="r1", name="r1", description="block")]
    middleware = OutputFilterMiddleware()
    state = {
        "messages": [
            HumanMessage(content="run a tool"),
            AIMessage(content="", tool_calls=[{"id": "t1", "name": "fake", "args": {}}]),
        ],
    }
    # Tool-call AI messages must not be filtered (filter only applies to final text)
    result = middleware.after_agent(state, runtime=None)
    assert result is None


def test_block_action_substitutes_response(mock_user_config, mock_llm):
    mock_user_config.output_filter_rules = [OutputRule(id="r1", name="r1", description="block", action="block")]
    mock_llm["content"] = json.dumps({"action": "block", "reason": "leaked PII"})
    middleware = OutputFilterMiddleware()
    result = middleware.after_agent(_state_with_ai_response("sensitive info"), runtime=None)
    assert result is not None
    last = result["messages"][-1]
    assert isinstance(last, AIMessage)
    assert "leaked PII" in last.content


def test_rewrite_action_substitutes_response(mock_user_config, mock_llm):
    mock_user_config.output_filter_rules = [OutputRule(id="r1", name="r1", description="rewrite", action="rewrite")]
    mock_llm["content"] = json.dumps({"action": "rewrite", "reason": "cleaned", "rewritten": "safe content"})
    middleware = OutputFilterMiddleware()
    result = middleware.after_agent(_state_with_ai_response("raw content"), runtime=None)
    assert result is not None
    last = result["messages"][-1]
    assert isinstance(last, AIMessage)
    assert last.content == "safe content"


def test_pass_action_does_nothing(mock_user_config, mock_llm):
    mock_user_config.output_filter_rules = [OutputRule(id="r1", name="r1", description="check")]
    mock_llm["content"] = json.dumps({"action": "pass", "reason": "fine"})
    middleware = OutputFilterMiddleware()
    result = middleware.after_agent(_state_with_ai_response("safe content"), runtime=None)
    assert result is None


def test_redact_action_substitutes_response(mock_user_config, mock_llm):
    mock_user_config.output_filter_rules = [OutputRule(id="r1", name="r1", description="redact", action="redact")]
    mock_llm["content"] = json.dumps({"action": "redact", "reason": "PII", "rewritten": "redacted content"})
    middleware = OutputFilterMiddleware()
    result = middleware.after_agent(_state_with_ai_response("user@example.com"), runtime=None)
    assert result is not None
    assert result["messages"][-1].content == "redacted content"


def test_flag_action_marks_response_without_rewriting(mock_user_config, mock_llm):
    mock_user_config.output_filter_rules = [OutputRule(id="r1", name="r1", description="flag", action="flag")]
    mock_llm["content"] = json.dumps({"action": "flag", "reason": "review later"})
    middleware = OutputFilterMiddleware()
    result = middleware.after_agent(_state_with_ai_response("allowed but noteworthy"), runtime=None)
    assert result is not None
    msg = result["messages"][-1]
    assert msg.content == "allowed but noteworthy"
    assert msg.additional_kwargs["output_filter_flagged"] is True
    assert msg.additional_kwargs["output_filter_reason"] == "review later"


def test_llm_failure_falls_back_to_pass(mock_user_config, monkeypatch):
    mock_user_config.output_filter_rules = [OutputRule(id="r1", name="r1", description="block")]

    fake_model = MagicMock()
    fake_model.invoke = MagicMock(side_effect=RuntimeError("LLM error"))
    monkeypatch.setattr(
        "deerflow.models.create_chat_model",
        lambda _name=None, **_kwargs: fake_model,
    )

    middleware = OutputFilterMiddleware()
    result = middleware.after_agent(_state_with_ai_response("anything"), runtime=None)
    assert result is None
