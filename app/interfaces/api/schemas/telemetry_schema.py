from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.telemetry import (
    MAX_CURRENT_A,
    MAX_TEMPERATURE_C,
    MAX_VOLTAGE_V,
    MIN_CURRENT_A,
    MIN_TEMPERATURE_C,
    MIN_VOLTAGE_V,
)


class TelemetryIngestRequest(BaseModel):
    charger_id: UUID
    voltage: float = Field(allow_inf_nan=False, ge=MIN_VOLTAGE_V, le=MAX_VOLTAGE_V)
    current: float = Field(allow_inf_nan=False, ge=MIN_CURRENT_A, le=MAX_CURRENT_A)
    temperature: float = Field(
        allow_inf_nan=False, ge=MIN_TEMPERATURE_C, le=MAX_TEMPERATURE_C
    )


class TelemetryIngestResponse(BaseModel):
    event_id: UUID
    charger_id: UUID
    power_kw: float