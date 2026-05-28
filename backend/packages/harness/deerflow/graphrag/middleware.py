"""GraphRAG middleware — updates knowledge graph and injects context."""

import logging
import threading
from typing import override

from langchain.agents import AgentState
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from deerflow.runtime.user_context import resolve_runtime_user_id
from deerflow.user_config.service import get_user_config_service

logger = logging.getLogger(__name__)


class GraphRAGMiddlewareState(AgentState):
    pass


class GraphRAGMiddleware(AgentMiddleware[GraphRAGMiddlewareState]):
    """Middleware that:
    1. Injects relevant knowledge graph context before the agent runs
    2. Asynchronously updates the knowledge graph after the agent completes
    """

    state_schema = GraphRAGMiddlewareState

    def __init__(self, model_name: str | None = None):
        super().__init__()
        self._model_name = model_name

    @override
    def before_agent(self, state: GraphRAGMiddlewareState, runtime: Runtime) -> dict | None:
        user_id = resolve_runtime_user_id(runtime)
        config = get_user_config_service().get_config(user_id)

        if not config.preferences.graphrag_enabled:
            return None

        messages = state.get("messages", [])
        if not messages:
            return None

        last_human = None
        for msg in reversed(messages):
            if isinstance(msg, HumanMessage):
                last_human = msg
                break

        if last_human is None:
            return None

        query = last_human.content if isinstance(last_human.content, str) else str(last_human.content)

        from deerflow.graphrag.retriever import retrieve_context

        context = retrieve_context(user_id, query)
        if not context:
            return None

        # Inject graph context into the last human message
        augmented_content = f"{query}\n\n{context}"
        augmented_msg = HumanMessage(content=augmented_content, id=last_human.id)
        new_messages = [augmented_msg if (isinstance(m, HumanMessage) and m.id == last_human.id) else m for m in messages]
        return {"messages": new_messages}

    @override
    def after_agent(self, state: GraphRAGMiddlewareState, runtime: Runtime) -> dict | None:
        user_id = resolve_runtime_user_id(runtime)
        config = get_user_config_service().get_config(user_id)

        if not config.preferences.graphrag_enabled:
            return None

        messages = state.get("messages", [])
        if len(messages) < 2:
            return None

        # Extract text from recent messages for graph update
        recent_text_parts = []
        for msg in messages[-4:]:
            content = msg.content if isinstance(msg.content, str) else str(msg.content)
            if content.strip():
                recent_text_parts.append(content)

        if not recent_text_parts:
            return None

        text = "\n".join(recent_text_parts)

        # Run extraction in background to avoid blocking
        threading.Thread(
            target=self._update_graph,
            args=(user_id, text),
            daemon=True,
        ).start()

        return None

    def _update_graph(self, user_id: str, text: str) -> None:
        try:
            from deerflow.graphrag.indexer import extract_entities_and_relations
            from deerflow.graphrag.store import get_graphrag_store

            entities, relations = extract_entities_and_relations(text, model_name=self._model_name)
            if entities:
                store = get_graphrag_store()
                store.add_entities(user_id, entities)
                if relations:
                    store.add_relations(user_id, relations)
                logger.debug("GraphRAG updated for user %s: %d entities, %d relations", user_id, len(entities), len(relations))
        except Exception:
            logger.warning("GraphRAG background update failed for user %s", user_id, exc_info=True)
