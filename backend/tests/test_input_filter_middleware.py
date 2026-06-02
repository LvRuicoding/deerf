"""Tests for InputFilterMiddleware — per-user rule evaluation and action handling."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from deerflow.agents.middlewares.input_filter_middleware import InputFilterMiddleware
from deerflow.user_config.models import FilterRule, UserPipelineConfig


@pytest.fixture
def mock_user_config(monkeypatch):
    """Patch get_user_config_service to return a controllable config."""
    config = UserPipelineConfig()

    fake_service = MagicMock()
    fake_service.get_config = MagicMock(return_value=config)
    monkeypatch.setattr(
        "deerflow.agents.middlewares.input_filter_middleware.get_user_config_service",
        lambda: fake_service,
    )
    monkeypatch.setattr(
        "deerflow.agents.middlewares.input_filter_middleware.resolve_runtime_user_id",
        lambda _runtime: "test-user",
    )
    return config


@pytest.fixture
def mock_llm(monkeypatch):
    """Stub create_chat_model at its source so the local import inside the middleware sees the stub."""
    response_holder = {"content": json.dumps({"action": "accept", "reason": "ok"})}

    fake_model = MagicMock()
    fake_model.invoke = MagicMock(side_effect=lambda _msgs: MagicMock(content=response_holder["content"]))
    monkeypatch.setattr(
        "deerflow.models.create_chat_model",
        lambda _name=None, **_kwargs: fake_model,
    )
    return response_holder


def _state(user_text: str) -> dict:
    return {"messages": [HumanMessage(content=user_text)]}


def test_no_rules_no_op(mock_user_config):
    middleware = InputFilterMiddleware()
    state = _state("hello")
    result = middleware.before_agent(state, runtime=None)
    assert result is None


def test_no_human_message_no_op(mock_user_config):
    mock_user_config.input_filter_rules = [FilterRule(id="r1", name="r1", description="block", action="reject")]
    middleware = InputFilterMiddleware()
    result = middleware.before_agent({"messages": [AIMessage(content="hi")]}, runtime=None)
    assert result is None


def test_reject_action_injects_aimessage(mock_user_config, mock_llm):
    mock_user_config.input_filter_rules = [FilterRule(id="r1", name="r1", description="block", action="reject")]
    mock_llm["content"] = json.dumps({"action": "reject", "reason": "policy violation"})
    middleware = InputFilterMiddleware()
    result = middleware.before_agent(_state("forbidden topic"), runtime=None)
    assert result is not None
    msg = result["messages"][0]
    assert isinstance(msg, AIMessage)
    assert "policy violation" in msg.content


def test_rewrite_action_replaces_last_human_message(mock_user_config, mock_llm):
    mock_user_config.input_filter_rules = [FilterRule(id="r1", name="r1", description="clean", action="rewrite")]
    mock_llm["content"] = json.dumps({"action": "rewrite", "reason": "cleaned", "rewritten": "cleaned text"})
    middleware = InputFilterMiddleware()
    state = _state("messy text")
    result = middleware.before_agent(state, runtime=None)
    assert result is not None
    last = result["messages"][-1]
    assert isinstance(last, HumanMessage)
    assert last.content == "cleaned text"
    assert last.additional_kwargs["input_filter_evaluated"] is True


def test_flag_action_injects_hidden_system_message(mock_user_config, mock_llm):
    mock_user_config.input_filter_rules = [FilterRule(id="r1", name="r1", description="flag", action="flag")]
    mock_llm["content"] = json.dumps({"action": "flag", "reason": "needs care"})
    middleware = InputFilterMiddleware()
    result = middleware.before_agent(_state("risky text"), runtime=None)
    assert result is not None
    flag_msg, user_msg = result["messages"]
    assert isinstance(flag_msg, SystemMessage)
    assert flag_msg.additional_kwargs["hide_from_ui"] is True
    assert "needs care" in flag_msg.content
    assert isinstance(user_msg, HumanMessage)
    assert user_msg.content == "risky text"
    assert user_msg.additional_kwargs["input_filter_evaluated"] is True


def test_accept_action_does_nothing(mock_user_config, mock_llm):
    mock_user_config.input_filter_rules = [FilterRule(id="r1", name="r1", description="allow", action="reject")]
    mock_llm["content"] = json.dumps({"action": "accept", "reason": "fine"})
    middleware = InputFilterMiddleware()
    result = middleware.before_agent(_state("normal text"), runtime=None)
    assert result is None


def test_llm_failure_falls_back_to_accept(mock_user_config, monkeypatch):
    mock_user_config.input_filter_rules = [FilterRule(id="r1", name="r1", description="block", action="reject")]

    fake_model = MagicMock()
    fake_model.invoke = MagicMock(side_effect=RuntimeError("LLM error"))
    monkeypatch.setattr(
        "deerflow.models.create_chat_model",
        lambda _name=None, **_kwargs: fake_model,
    )

    middleware = InputFilterMiddleware()
    result = middleware.before_agent(_state("anything"), runtime=None)
    # Default-allow on failure
    assert result is None


def test_wrap_model_call_short_circuits_rejected_input(mock_user_config, mock_llm):
    mock_user_config.input_filter_rules = [FilterRule(id="r1", name="r1", description="block", action="reject")]
    mock_llm["content"] = json.dumps({"action": "reject", "reason": "blocked"})
    middleware = InputFilterMiddleware()
    request = MagicMock()
    request.messages = [HumanMessage(content="blocked request", id="m1")]
    request.runtime = None

    handler = MagicMock()
    result = middleware.wrap_model_call(request, handler)

    assert isinstance(result, AIMessage)
    assert result.content == "blocked"
    assert result.additional_kwargs["input_filter_rejected"] is True
    handler.assert_not_called()
