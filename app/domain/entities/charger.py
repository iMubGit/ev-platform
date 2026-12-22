import math
from dataclasses import dataclass
from enum import Enum
from uuid import UUID, uuid4

from app.domain.exceptions import (
    ChargerNotAvailableError,
    ChargerNotChargingError,
    InvalidChargerRatingError,
    InvalidTelemetryError,
)

# No charger is rated above these, so larger values are treated as mistakes.
MAX_RATED_VOLTAGE_V = 1500.0
MAX_RATED_CURRENT_A = 3000.0

# A reading may go this far above the charger's rating before it is rejected.
# Real equipment measures slightly high, so a small excess is normal.
READING_TOLERANCE = 1.2


class ChargerStatus(str, Enum):
    AVAILABLE = "available"
    CHARGING = "charging"
    OFFLINE = "offline"
    FAULTED = "faulted"


@dataclass
class Charger:
    id: UUID
    serial_number: str
    location: str
    max_voltage_v: float
    max_current_a: float
    status: ChargerStatus = ChargerStatus.AVAILABLE

    @staticmethod
    def create(
        serial_number: str,
        location: str,
        max_voltage_v: float,
        max_current_a: float,
    ) -> "Charger":
        for name, value, ceiling in (
            ("max_voltage_v", max_voltage_v, MAX_RATED_VOLTAGE_V),
            ("max_current_a", max_current_a, MAX_RATED_CURRENT_A),
        ):
            if not math.isfinite(value) or not 0 < value <= ceiling:
                raise InvalidChargerRatingError(
                    f"{name} must be a number above 0 and at most {ceiling}"
                )
        return Charger(
            id=uuid4(),
            serial_number=serial_number,
            location=location,
            max_voltage_v=max_voltage_v,
            max_current_a=max_current_a,
        )

    def ensure_reading_within_rating(self, voltage: float, current: float) -> None:
        if (
            voltage > self.max_voltage_v * READING_TOLERANCE
            or current > self.max_current_a * READING_TOLERANCE
        ):
            raise InvalidTelemetryError(
                "Reading is above this charger's rated voltage or current"
            )

    def start_charging(self):
        if self.status != ChargerStatus.AVAILABLE:
            raise ChargerNotAvailableError(
                f"Charger {self.id} is not available. Current status: {self.status}"
            )
        self.status = ChargerStatus.CHARGING

    def stop_charging(self):
        if self.status != ChargerStatus.CHARGING:
            raise ChargerNotChargingError(
                f"Charger {self.id} is not charging. Current status: {self.status}"
            )
        self.status = ChargerStatus.AVAILABLE

    def mark_offline(self):
        self.status = ChargerStatus.OFFLINE

    def mark_faulted(self):
        self.status = ChargerStatus.FAULTED