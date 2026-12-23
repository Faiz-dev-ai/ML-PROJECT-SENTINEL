import json
import os
import re
from urllib.parse import urlsplit
from pydantic import BaseModel, ConfigDict, Field, field_validator


class IntelligenceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    base_url: str | None = None
    endpoint: str = "/predict"
    timeout: float = Field(default=2.0, gt=0, le=30)
    max_response_age: float = Field(default=5.0, gt=0, le=60)
    allow_autonomous: bool = False
    min_load: float = Field(default=.1, gt=0, le=1)
    min_rpm: float = Field(default=1200, gt=0)
    max_rpm: float = Field(default=1800, gt=0, allow_inf_nan=False)
    history_limit: int = Field(default=100, ge=1, le=10000)
    command_limit: int = Field(default=1000, ge=1, le=100000)

    @field_validator("base_url")
    @classmethod
    def service_url(cls, value):
        if value is not None:
            parsed = urlsplit(value)
            if (parsed.scheme not in ("http", "https") or not parsed.hostname
                or parsed.username is not None or parsed.port == 0 or parsed.netloc.endswith(":")
                or parsed.path not in ("", "/") or any(c in value for c in "?#\\")
                or any(c.isspace() for c in value)):
                raise ValueError("Set an explicit HTTP(S) service origin")
        return value

    @field_validator("endpoint")
    @classmethod
    def service_endpoint(cls, value):
        if not re.fullmatch(r"/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", value):
            raise ValueError("Set an absolute path on the configured service origin")
        return value

    @field_validator("max_rpm")
    @classmethod
    def speed_envelope(cls, value, info):
        if value < info.data.get("min_rpm", 0):
            raise ValueError("max_rpm must be at least min_rpm")
        return value


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    allow_legacy_unguarded_commands: bool = Field(default=False, strict=True)
    machine_count: int = Field(default=2, ge=1, le=20, strict=True)
    sample_interval: float = Field(default=1.0, gt=0, allow_inf_nan=False)
    max_step_seconds: float = Field(default=60.0, gt=0, le=400, allow_inf_nan=False)
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    intelligence: IntelligenceSettings = Field(default_factory=IntelligenceSettings)
    experiment_database: str = Field(default=":memory:", min_length=1)
    experiment_source_revision: str | None = Field(default=None, pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
    history_database: str = Field(default=":memory:", min_length=1)
    playback_step: float = Field(default=1.0, ge=.01, le=400)
    scheduled_inference: bool = False
    inference_interval: float = Field(default=1.0, ge=.01, le=3600)
    inference_window: float = Field(default=.75, gt=0, le=10)

    @field_validator("cors_origins")
    @classmethod
    def origins(cls, values):
        for value in values:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username is not None
                or parsed.port == 0
                or parsed.netloc.endswith(":")
                or any(char in value for char in "*?#")
                or parsed.path
                or any(char.isspace() for char in value)
            ):
                raise ValueError("CORS requires explicit HTTP origins")
        return values

    @classmethod
    def from_env(cls):
        return cls(
            allow_legacy_unguarded_commands=json.loads(os.getenv("SENTINEL_ALLOW_LEGACY_UNGUARDED_COMMANDS", "false")),
            machine_count=int(os.getenv("SENTINEL_MACHINE_COUNT", "2")),
            sample_interval=float(os.getenv("SENTINEL_SAMPLE_INTERVAL", "1")),
            max_step_seconds=float(os.getenv("SENTINEL_MAX_STEP_SECONDS", "60")),
            cors_origins=json.loads(os.getenv("SENTINEL_CORS_ORIGINS", '["http://localhost:5173"]')),
            intelligence=IntelligenceSettings.model_validate_json(os.getenv("SENTINEL_INTELLIGENCE", "{}")),
            experiment_database=os.getenv("SENTINEL_EXPERIMENT_DATABASE", ".sentinel/experiments.sqlite3"),
            experiment_source_revision=os.getenv("SENTINEL_EXPERIMENT_SOURCE_REVISION"),
            history_database=os.getenv("SENTINEL_HISTORY_DATABASE", ".sentinel/history.sqlite3"),
            playback_step=float(os.getenv("SENTINEL_PLAYBACK_STEP", "1")),
            scheduled_inference=json.loads(os.getenv("SENTINEL_SCHEDULED_INFERENCE", "false")),
            inference_interval=float(os.getenv("SENTINEL_INFERENCE_INTERVAL", "1")),
            inference_window=float(os.getenv("SENTINEL_INFERENCE_WINDOW", ".75")),
        )
