"""Pydantic models for per-user configuration."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class FilterRule(BaseModel):
    """A single input filter rule that the filter sub-agent evaluates."""

    id: str = Field(..., description="Unique rule identifier")
    name: str = Field(..., description="Human-readable rule name")
    description: str = Field(..., description="What this rule checks for")
    action: Literal["reject", "rewrite", "flag"] = Field(default="reject", description="Action on match: reject, rewrite, flag")
    priority: int = Field(default=0, description="Higher priority rules are evaluated first")
    enabled: bool = Field(default=True)


class OutputRule(BaseModel):
    """A single output filter rule applied before delivering results to the user."""

    id: str = Field(..., description="Unique rule identifier")
    name: str = Field(..., description="Human-readable rule name")
    description: str = Field(..., description="What this rule enforces on output")
    action: Literal["rewrite", "redact", "flag", "block"] = Field(default="rewrite", description="Action: rewrite, redact, flag, block")
    priority: int = Field(default=0)
    enabled: bool = Field(default=True)


class UserPreferences(BaseModel):
    """User-level preferences that affect pipeline behavior."""

    language: str = Field(default="auto", description="Preferred output language")
    verbosity: Literal["concise", "normal", "detailed"] = Field(default="normal", description="Output verbosity: concise, normal, detailed")
    dag_auto_approve: bool = Field(default=False, description="Auto-approve DAG plans without review")
    graphrag_enabled: bool = Field(default=True, description="Whether to update GraphRAG on input")
    max_concurrent_tasks: int = Field(default=3, ge=1, le=10, description="Max parallel tasks in DAG execution")


class UserPipelineConfig(BaseModel):
    """Complete per-user pipeline configuration."""

    input_filter_rules: list[FilterRule] = Field(default_factory=list)
    output_filter_rules: list[OutputRule] = Field(default_factory=list)
    preferences: UserPreferences = Field(default_factory=UserPreferences)
