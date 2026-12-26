from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, call, patch

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

from custom_components.metragen.const import DOMAIN
from custom_components.metragen.models import (
    MetragenMeter,
    MetragenMeterKind,
    MetragenMeterReading,
    MetragenReadings,
)

if TYPE_CHECKING:
    from collections.abc import Generator


@pytest.fixture(autouse=True)
def fail_on_deprecated_usage(caplog) -> Generator:
    yield
    assert not [
        record.getMessage()
        for phase in ("setup", "call")
        for record in caplog.get_records(phase)
        if record.name == "homeassistant.helpers.frame"
    ]


@pytest.fixture(autouse=True)
def mock_recorder_before_hass(async_test_recorder) -> None:
    """Resolve o banco do recorder antes de a fixture hass iniciar."""


CREDENTIALS = {"username": "user", "password": "pass"}
UNIQUE_ID = "user"


def make_reading(
    year: int,
    month: int,
    current: float,
    consumption: float | None,
    cost: float | None = 0.0,
) -> MetragenMeterReading:
    return MetragenMeterReading(
        year=year,
        month=month,
        previous_reading=round(current - (consumption or 0), 3),
        current_reading=current,
        consumption=consumption,
        cost=cost,
    )


def make_meter(
    kind: MetragenMeterKind, code: str, readings: tuple[MetragenMeterReading, ...]
) -> MetragenMeter:
    return MetragenMeter(
        kind=kind, code=code, slug=code.lower(), readings=tuple(readings)
    )


COLD_WATER_METER = make_meter(
    kind=MetragenMeterKind.WATER,
    code="AF1234",
    readings=(
        make_reading(2026, 6, 80.25, 7.5, 120.456),
        make_reading(2026, 7, 86.35, 6.1, 96.432),
    ),
)
HOT_WATER_METER = make_meter(
    kind=MetragenMeterKind.WATER,
    code="AQ1234",
    readings=(
        make_reading(2026, 6, 33.65, 5.2),
        make_reading(2026, 7, 39.15, 5.5),
    ),
)
GAS_METER = make_meter(
    kind=MetragenMeterKind.GAS,
    code="AQ1234",
    readings=(
        make_reading(2026, 4, 24.15, 3.05, 25.41237),
        make_reading(2026, 5, 28.45, 4.3, 140.98765),
    ),
)


@pytest.fixture
def sample_readings() -> MetragenReadings:
    return MetragenReadings(
        water=(COLD_WATER_METER, HOT_WATER_METER),
        gas=(GAS_METER,),
    )


@pytest.fixture
def sample_payload(sample_readings: MetragenReadings) -> dict[str, MetragenMeter]:
    return {
        meter.key: meter for meter in (*sample_readings.water, *sample_readings.gas)
    }


@pytest.fixture
def mock_api_client(sample_readings: MetragenReadings) -> Generator:
    no_readings = MetragenReadings(water=(), gas=())
    with patch("custom_components.metragen.MetragenApiClient") as mock_class:
        instance = mock_class.return_value
        instance.async_login = AsyncMock(return_value=None)
        instance.async_get_readings = AsyncMock(
            side_effect=lambda year: (
                sample_readings if year == dt_util.now().year else no_readings
            )
        )
        yield instance


def setups_since_the_last_reset(client: AsyncMock) -> int:
    """Conta as consultas ao ano corrente: cada setup faz uma."""
    return client.async_get_readings.await_args_list.count(call(dt_util.now().year))


@pytest.fixture
def config_entry(hass) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=CREDENTIALS["username"],
        data=CREDENTIALS,
        unique_id=UNIQUE_ID,
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def setup_integration(
    recorder_mock, hass, config_entry, mock_api_client
) -> MockConfigEntry:
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
