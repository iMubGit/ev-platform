from app.domain.exceptions.base import (
    BusinessRuleViolationError,
    EntityNotFoundError,
)


class TelemetryChargerNotFoundError(EntityNotFoundError):
    """Raised when telemetry is submitted for a non-existent charger."""
    pass


class InvalidTelemetryError(BusinessRuleViolationError):
    """Raised when a telemetry reading is not finite or is outside allowed limits."""
    pass
