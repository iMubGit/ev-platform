import math
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from app.domain.exceptions import InvalidTelemetryError

# A reading must be a real number that is not negative. Voltage and current are
# also checked against the specific charger's rating (see Charger). Temperature
# limits are fixed because they describe what electronics can survive.
MIN_TEMPERATURE_C = -40.0
MAX_TEMPERATURE_C = 150.0


def _check(name: str, value: float, low: float, high: float = math.inf) -> None:
    if not math.isfinite(value) or not low <= value <= high:
        raise InvalidTelemetryError(f"{name} is not a possible reading")


@dataclass
class TelemetryEvent:
    charger_id: UUID
    timestamp: datetime
    voltage: float
    current: float
    temperature: float
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        _check("voltage", self.voltage, 0.0)
        _check("current", self.current, 0.0)
        _check("temperature", self.temperature, MIN_TEMPERATURE_C, MAX_TEMPERATURE_C)

    @property
    def power_kw(self) -> float:
        return (self.voltage * self.current) / 1000