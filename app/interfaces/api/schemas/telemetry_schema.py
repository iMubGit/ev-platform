from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.telemetry import MAX_TEMPERATURE_C, MIN_TEMPERATURE_C


class TelemetryIngestRequest(BaseModel):
    charger_id: UUID
    voltage: float = Field(allow_inf_nan=False, ge=0)
    current: float = Field(allow_inf_nan=False, ge=0)
    temperature: float = Field(
        allow_inf_nan=False, ge=MIN_TEMPERATURE_C, le=MAX_TEMPERATURE_C
    )


class TelemetryIngestResponse(BaseModel):
    event_id: UUID
    charger_id: UUID
    power_kw: float