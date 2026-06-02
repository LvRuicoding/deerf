"""Tests for the DAG planner LLM integration and the executor dispatch helper.

The dispatch tests temporarily restore the real :mod:`deerflow.subagents.executor`
module (conftest.py replaces it with a MagicMock to avoid circular imports during
test collection). This lets us exercise the real ``SubagentStatus`` enum without
the rest of the test suite paying the import cost.
"""

from __future__ import annotations

import json
import sys
from unittest.mock import MagicMock

import pytest

from deerflow.dag.models import TaskDAG, TaskNode, TaskStatus


class TestPlanner:
    def test_plan_dag_parses_clean_json(self, monkeypatch):
        from deerflow.dag import planner

        fake_response = MagicMock(
            content=json.dumps(
                {
                    "goal": "do thing",
                    "nodes": [
                        {"id": "t1", "description": "step one", "agent_type": "general-purpose", "prompt": "p1", "dependencies": []},
                        {"id": "t2", "description": "step two", "agent_type": "general-purpose", "prompt": "p2", "dependencies": ["t1"]},
                    ],
                }
            )
        )
        fake_model = MagicMock()
        fake_model.invoke = MagicMock(return_value=fake_response)
        monkeypatch.setattr("deerflow.models.create_chat_model", lambda _name=None, **_kwargs: fake_model)

        dag = planner.plan_dag("do thing")
        assert dag.goal == "do thing"
        assert [n.id for n in dag.nodes] == ["t1", "t2"]

    def test_plan_dag_strips_markdown_fences(self, monkeypatch):
        from deerflow.dag import planner

        wrapped = "```json\n" + json.dumps({"goal": "g", "nodes": [{"id": "a", "description": "a"}]}) + "\n```"
        fake_response = MagicMock(content=wrapped)
        fake_model = MagicMock()
        fake_model.invoke = MagicMock(return_value=fake_response)
        monkeypatch.setattr("deerflow.models.create_chat_model", lambda _name=None, **_kwargs: fake_model)

        dag = planner.plan_dag("g")
        assert [n.id for n in dag.nodes] == ["a"]

    def test_plan_dag_raises_on_bad_json(self, monkeypatch):
        from deerflow.dag import planner

        fake_response = MagicMock(content="not json at all")
        fake_model = MagicMock()
        fake_model.invoke = MagicMock(return_value=fake_response)
        monkeypatch.setattr("deerflow.models.create_chat_model", lambda _name=None, **_kwargs: fake_model)

        with pytest.raises(ValueError, match="Failed to parse"):
            planner.plan_dag("g")

    def test_plan_dag_raises_on_invalid_dag(self, monkeypatch):
        from deerflow.dag import planner

        fake_response = MagicMock(
            content=json.dumps(
                {
                    "goal": "g",
                    "nodes": [{"id": "a", "description": "a", "dependencies": ["ghost"]}],
                }
            )
        )
        fake_model = MagicMock()
        fake_model.invoke = MagicMock(return_value=fake_response)
        monkeypatch.setattr("deerflow.models.create_chat_model", lambda _name=None, **_kwargs: fake_model)

        with pytest.raises(ValueError, match="Invalid DAG structure"):
            planner.plan_dag("g")


class _FakeStatusValue:
    """Replacement for SubagentStatus members in tests.

    Each instance carries a ``.value`` attribute (so ``status.value`` keeps
    working for error formatting) and supports identity-based comparison
    against itself.
    """

    def __init__(self, value: str) -> None:
        self.value = value


class _FakeStatusEnum:
    COMPLETED = _FakeStatusValue("completed")
    FAILED = _FakeStatusValue("failed")


@pytest.fixture
def _stub_subagents(monkeypatch):
    """Replace the executor module-level ``SubagentStatus`` with controllable sentinels.

    conftest.py replaces ``deerflow.subagents.executor`` with a MagicMock to
    break a circular import. The real ``SubagentStatus`` enum is therefore
    unavailable; we substitute a plain class that exposes ``.COMPLETED`` and
    ``.FAILED`` attributes so dispatch_to_subagent's ``result.status ==
    SubagentStatus.COMPLETED`` check works against our fake results.
    """
    sys.modules["deerflow.subagents.executor"].SubagentStatus = _FakeStatusEnum
    return _FakeStatusEnum


class TestDispatchToSubagent:
    @pytest.mark.asyncio
    async def test_unknown_agent_type_raises_value_error(self, monkeypatch):
        import deerflow.subagents as subagents_module

        monkeypatch.setattr(subagents_module, "get_subagent_config", lambda *_a, **_k: None, raising=False)
        monkeypatch.setattr(subagents_module, "get_available_subagent_names", lambda *_a, **_k: ["general-purpose", "bash"], raising=False)

        from deerflow.dag import executor

        node = TaskNode(id="t1", description="x", agent_type="unknown-type")
        with pytest.raises(ValueError, match="Unknown subagent type"):
            await executor.dispatch_to_subagent(node, {})

    @pytest.mark.asyncio
    async def test_dispatch_calls_subagent_executor_and_returns_result(self, monkeypatch, _stub_subagents):
        import deerflow.subagents as subagents_module
        import deerflow.tools as tools_module

        fake_status = _stub_subagents
        fake_config = MagicMock(name="fake-subagent-config")
        monkeypatch.setattr(subagents_module, "get_subagent_config", lambda *_a, **_k: fake_config, raising=False)
        monkeypatch.setattr(subagents_module, "get_available_subagent_names", lambda *_a, **_k: ["general-purpose"], raising=False)

        fake_result = MagicMock()
        fake_result.status = fake_status.COMPLETED
        fake_result.result = "all done"
        fake_result.error = None

        captured: dict = {}

        class FakeExecutor:
            def __init__(self, **kwargs):
                captured["init_kwargs"] = kwargs

            def execute(self, prompt: str):
                captured["prompt"] = prompt
                return fake_result

        monkeypatch.setattr(subagents_module, "SubagentExecutor", FakeExecutor, raising=False)
        monkeypatch.setattr(tools_module, "get_available_tools", lambda **_kw: [], raising=False)

        from deerflow.dag import executor as dag_executor

        node = TaskNode(id="t1", description="run something", agent_type="general-purpose", prompt="the prompt")
        out = await dag_executor.dispatch_to_subagent(node, {"prev": "earlier result"})
        assert out == "all done"
        assert "earlier result" in captured["prompt"]
        assert "the prompt" in captured["prompt"]

    @pytest.mark.asyncio
    async def test_dispatch_raises_on_subagent_failure(self, monkeypatch, _stub_subagents):
        import deerflow.subagents as subagents_module
        import deerflow.tools as tools_module

        fake_status = _stub_subagents
        fake_config = MagicMock()
        monkeypatch.setattr(subagents_module, "get_subagent_config", lambda *_a, **_k: fake_config, raising=False)
        monkeypatch.setattr(subagents_module, "get_available_subagent_names", lambda *_a, **_k: ["general-purpose"], raising=False)

        failed = MagicMock()
        failed.status = fake_status.FAILED
        failed.result = None
        failed.error = "subagent crashed"

        class FakeExecutor:
            def __init__(self, **_kwargs):
                pass

            def execute(self, _prompt: str):
                return failed

        monkeypatch.setattr(subagents_module, "SubagentExecutor", FakeExecutor, raising=False)
        monkeypatch.setattr(tools_module, "get_available_tools", lambda **_kw: [], raising=False)

        from deerflow.dag import executor as dag_executor

        node = TaskNode(id="t1", description="run", agent_type="general-purpose")
        with pytest.raises(RuntimeError, match="subagent crashed"):
            await dag_executor.dispatch_to_subagent(node, {})


class TestPlanAndExecute:
    @pytest.mark.asyncio
    async def test_review_callback_can_abort_execution(self, monkeypatch):
        from deerflow.dag import executor as dag_executor

        planned = TaskDAG(goal="g", nodes=[TaskNode(id="a", description="a")])
        monkeypatch.setattr(dag_executor, "plan_dag", lambda *_a, **_kw: planned)

        async def on_plan_ready(_dag):
            return False  # user rejects

        result = await dag_executor.plan_and_execute("g", on_plan_ready=on_plan_ready)
        # Returned without executing — node still PENDING
        assert result.nodes[0].status == TaskStatus.PENDING

    @pytest.mark.asyncio
    async def test_review_approve_proceeds_to_execution(self, monkeypatch):
        from deerflow.dag import executor as dag_executor

        planned = TaskDAG(goal="g", nodes=[TaskNode(id="a", description="a")])
        monkeypatch.setattr(dag_executor, "plan_dag", lambda *_a, **_kw: planned)

        async def fake_dispatch(node, _deps, **_kw):
            return f"ran {node.id}"

        monkeypatch.setattr(dag_executor, "dispatch_to_subagent", fake_dispatch)

        async def on_plan_ready(_dag):
            return True

        result = await dag_executor.plan_and_execute("g", on_plan_ready=on_plan_ready)
        assert result.nodes[0].status == TaskStatus.DONE
        assert result.nodes[0].result == "ran a"

    @pytest.mark.asyncio
    async def test_review_callback_can_modify_plan_before_execution(self, monkeypatch):
        from deerflow.dag import executor as dag_executor

        planned = TaskDAG(goal="g", nodes=[TaskNode(id="a", description="a")])
        modified = TaskDAG(goal="g2", nodes=[TaskNode(id="b", description="b")])
        monkeypatch.setattr(dag_executor, "plan_dag", lambda *_a, **_kw: planned)

        async def fake_dispatch(node, _deps, **_kw):
            return f"ran {node.id}"

        monkeypatch.setattr(dag_executor, "dispatch_to_subagent", fake_dispatch)

        async def on_plan_ready(_dag):
            return modified

        result = await dag_executor.plan_and_execute("g", on_plan_ready=on_plan_ready)
        assert result.goal == "g2"
        assert [n.id for n in result.nodes] == ["b"]
        assert result.nodes[0].status == TaskStatus.DONE
        assert result.nodes[0].result == "ran b"
