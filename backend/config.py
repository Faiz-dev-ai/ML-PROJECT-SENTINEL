import json
import os
from urllib.parse import urlsplit
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    machine_count: int = Field(default=2, ge=1, le=20, strict=True)
    sample_interval: float = Field(default=1.0, gt=0, allow_inf_nan=False)
    max_step_seconds: float = Field(default=60.0, gt=0, le=400, allow_inf_nan=False)
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)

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
            machine_count=int(os.getenv("SENTINEL_MACHINE_COUNT", "2")),
            sample_interval=float(os.getenv("SENTINEL_SAMPLE_INTERVAL", "1")),
            max_step_seconds=float(os.getenv("SENTINEL_MAX_STEP_SECONDS", "60")),
            cors_origins=json.loads(os.getenv("SENTINEL_CORS_ORIGINS", '["http://localhost:5173"]')),
        )
