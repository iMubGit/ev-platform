from datetime import datetime, timezone
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.application.use_cases import IngestTelemetryInput, IngestTelemetryUseCase
from app.core.config import settings
from app.core.security import create_access_token
from app.domain.entities import Charger, TelemetryEvent
from app.domain.exceptions import InvalidChargerRatingError, InvalidTelemetryError
from app.infrastructure.database.repositories import (
    InMemoryChargerRepository,
    InMemoryTelemetryRepository,
)
from app.main import app


@pytest.fixture
def charger_repo():
    return InMemoryChargerRepository()


@pytest.fixture
def telemetry_use_case(charger_repo):
    return IngestTelemetryUseCase(
        charger_repo=charger_repo,
        telemetry_repo=InMemoryTelemetryRepository(),
    )


def make_event(voltage=400.0, current=32.0, temperature=45.0):
    return TelemetryEvent(
        charger_id=uuid4(),
        timestamp=datetime.now(timezone.utc),
        voltage=voltage,
        current=current,
        temperature=temperature,
    )


# --- the reading itself: must be a real, physically possible number ---


@pytest.mark.parametrize(
    "voltage, current, temperature",
    [
        (0.0, 0.0, -40.0),  # idle charger, coldest allowed
        (400.0, 32.0, 45.0),  # typical reading
        (920.0, 350.0, 150.0),  # fast charger, hottest allowed
    ],
)
def test_reading_accepts_possible_values(voltage, current, temperature):
    assert make_event(voltage, current, temperature).voltage == voltage


@pytest.mark.parametrize(
    "voltage, current, temperature",
    [
        (float("nan"), 32.0, 45.0),
        (400.0, float("nan"), 45.0),
        (400.0, 32.0, float("nan")),
        (float("inf"), 32.0, 45.0),
        (400.0, float("-inf"), 45.0),
        (-0.1, 32.0, 45.0),  # negative voltage
        (400.0, -0.1, 45.0),  # negative current
        (400.0, 32.0, -40.1),  # too cold
        (400.0, 32.0, 150.1),  # too hot
    ],
)
def test_reading_rejects_impossible_values(voltage, current, temperature):
    with pytest.raises(InvalidTelemetryError):
        make_event(voltage, current, temperature)


# --- a charger's own ratings ---


def test_charger_requires_possible_ratings():
    with pytest.raises(InvalidChargerRatingError):
        Charger.create("SN-1", "Osogbo", 0.0, 32.0)
    with pytest.raises(InvalidChargerRatingError):
        Charger.create("SN-1", "Osogbo", 400.0, -5.0)
    with pytest.raises(InvalidChargerRatingError):
        Charger.create("SN-1", "Osogbo", float("nan"), 32.0)
    with pytest.raises(InvalidChargerRatingError):
        Charger.create("SN-1", "Osogbo", 1_000_000.0, 32.0)  # far above any charger
    with pytest.raises(InvalidChargerRatingError):
        Charger.create("SN-1", "Osogbo", 400.0, 1_000_000.0)


def test_charger_accepts_a_reading_up_to_20_percent_over_its_rating():
    charger = Charger.create("SN-1", "Osogbo", 400.0, 32.0)

    charger.ensure_reading_within_rating(voltage=480.0, current=38.4)  # exactly +20%
    charger.ensure_reading_within_rating(voltage=0.0, current=0.0)


def test_charger_rejects_a_reading_more_than_20_percent_over_its_rating():
    charger = Charger.create("SN-1", "Osogbo", 400.0, 32.0)

    with pytest.raises(InvalidTelemetryError):
        charger.ensure_reading_within_rating(voltage=480.1, current=10.0)
    with pytest.raises(InvalidTelemetryError):
        charger.ensure_reading_within_rating(voltage=400.0, current=38.5)


@pytest.mark.asyncio
async def test_use_case_rejects_reading_above_the_chargers_rating(
    telemetry_use_case, charger_repo
):
    charger = Charger.create("SN-9", "Osogbo", 400.0, 32.0)
    await charger_repo.save(charger)

    with pytest.raises(InvalidTelemetryError):
        await telemetry_use_case.execute(
            IngestTelemetryInput(
                charger_id=charger.id,
                voltage=400.0,
                current=200.0,  # a 32 A charger cannot be drawing 200 A
                temperature=45.0,
            )
        )


# --- through the API ---


async def _register_charger(client, headers, max_voltage_v=400.0, max_current_a=32.0):
    response = await client.post(
        "/chargers/",
        json={
            "serial_number": f"TEL-{uuid4()}",
            "location": "Osogbo",
            "max_voltage_v": max_voltage_v,
            "max_current_a": max_current_a,
        },
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


@pytest.mark.asyncio
async def test_registration_requires_ratings():
    token = create_access_token(subject=str(settings.admin_user_id))
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        missing = await client.post(
            "/chargers/",
            json={"serial_number": f"NR-{uuid4()}", "location": "Osogbo"},
            headers=headers,
        )
        impossible = await client.post(
            "/chargers/",
            json={
                "serial_number": f"NR-{uuid4()}",
                "location": "Osogbo",
                "max_voltage_v": -1,
                "max_current_a": 32,
            },
            headers=headers,
        )

    assert missing.status_code == 422
    assert impossible.status_code == 422


@pytest.mark.asyncio
async def test_api_checks_readings_against_the_chargers_own_ratings():
    token = create_access_token(subject=str(settings.admin_user_id))
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        home = await _register_charger(client, headers, 400.0, 32.0)
        fast = await _register_charger(client, headers, 920.0, 350.0)

        def reading(charger_id, voltage, current):
            return client.post(
                "/telemetry/",
                json={
                    "charger_id": charger_id,
                    "voltage": voltage,
                    "current": current,
                    "temperature": 45.0,
                },
                headers=headers,
            )

        home_normal = await reading(home, 400.0, 32.0)
        fast_normal = await reading(fast, 800.0, 300.0)  # fine for a fast charger
        home_too_much = await reading(home, 400.0, 300.0)  # same reading, wrong charger

    assert home_normal.status_code == 201
    assert fast_normal.status_code == 201
    assert home_too_much.status_code == 422


@pytest.mark.asyncio
async def test_api_rejects_bad_numbers_with_422_not_500():
    token = create_access_token(subject=str(settings.admin_user_id))
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        charger_id = await _register_charger(client, headers)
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

    assert statuses == [422] * len(bad_bodies)


@pytest.mark.asyncio
async def test_charger_ratings_are_returned_when_reading_a_charger():
    token = create_access_token(subject=str(settings.admin_user_id))
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        charger_id = await _register_charger(client, headers, 920.0, 350.0)
        one = await client.get(f"/chargers/{charger_id}", headers=headers)
        listing = await client.get("/chargers/", headers=headers)

    assert one.status_code == 200
    assert one.json()["max_voltage_v"] == 920.0
    assert one.json()["max_current_a"] == 350.0
    assert listing.status_code == 200
    assert any(c["id"] == charger_id and c["max_current_a"] == 350.0 for c in listing.json())
