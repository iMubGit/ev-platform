from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.entities import ChargerStatus
from app.domain.entities.charger import MAX_RATED_CURRENT_A, MAX_RATED_VOLTAGE_V


class ChargerCreateRequest(BaseModel):
    serial_number: str
    location: str
    max_voltage_v: float = Field(allow_inf_nan=False, gt=0, le=MAX_RATED_VOLTAGE_V)
    max_current_a: float = Field(allow_inf_nan=False, gt=0, le=MAX_RATED_CURRENT_A)

    @field_validator("serial_number", "location")
    @classmethod
    def reject_blank_values(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty or contain only whitespace")
        return value


class ChargerResponse(BaseModel):
    id: UUID
    serial_number: str
    location: str
    max_voltage_v: float
    max_current_a: float
    status: ChargerStatus

    model_config = ConfigDict(from_attributes=True)
