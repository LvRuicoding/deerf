"""Input filter middleware — evaluates user messages against per-user filter rules."""

import logging
from typing import override

from langchain.agents import AgentState
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from deerflow.runtime.user_context import resolve_runtime_user_id
from deerflow.user_config.service import get_user_config_service

logger = logging.getLogger(__name__)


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
        user_id = resolve_runtime_user_id(runtime)
        config = get_user_config_service().get_config(user_id)

        active_rules = [r for r in config.input_filter_rules if r.enabled]
        if not active_rules:
            return None

        messages = state.get("messages", [])
        if not messages:
            return None

        last_message = messages[-1]
        if not isinstance(last_message, HumanMessage):
            return None

        user_input = last_message.content if isinstance(last_message.content, str) else str(last_message.content)

        filter_result = self._evaluate_rules(user_input, active_rules)

        if filter_result["action"] == "reject":
            from langchain_core.messages import AIMessage

            rejection_msg = AIMessage(content=filter_result.get("reason", "Your input was filtered by policy rules."))
            return {"messages": [rejection_msg]}

        if filter_result["action"] == "rewrite" and filter_result.get("rewritten"):
            rewritten = HumanMessage(content=filter_result["rewritten"])
            new_messages = list(messages[:-1]) + [rewritten]
            return {"messages": new_messages}

        return None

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
{{"action": "accept" | "reject" | "rewrite", "reason": "brief explanation", "rewritten": "rewritten text if action is rewrite, else null"}}"""

        try:
            model = create_chat_model(self._model_name)
            response = model.invoke([HumanMessage(content=prompt)])
            import json

            content = response.content if isinstance(response.content, str) else str(response.content)
            content = content.strip()
            if content.startswith("```"):
                content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
            return json.loads(content)
        except Exception:
            logger.warning("Input filter evaluation failed, accepting input by default")
            return {"action": "accept", "reason": "filter evaluation failed"}
