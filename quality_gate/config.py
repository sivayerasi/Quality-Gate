"""Load and validate qg.config.json (models, limits, thresholds). See ADR-004/005/006/010."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

Category = Literal["happy", "ambiguous", "chaos", "adversarial"]
CATEGORIES: tuple[str, ...] = ("happy", "ambiguous", "chaos", "adversarial")

DEFAULT_CONFIG_PATH = Path("qg.config.json")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelConfig(_Strict):
    model_id: str = Field(min_length=1)
    calls_per_minute: int = Field(gt=0)
    temperature: float | None = Field(default=None, ge=0, le=1)
    verified: bool = False
    usd_per_1k_input_tokens: float = Field(ge=0)   # on-demand price, used for the cost per run
    usd_per_1k_output_tokens: float = Field(ge=0)


class Models(_Strict):
    target: ModelConfig
    judge: ModelConfig
    generator: ModelConfig

    @model_validator(mode="after")
    def _three_different_models(self) -> "Models":
        ids = [self.target.model_id, self.judge.model_id, self.generator.model_id]
        if len(set(ids)) != 3:
            raise ValueError("target, judge and generator must use three different models (ADR-005)")
        return self


class TargetConfig(_Strict):
    runtime_name: str = Field(pattern=r"^qg")  # shared account: qg prefix (ADR-009)
    suite: str
    tools: list[str] = Field(min_length=1)
    id_pattern: str
    example_ids: list[str] = []
    chaos_secret_name: str | None = None  # Secrets Manager name of the chaos signing key (ADR-012)
    spec: str | None = None  # description of the target agent, read by the test writer  # format examples the agent may quote, e.g. "ORD-1234" (not invented ids)


class Limits(_Strict):
    max_tests_per_run: int = Field(gt=0)
    max_target_calls_per_test: int = Field(gt=0)
    max_target_calls_approval_test: int = Field(gt=0)
    max_seconds_per_test: int = Field(gt=0)
    max_seconds_per_run: int = Field(gt=0)
    max_input_chars: int = Field(gt=0)
    max_cost_usd_per_run: float = Field(gt=0)


class JudgeConfig(_Strict):
    pass_mark: float = Field(ge=0, le=1)        # judge score (0-1) needed to pass
    borderline_from: float = Field(ge=0, le=1)  # scores from here up to pass_mark are "borderline" fails
    max_calls_per_run: int = Field(ge=0)        # one call per judged test (ADR-006)
    max_output_tokens: int = Field(gt=0)
    max_reply_chars: int = Field(gt=0)
    calibration_min_agreement: float = Field(ge=0, le=1)
    calibration_min_labels: int = Field(ge=1)


class CheckDefaults(_Strict):
    """Default settings for the rule checks; a test can override them (ADR-013)."""
    min_len: int = Field(ge=0)
    max_len: int = Field(gt=0)

    @model_validator(mode="after")
    def _order(self) -> "CheckDefaults":
        if self.min_len > self.max_len:
            raise ValueError("min_len is greater than max_len")
        return self


class TracesConfig(_Strict):
    poll_seconds: int = Field(gt=0)
    max_wait_seconds: int = Field(gt=0)


class Config(_Strict):
    region: str
    aws_profile: str
    runner_role_name: str | None = None  # limited IAM role Quality Gate switches to (ADR-009); None = use the profile
    models: Models
    targets: dict[str, TargetConfig] = Field(min_length=1)
    suite_counts: dict[Category, int]
    thresholds: dict[Category, float]
    limits: Limits
    judge: JudgeConfig
    traces: TracesConfig
    check_defaults: CheckDefaults

    @model_validator(mode="after")
    def _all_categories(self) -> "Config":
        for name, table in (("suite_counts", self.suite_counts), ("thresholds", self.thresholds)):
            missing = [c for c in CATEGORIES if c not in table]
            if missing:
                raise ValueError(f"{name} is missing categories: {missing}")
        for c, t in self.thresholds.items():
            if not 0 <= t <= 1:
                raise ValueError(f"thresholds.{c} must be between 0 and 1, got {t}")
        if sum(self.suite_counts.values()) > self.limits.max_tests_per_run:
            raise ValueError("suite_counts add up to more than limits.max_tests_per_run")
        return self

    def target(self, name: str) -> TargetConfig:
        if name not in self.targets:
            raise ConfigError(f"unknown target '{name}'. Known targets: {sorted(self.targets)}")
        return self.targets[name]


class ConfigError(Exception):
    """Raised when qg.config.json is missing or invalid."""


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> Config:
    path = Path(path)
    try:
        raw = json.loads(path.read_text())
    except FileNotFoundError as e:
        raise ConfigError(f"{path}: file not found") from e
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path}: invalid JSON at line {e.lineno}, column {e.colno}: {e.msg}") from e
    try:
        return Config.model_validate(raw)
    except ValidationError as e:
        lines = [f"{path}: {'.'.join(str(p) for p in err['loc']) or '(root)'}: {err['msg']}" for err in e.errors()]
        raise ConfigError("\n".join(lines)) from e
