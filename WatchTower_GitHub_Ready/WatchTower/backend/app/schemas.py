from datetime import datetime, timezone
import json
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class EventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    timestamp: datetime | None = None
    service: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_.-]+$")
    environment: str = Field(default="production", max_length=40)
    level: Literal["debug", "info", "warning", "error", "critical"] = "info"
    message: str = Field(min_length=1, max_length=4000)
    trace_id: str | None = Field(default=None, max_length=128)
    duration_ms: float | None = Field(default=None, ge=0, le=600000)
    status_code: int | None = Field(default=None, ge=100, le=599)
    method: str | None = Field(default=None, max_length=12)
    path: str | None = Field(default=None, max_length=512)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("metadata")
    @classmethod
    def bound_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        encoded = json.dumps(value, default=str, separators=(",", ":")).encode("utf-8")
        if len(encoded) > 16_384:
            raise ValueError("metadata must be 16 KB or smaller")
        return value

    @field_validator("timestamp")
    @classmethod
    def make_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class AlertIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    metric: Literal["error_rate", "latency_p95", "error_count"]
    threshold: float = Field(gt=0, le=10000000)
    window_minutes: int = Field(default=5, ge=1, le=1440)
    severity: Literal["info", "warning", "critical"] = "warning"
    enabled: bool = True


class AlertPatch(BaseModel):
    enabled: bool | None = None
    name: str | None = Field(default=None, min_length=2, max_length=100)
    threshold: float | None = Field(default=None, gt=0, le=10000000)
    window_minutes: int | None = Field(default=None, ge=1, le=1440)
    severity: Literal["info", "warning", "critical"] | None = None
