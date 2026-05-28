"""User pipeline configuration API router."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from deerflow.runtime.user_context import get_effective_user_id
from deerflow.user_config.models import FilterRule, OutputRule, UserPipelineConfig, UserPreferences
from deerflow.user_config.service import get_user_config_service

router = APIRouter(prefix="/api/user-config", tags=["user-config"])


class UserConfigResponse(BaseModel):
    """Full user pipeline configuration response."""

    input_filter_rules: list[FilterRule] = Field(default_factory=list)
    output_filter_rules: list[OutputRule] = Field(default_factory=list)
    preferences: UserPreferences = Field(default_factory=UserPreferences)


@router.get(
    "",
    response_model=UserConfigResponse,
    summary="Get User Pipeline Config",
)
async def get_config() -> UserConfigResponse:
    user_id = get_effective_user_id()
    config = get_user_config_service().get_config(user_id)
    return UserConfigResponse(**config.model_dump())


@router.put(
    "",
    response_model=UserConfigResponse,
    summary="Replace User Pipeline Config",
)
async def replace_config(request: UserConfigResponse) -> UserConfigResponse:
    user_id = get_effective_user_id()
    config = UserPipelineConfig(**request.model_dump())
    get_user_config_service().save_config(user_id, config)
    return UserConfigResponse(**config.model_dump())


@router.patch(
    "/preferences",
    response_model=UserConfigResponse,
    summary="Update User Preferences",
)
async def update_preferences(request: UserPreferences) -> UserConfigResponse:
    user_id = get_effective_user_id()
    config = get_user_config_service().update_preferences(user_id, request)
    return UserConfigResponse(**config.model_dump())


@router.put(
    "/input-rules",
    response_model=UserConfigResponse,
    summary="Replace All Input Filter Rules",
)
async def set_input_rules(rules: list[FilterRule]) -> UserConfigResponse:
    user_id = get_effective_user_id()
    config = get_user_config_service().set_input_rules(user_id, rules)
    return UserConfigResponse(**config.model_dump())


@router.post(
    "/input-rules",
    response_model=UserConfigResponse,
    summary="Add or Update Input Filter Rule",
)
async def add_input_rule(rule: FilterRule) -> UserConfigResponse:
    user_id = get_effective_user_id()
    config = get_user_config_service().add_input_rule(user_id, rule)
    return UserConfigResponse(**config.model_dump())


@router.delete(
    "/input-rules/{rule_id}",
    response_model=UserConfigResponse,
    summary="Delete Input Filter Rule",
)
async def delete_input_rule(rule_id: str) -> UserConfigResponse:
    user_id = get_effective_user_id()
    svc = get_user_config_service()
    config = svc.get_config(user_id)
    if not any(r.id == rule_id for r in config.input_filter_rules):
        raise HTTPException(status_code=404, detail=f"Input rule '{rule_id}' not found.")
    config = svc.remove_input_rule(user_id, rule_id)
    return UserConfigResponse(**config.model_dump())


@router.put(
    "/output-rules",
    response_model=UserConfigResponse,
    summary="Replace All Output Filter Rules",
)
async def set_output_rules(rules: list[OutputRule]) -> UserConfigResponse:
    user_id = get_effective_user_id()
    config = get_user_config_service().set_output_rules(user_id, rules)
    return UserConfigResponse(**config.model_dump())


@router.post(
    "/output-rules",
    response_model=UserConfigResponse,
    summary="Add or Update Output Filter Rule",
)
async def add_output_rule(rule: OutputRule) -> UserConfigResponse:
    user_id = get_effective_user_id()
    config = get_user_config_service().add_output_rule(user_id, rule)
    return UserConfigResponse(**config.model_dump())


@router.delete(
    "/output-rules/{rule_id}",
    response_model=UserConfigResponse,
    summary="Delete Output Filter Rule",
)
async def delete_output_rule(rule_id: str) -> UserConfigResponse:
    user_id = get_effective_user_id()
    svc = get_user_config_service()
    config = svc.get_config(user_id)
    if not any(r.id == rule_id for r in config.output_filter_rules):
        raise HTTPException(status_code=404, detail=f"Output rule '{rule_id}' not found.")
    config = svc.remove_output_rule(user_id, rule_id)
    return UserConfigResponse(**config.model_dump())
