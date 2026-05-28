"""Tests for per-user pipeline configuration persistence and isolation."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from deerflow.user_config.models import FilterRule, OutputRule, UserPipelineConfig, UserPreferences
from deerflow.user_config.service import UserConfigService


@pytest.fixture
def service(tmp_path, monkeypatch):
    """Build a service that writes into tmp_path/users/{user_id}/pipeline_config.json."""
    base = tmp_path

    def user_dir(user_id: str):
        path = base / "users" / user_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    fake_paths = MagicMock()
    fake_paths.user_dir = user_dir
    monkeypatch.setattr("deerflow.user_config.service.get_paths", lambda: fake_paths)
    return UserConfigService()


class TestDefaults:
    def test_returns_empty_config_for_new_user(self, service):
        config = service.get_config("alice")
        assert isinstance(config, UserPipelineConfig)
        assert config.input_filter_rules == []
        assert config.output_filter_rules == []
        assert isinstance(config.preferences, UserPreferences)
        assert config.preferences.graphrag_enabled is True
        assert config.preferences.dag_auto_approve is False


class TestPersistence:
    def test_save_and_reload(self, service, tmp_path):
        rule = FilterRule(id="rule1", name="No PII", description="reject PII", action="reject", priority=10)
        config = UserPipelineConfig(input_filter_rules=[rule])
        service.save_config("alice", config)

        # Bypass cache by invalidating
        service.invalidate_cache("alice")
        loaded = service.get_config("alice")
        assert len(loaded.input_filter_rules) == 1
        assert loaded.input_filter_rules[0].id == "rule1"
        # Verify it was written to disk under the right path
        assert (tmp_path / "users" / "alice" / "pipeline_config.json").exists()


class TestUserIsolation:
    def test_users_have_isolated_configs(self, service):
        alice_rule = FilterRule(id="a1", name="Alice", description="alice", action="reject")
        bob_rule = FilterRule(id="b1", name="Bob", description="bob", action="rewrite")
        service.add_input_rule("alice", alice_rule)
        service.add_input_rule("bob", bob_rule)

        alice_config = service.get_config("alice")
        bob_config = service.get_config("bob")
        assert [r.id for r in alice_config.input_filter_rules] == ["a1"]
        assert [r.id for r in bob_config.input_filter_rules] == ["b1"]


class TestRuleManagement:
    def test_add_input_rule_sorts_by_priority(self, service):
        service.add_input_rule("alice", FilterRule(id="low", name="low", description="", priority=1))
        service.add_input_rule("alice", FilterRule(id="high", name="high", description="", priority=10))
        service.add_input_rule("alice", FilterRule(id="mid", name="mid", description="", priority=5))

        rules = service.get_config("alice").input_filter_rules
        assert [r.id for r in rules] == ["high", "mid", "low"]

    def test_add_input_rule_replaces_existing_by_id(self, service):
        service.add_input_rule("alice", FilterRule(id="r1", name="v1", description=""))
        service.add_input_rule("alice", FilterRule(id="r1", name="v2", description=""))
        rules = service.get_config("alice").input_filter_rules
        assert len(rules) == 1
        assert rules[0].name == "v2"

    def test_remove_input_rule(self, service):
        service.add_input_rule("alice", FilterRule(id="r1", name="r1", description=""))
        service.add_input_rule("alice", FilterRule(id="r2", name="r2", description=""))
        service.remove_input_rule("alice", "r1")
        rules = service.get_config("alice").input_filter_rules
        assert [r.id for r in rules] == ["r2"]

    def test_set_output_rules_replaces_all(self, service):
        service.add_output_rule("alice", OutputRule(id="o1", name="o1", description=""))
        service.set_output_rules("alice", [OutputRule(id="o2", name="o2", description="")])
        rules = service.get_config("alice").output_filter_rules
        assert [r.id for r in rules] == ["o2"]


class TestPreferences:
    def test_update_preferences(self, service):
        prefs = UserPreferences(language="zh", verbosity="detailed", dag_auto_approve=True, graphrag_enabled=False, max_concurrent_tasks=5)
        service.update_preferences("alice", prefs)
        loaded = service.get_config("alice")
        assert loaded.preferences.language == "zh"
        assert loaded.preferences.dag_auto_approve is True
        assert loaded.preferences.graphrag_enabled is False
        assert loaded.preferences.max_concurrent_tasks == 5
