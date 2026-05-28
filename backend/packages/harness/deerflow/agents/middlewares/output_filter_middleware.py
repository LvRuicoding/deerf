"""Output filter middleware — applies per-user output rules before delivering results."""

import logging
from typing import override

from langchain.agents import AgentState
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.runtime import Runtime

from deerflow.runtime.user_context import resolve_runtime_user_id
from deerflow.user_config.service import get_user_config_service

logger = logging.getLogger(__name__)


class OutputFilterMiddlewareState(AgentState):
    pass


class OutputFilterMiddleware(AgentMiddleware[OutputFilterMiddlewareState]):
    """Filters agent output through per-user output rules before delivery.

    Evaluates the final AI response against the user's output rules and
    can rewrite, redact, or block content as configured.
    """

    state_schema = OutputFilterMiddlewareState

    def __init__(self, model_name: str | None = None):
        super().__init__()
        self._model_name = model_name

    @override
    def after_agent(self, state: OutputFilterMiddlewareState, runtime: Runtime) -> dict | None:
        user_id = resolve_runtime_user_id(runtime)
        config = get_user_config_service().get_config(user_id)

        active_rules = [r for r in config.output_filter_rules if r.enabled]
        if not active_rules:
            return None

        messages = state.get("messages", [])
        if not messages:
            return None

        last_message = messages[-1]
        if not isinstance(last_message, AIMessage):
            return None

        if last_message.tool_calls:
            return None

        content = last_message.content if isinstance(last_message.content, str) else str(last_message.content)
        if not content.strip():
            return None

        filter_result = self._evaluate_output(content, active_rules)

        if filter_result["action"] == "block":
            blocked_msg = AIMessage(content=filter_result.get("reason", "This response was blocked by output policy."))
            new_messages = list(messages[:-1]) + [blocked_msg]
            return {"messages": new_messages}

        if filter_result["action"] == "rewrite" and filter_result.get("rewritten"):
            rewritten_msg = AIMessage(content=filter_result["rewritten"], id=last_message.id)
            new_messages = list(messages[:-1]) + [rewritten_msg]
            return {"messages": new_messages}

        if filter_result["action"] == "redact" and filter_result.get("rewritten"):
            redacted_msg = AIMessage(content=filter_result["rewritten"], id=last_message.id)
            new_messages = list(messages[:-1]) + [redacted_msg]
            return {"messages": new_messages}

        return None

    def _evaluate_output(self, content: str, rules: list) -> dict:
        """Evaluate output against rules using LLM.

        Returns dict with keys: action (pass/rewrite/redact/block), reason, rewritten (optional).
        """
        from deerflow.models import create_chat_model

        rules_text = "\n".join(f"- [{r.action.upper()}] {r.name}: {r.description}" for r in rules)

        prompt = f"""You are an output filter agent. Evaluate the following AI response against these output rules.

Rules:
{rules_text}

AI Response:
{content}

Respond with EXACTLY one JSON object (no markdown):
{{"action": "pass" | "rewrite" | "redact" | "block", "reason": "brief explanation", "rewritten": "filtered text if action is rewrite or redact, else null"}}"""

        try:
            model = create_chat_model(self._model_name)
            response = model.invoke([HumanMessage(content=prompt)])
            import json

            resp_content = response.content if isinstance(response.content, str) else str(response.content)
            resp_content = resp_content.strip()
            if resp_content.startswith("```"):
                resp_content = resp_content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
            return json.loads(resp_content)
        except Exception:
            logger.warning("Output filter evaluation failed, passing output through")
            return {"action": "pass", "reason": "filter evaluation failed"}
