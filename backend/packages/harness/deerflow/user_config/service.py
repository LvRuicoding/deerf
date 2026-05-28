"""Service layer for per-user config persistence."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from threading import Lock

from deerflow.config.paths import get_paths
from deerflow.user_config.models import FilterRule, OutputRule, UserPipelineConfig, UserPreferences

logger = logging.getLogger(__name__)

_CONFIG_FILENAME = "pipeline_config.json"


class UserConfigService:
    """Manages per-user pipeline configuration with file-based persistence."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._cache: dict[str, UserPipelineConfig] = {}

    def _config_path(self, user_id: str) -> Path:
        return get_paths().user_dir(user_id) / _CONFIG_FILENAME

    def get_config(self, user_id: str) -> UserPipelineConfig:
        if user_id in self._cache:
            return self._cache[user_id]

        path = self._config_path(user_id)
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                config = UserPipelineConfig.model_validate(data)
            except Exception:
                logger.warning("Failed to load user config for %s, using defaults", user_id)
                config = UserPipelineConfig()
        else:
            config = UserPipelineConfig()

        self._cache[user_id] = config
        return config

    def save_config(self, user_id: str, config: UserPipelineConfig) -> None:
        path = self._config_path(user_id)
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(config.model_dump_json(indent=2), encoding="utf-8")
            self._cache[user_id] = config

    def update_preferences(self, user_id: str, preferences: UserPreferences) -> UserPipelineConfig:
        config = self.get_config(user_id)
        config.preferences = preferences
        self.save_config(user_id, config)
        return config

    def set_input_rules(self, user_id: str, rules: list[FilterRule]) -> UserPipelineConfig:
        config = self.get_config(user_id)
        config.input_filter_rules = rules
        self.save_config(user_id, config)
        return config

    def add_input_rule(self, user_id: str, rule: FilterRule) -> UserPipelineConfig:
        config = self.get_config(user_id)
        config.input_filter_rules = [r for r in config.input_filter_rules if r.id != rule.id]
        config.input_filter_rules.append(rule)
        config.input_filter_rules.sort(key=lambda r: -r.priority)
        self.save_config(user_id, config)
        return config

    def remove_input_rule(self, user_id: str, rule_id: str) -> UserPipelineConfig:
        config = self.get_config(user_id)
        config.input_filter_rules = [r for r in config.input_filter_rules if r.id != rule_id]
        self.save_config(user_id, config)
        return config

    def set_output_rules(self, user_id: str, rules: list[OutputRule]) -> UserPipelineConfig:
        config = self.get_config(user_id)
        config.output_filter_rules = rules
        self.save_config(user_id, config)
        return config

    def add_output_rule(self, user_id: str, rule: OutputRule) -> UserPipelineConfig:
        config = self.get_config(user_id)
        config.output_filter_rules = [r for r in config.output_filter_rules if r.id != rule.id]
        config.output_filter_rules.append(rule)
        config.output_filter_rules.sort(key=lambda r: -r.priority)
        self.save_config(user_id, config)
        return config

    def remove_output_rule(self, user_id: str, rule_id: str) -> UserPipelineConfig:
        config = self.get_config(user_id)
        config.output_filter_rules = [r for r in config.output_filter_rules if r.id != rule_id]
        self.save_config(user_id, config)
        return config

    def invalidate_cache(self, user_id: str) -> None:
        self._cache.pop(user_id, None)


_service: UserConfigService | None = None


def get_user_config_service() -> UserConfigService:
    global _service
    if _service is None:
        _service = UserConfigService()
    return _service
