import math
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from app.domain.exceptions import InvalidTelemetryError

# Allowed reading limits (inclusive). These are prototype assumptions chosen to
# reject clearly impossible values; adjust them to the real charger hardware.
MIN_VOLTAGE_V = 0.0
MAX_VOLTAGE_V = 1000.0
MIN_CURRENT_A = 0.0
MAX_CURRENT_A = 500.0
MIN_TEMPERATURE_C = -40.0
MAX_TEMPERATURE_C = 150.0


def _check(name: str, value: float, low: float, high: float) -> None:
    if not math.isfinite(value) or not low <= value <= high:
        raise InvalidTelemetryError(
            f"{name} must be a finite number between {low} and {high}"
        )


@dataclass
class TelemetryEvent:
    charger_id: UUID
    timestamp: datetime
    voltage: float
    current: float
    temperature: float
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        _check("voltage", self.voltage, MIN_VOLTAGE_V, MAX_VOLTAGE_V)
        _check("current", self.current, MIN_CURRENT_A, MAX_CURRENT_A)
        _check("temperature", self.temperature, MIN_TEMPERATURE_C, MAX_TEMPERATURE_C)

    @property
    def power_kw(self) -> float:
        return (self.voltage * self.current) / 1000