from datetime import datetime, timezone
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.security import create_access_token
from app.domain.entities import TelemetryEvent
from app.domain.exceptions import InvalidTelemetryError
from app.main import app


def make_event(voltage=400.0, current=32.0, temperature=45.0):
    return TelemetryEvent(
        charger_id=uuid4(),
        timestamp=datetime.now(timezone.utc),
        voltage=voltage,
        current=current,
        temperature=temperature,
    )


@pytest.mark.parametrize(
    "voltage, current, temperature",
    [
        (0.0, 0.0, -40.0),  # lowest allowed values
        (1000.0, 500.0, 150.0),  # highest allowed values
        (400.0, 32.0, 45.0),  # typical reading
    ],
)
def test_entity_accepts_values_inside_limits(voltage, current, temperature):
    event = make_event(voltage, current, temperature)

    assert event.voltage == voltage


@pytest.mark.parametrize(
    "voltage, current, temperature",
    [
        (float("nan"), 32.0, 45.0),
        (400.0, float("nan"), 45.0),
        (400.0, 32.0, float("nan")),
        (float("inf"), 32.0, 45.0),
        (400.0, float("-inf"), 45.0),
        (-0.1, 32.0, 45.0),  # negative voltage
        (1000.1, 32.0, 45.0),  # voltage too high
        (400.0, -0.1, 45.0),  # negative current
        (400.0, 500.1, 45.0),  # current too high
        (400.0, 32.0, -40.1),  # temperature too low
        (400.0, 32.0, 150.1),  # temperature too high
    ],
)
def test_entity_rejects_values_outside_limits(voltage, current, temperature):
    with pytest.raises(InvalidTelemetryError):
        make_event(voltage, current, temperature)


async def _register_charger(client, admin_headers):
    response = await client.post(
        "/chargers/",
        json={"serial_number": f"TEL-{uuid4()}", "location": "Osogbo"},
        headers=admin_headers,
    )
    return response.json()["id"]


@pytest.mark.asyncio
async def test_api_accepts_valid_telemetry_and_rejects_bad_values_with_422():
    token = create_access_token(subject=str(settings.admin_user_id))
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        charger_id = await _register_charger(client, headers)

        ok = await client.post(
            "/telemetry/",
            json={
                "charger_id": charger_id,
                "voltage": 400.0,
                "current": 32.0,
                "temperature": 45.0,
            },
            headers=headers,
        )

        bad_bodies = [
            '{"charger_id": "%s", "voltage": -9999, "current": 32, "temperature": 45}',
            '{"charger_id": "%s", "voltage": 400, "current": 32, "temperature": 1e9}',
            '{"charger_id": "%s", "voltage": NaN, "current": 32, "temperature": 45}',
            '{"charger_id": "%s", "voltage": Infinity, "current": 32, "temperature": 45}',
            '{"charger_id": "%s", "voltage": 1e999, "current": 32, "temperature": 45}',
        ]
        statuses = []
        for body in bad_bodies:
            response = await client.post(
                "/telemetry/",
                content=body % charger_id,
                headers={**headers, "Content-Type": "application/json"},
            )
            statuses.append(response.status_code)

    assert ok.status_code == 201
    assert statuses == [422] * len(bad_bodies)
