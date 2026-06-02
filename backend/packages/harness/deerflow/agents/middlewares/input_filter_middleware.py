"""Input filter middleware — evaluates user messages against per-user filter rules."""

import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import override

from langchain.agents import AgentState
from langchain.agents.middleware import AgentMiddleware, ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from deerflow.runtime.user_context import resolve_runtime_user_id
from deerflow.user_config.service import get_user_config_service

logger = logging.getLogger(__name__)

_INPUT_FILTER_EVALUATED_KEY = "input_filter_evaluated"
_INPUT_FILTER_REJECTED_KEY = "input_filter_rejected"
_INPUT_FILTER_FLAGGED_KEY = "input_filter_flagged"


class InputFilterMiddlewareState(AgentState):
    pass


class InputFilterMiddleware(AgentMiddleware[InputFilterMiddlewareState]):
    """Evaluates incoming user messages against per-user input filter rules.

    When rules are defined, this middleware invokes a lightweight LLM call
    to determine whether the input should be accepted, rewritten, or rejected.
    The result is stored in state so downstream components can act on it.
    """

    state_schema = InputFilterMiddlewareState

    def __init__(self, model_name: str | None = None):
        super().__init__()
        self._model_name = model_name

    @override
    def before_agent(self, state: InputFilterMiddlewareState, runtime: Runtime) -> dict | None:
        return self._filter_state(state, runtime)

    @override
    async def abefore_agent(self, state: InputFilterMiddlewareState, runtime: Runtime) -> dict | None:
        return self._filter_state(state, runtime)

    def _filter_state(self, state: InputFilterMiddlewareState, runtime: Runtime) -> dict | None:
        user_id = resolve_runtime_user_id(runtime)
        config = get_user_config_service().get_config(user_id)

        active_rules = [r for r in config.input_filter_rules if r.enabled]
        if not active_rules:
            return None

        messages = state.get("messages", [])
        if not messages:
            return None

        last_message = _find_last_human_message(messages)
        if not isinstance(last_message, HumanMessage):
            return None
        if last_message.additional_kwargs.get(_INPUT_FILTER_EVALUATED_KEY):
            return None

        user_input = last_message.content if isinstance(last_message.content, str) else str(last_message.content)

        filter_result = self._evaluate_rules(user_input, active_rules)

        return _build_state_update_for_filter_result(last_message, filter_result)

    def _evaluate_rules(self, user_input: str, rules: list) -> dict:
        """Evaluate input against rules using LLM.

        Returns dict with keys: action (accept/reject/rewrite), reason, rewritten (optional).
        """
        from deerflow.models import create_chat_model

        rules_text = "\n".join(f"- [{r.action.upper()}] {r.name}: {r.description}" for r in rules)

        prompt = f"""You are an input filter agent. Evaluate the following user input against these rules.

Rules:
{rules_text}

User Input:
{user_input}

Respond with EXACTLY one JSON object (no markdown):
{{"action": "accept" | "reject" | "rewrite" | "flag", "reason": "brief explanation", "rewritten": "rewritten text if action is rewrite, else null"}}"""

        try:
            model = create_chat_model(self._model_name, attach_tracing=False)
            response = model.invoke([HumanMessage(content=prompt)])
            content = response.content if isinstance(response.content, str) else str(response.content)
            return _parse_filter_json(content)
        except Exception:
            logger.warning("Input filter evaluation failed, accepting input by default")
            return {"action": "accept", "reason": "filter evaluation failed"}

    async def _aevaluate_rules(self, user_input: str, rules: list) -> dict:
        """Async version of _evaluate_rules used by async graph execution."""
        from deerflow.models import create_chat_model

        rules_text = "\n".join(f"- [{r.action.upper()}] {r.name}: {r.description}" for r in rules)

        prompt = f"""You are an input filter agent. Evaluate the following user input against these rules.

Rules:
{rules_text}

User Input:
{user_input}

Respond with EXACTLY one JSON object (no markdown):
{{"action": "accept" | "reject" | "rewrite" | "flag", "reason": "brief explanation", "rewritten": "rewritten text if action is rewrite, else null"}}"""

        try:
            model = create_chat_model(self._model_name, attach_tracing=False)
            response = await model.ainvoke([HumanMessage(content=prompt)])
            content = response.content if isinstance(response.content, str) else str(response.content)
            return _parse_filter_json(content)
        except Exception:
            logger.warning("Input filter evaluation failed, accepting input by default")
            return {"action": "accept", "reason": "filter evaluation failed"}

    def _active_rules(self, runtime: Runtime) -> list:
        user_id = resolve_runtime_user_id(runtime)
        config = get_user_config_service().get_config(user_id)
        return [r for r in config.input_filter_rules if r.enabled]

    def _request_decision_target(self, request: ModelRequest) -> HumanMessage | AIMessage | None:
        if request.messages and _is_rejection_message(request.messages[-1]):
            return request.messages[-1]
        last_human = _find_last_human_message(request.messages)
        if isinstance(last_human, HumanMessage) and not last_human.additional_kwargs.get(_INPUT_FILTER_EVALUATED_KEY):
            return last_human
        return None

    @override
    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> ModelResponse | AIMessage:
        """Short-circuit rejected input and make rewrites/flags affect the model call."""
        target = self._request_decision_target(request)
        if _is_rejection_message(target):
            return target
        if target is None:
            return handler(request)

        rules = self._active_rules(request.runtime)
        if not rules:
            return handler(request)

        user_input = target.content if isinstance(target.content, str) else str(target.content)
        result = self._evaluate_rules(user_input, rules)
        modified_request = _override_request_for_filter_result(request, target, result)
        if isinstance(modified_request, AIMessage):
            return modified_request
        return handler(modified_request)

    @override
    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[ModelResponse]],
    ) -> ModelResponse | AIMessage:
        """Async short-circuit/rewrite path for async graph execution."""
        target = self._request_decision_target(request)
        if _is_rejection_message(target):
            return target
        if target is None:
            return await handler(request)

        rules = self._active_rules(request.runtime)
        if not rules:
            return await handler(request)

        user_input = target.content if isinstance(target.content, str) else str(target.content)
        result = await self._aevaluate_rules(user_input, rules)
        modified_request = _override_request_for_filter_result(request, target, result)
        if isinstance(modified_request, AIMessage):
            return modified_request
        return await handler(modified_request)


def _parse_filter_json(content: str) -> dict:
    normalized = content.strip()
    if normalized.startswith("```"):
        normalized = normalized.split("\n", 1)[1].rsplit("```", 1)[0].strip()
    data = json.loads(normalized)
    action = str(data.get("action", "accept")).lower()
    if action not in {"accept", "reject", "rewrite", "flag"}:
        data["action"] = "accept"
    else:
        data["action"] = action
    return data


def _stable_message_id(message: HumanMessage) -> str:
    return message.id or str(uuid.uuid4())


def _find_last_human_message(messages: list) -> HumanMessage | None:
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            return msg
    return None


def _with_evaluated_kwargs(message: HumanMessage, **extra: object) -> dict:
    return {**message.additional_kwargs, _INPUT_FILTER_EVALUATED_KEY: True, **extra}


def _is_rejection_message(message: object) -> bool:
    return isinstance(message, AIMessage) and bool(message.additional_kwargs.get(_INPUT_FILTER_REJECTED_KEY))


def _build_rejection_message(message: HumanMessage, reason: str) -> AIMessage:
    return AIMessage(
        content=reason or "Your input was filtered by policy rules.",
        id=_stable_message_id(message),
        additional_kwargs={
            _INPUT_FILTER_REJECTED_KEY: True,
            "hide_from_ui": False,
        },
    )


def _build_rewritten_message(message: HumanMessage, rewritten: str) -> HumanMessage:
    return HumanMessage(
        content=rewritten,
        id=message.id,
        name=message.name,
        additional_kwargs=_with_evaluated_kwargs(message, input_filter_action="rewrite"),
    )


def _build_flag_messages(message: HumanMessage, reason: str) -> list:
    stable_id = _stable_message_id(message)
    flag_message = SystemMessage(
        content="\n".join(
            [
                "<input-filter-flag>",
                reason or "The input matched a flag rule. Proceed carefully.",
                "</input-filter-flag>",
            ]
        ),
        id=stable_id,
        additional_kwargs={
            "hide_from_ui": True,
            _INPUT_FILTER_FLAGGED_KEY: True,
        },
    )
    user_message = HumanMessage(
        content=message.content,
        id=f"{stable_id}__input_filter_user",
        name=message.name,
        additional_kwargs=_with_evaluated_kwargs(message, input_filter_action="flag"),
    )
    return [flag_message, user_message]


def _build_state_update_for_filter_result(message: HumanMessage, result: dict) -> dict | None:
    action = str(result.get("action", "accept")).lower()
    reason = str(result.get("reason") or "")

    if action == "reject":
        return {"messages": [_build_rejection_message(message, reason)]}

    if action == "rewrite" and result.get("rewritten"):
        return {"messages": [_build_rewritten_message(message, str(result["rewritten"]))]}

    if action == "flag":
        return {"messages": _build_flag_messages(message, reason)}

    return None


def _replace_message(messages: list, original: HumanMessage, replacements: list) -> list:
    next_messages = []
    replaced = False
    for msg in messages:
        if msg is original:
            next_messages.extend(replacements)
            replaced = True
        else:
            next_messages.append(msg)
    if not replaced:
        next_messages.extend(replacements)
    return next_messages


def _override_request_for_filter_result(request: ModelRequest, message: HumanMessage, result: dict) -> ModelRequest | AIMessage:
    action = str(result.get("action", "accept")).lower()
    reason = str(result.get("reason") or "")

    if action == "reject":
        return _build_rejection_message(message, reason)

    if action == "rewrite" and result.get("rewritten"):
        rewritten = _build_rewritten_message(message, str(result["rewritten"]))
        return request.override(messages=_replace_message(request.messages, message, [rewritten]))

    if action == "flag":
        return request.override(messages=_replace_message(request.messages, message, _build_flag_messages(message, reason)))

    return request
