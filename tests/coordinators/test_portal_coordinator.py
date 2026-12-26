import logging
from copy import deepcopy
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

from custom_components.metragen.api import (
    MetragenApiClientAuthenticationError,
    MetragenApiClientError,
    MetragenApiClientSessionExpiredError,
)
from custom_components.metragen.const import DOMAIN, FAILURE_GRACE_PERIOD
from custom_components.metragen.coordinators import MetragenPortalCoordinator
from custom_components.metragen.models import MetragenReadings

from ..conftest import COLD_WATER_METER

EMPTY_READINGS = MetragenReadings(water=(), gas=())


@pytest.fixture(autouse=True)
def importer():
    with patch(
        "custom_components.metragen.coordinators.portal_coordinator.MetragenStatisticsImporter"
    ) as importer_class:
        importer_class.return_value.async_import = AsyncMock()
        yield importer_class


def _make_coordinator(hass, readings=None, scan_interval=timedelta(minutes=5)):
    client = AsyncMock()
    client.async_get_readings = AsyncMock(return_value=readings or EMPTY_READINGS)
    coord = MetragenPortalCoordinator(
        hass=hass,
        config_entry=MockConfigEntry(domain=DOMAIN),
        client=client,
        scan_interval=scan_interval,
    )
    return coord, client


def test_init_sets_domain_name(hass):
    coord, _ = _make_coordinator(hass)
    assert coord.name == DOMAIN


def test_init_sets_update_interval(hass):
    coord, _ = _make_coordinator(hass, scan_interval=timedelta(seconds=42))
    assert coord.update_interval == timedelta(seconds=42)


async def test_update_data_keys_meters_by_their_key(hass, sample_readings):
    coord, _ = _make_coordinator(hass, readings=sample_readings)
    result = await coord._async_update_data()
    assert set(result) == {"water_af1234", "water_aq1234", "gas_aq1234"}
    assert result["water_af1234"] is COLD_WATER_METER


async def test_an_account_without_meters_yet_is_accepted(hass):
    coord, _ = _make_coordinator(hass)
    assert await coord._async_update_data() == {}


async def test_an_empty_answer_is_an_outage_for_who_had_meters(hass, sample_payload):
    coord, _ = _make_coordinator(hass)
    coord.data = sample_payload
    assert await coord._async_update_data() is sample_payload
    coord._first_failure_at = dt_util.utcnow() - FAILURE_GRACE_PERIOD
    with pytest.raises(UpdateFailed) as error:
        await coord._async_update_data()
    assert "no rows" in error.value.translation_placeholders["error"]


async def test_the_year_is_the_local_one(hass, sample_readings, freezer):
    freezer.move_to("2027-01-01 01:00:00+00:00")
    await hass.config.async_set_time_zone("America/Sao_Paulo")
    coord, client = _make_coordinator(hass, readings=sample_readings)
    await coord._async_update_data()
    assert client.async_get_readings.await_args_list == [call(2026), call(2025)]


async def test_update_data_imports_the_history_of_every_meter(
    hass, sample_readings, importer
):
    coord, _ = _make_coordinator(hass, readings=sample_readings)
    payload = await coord._async_update_data()
    [meters, year] = importer.return_value.async_import.await_args.args
    assert list(meters) == list(payload.values())
    assert year == dt_util.now().year


async def test_a_login_without_access_is_explained(hass):
    coord, client = _make_coordinator(hass)
    client.async_get_readings.side_effect = MetragenApiClientSessionExpiredError("no")
    with pytest.raises(UpdateFailed) as error:
        await coord._async_update_data()
    assert error.value.translation_key == "no_access_after_login"


async def test_entities_are_only_written_when_a_value_changes(
    hass, setup_integration, mock_api_client, sample_readings
):
    coord = setup_integration.runtime_data.coordinator
    mock_api_client.async_get_readings.side_effect = lambda _year: deepcopy(
        sample_readings
    )
    listener = MagicMock()
    coord.async_add_listener(listener)
    await coord.async_refresh()
    listener.assert_not_called()


async def test_update_data_skips_the_history_import_on_failure(
    hass, sample_payload, importer
):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_readings.side_effect = MetragenApiClientError("blip")
    await coord._async_update_data()
    importer.return_value.async_import.assert_not_called()


async def test_update_data_raises_update_failed_on_api_error(hass):
    coord, client = _make_coordinator(hass)
    client.async_get_readings.side_effect = MetragenApiClientError("down")
    with pytest.raises(UpdateFailed) as error:
        await coord._async_update_data()
    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "update_failed"
    assert error.value.translation_placeholders == {"error": "down"}


async def test_update_data_raises_auth_failed_on_auth_error(hass):
    coord, client = _make_coordinator(hass)
    client.async_get_readings.side_effect = MetragenApiClientAuthenticationError("no")
    with pytest.raises(ConfigEntryAuthFailed) as error:
        await coord._async_update_data()
    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "invalid_auth"


def test_an_outage_shorter_than_a_day_is_absorbed():
    assert timedelta(days=1) == FAILURE_GRACE_PERIOD


def test_the_coordinator_belongs_to_its_entry(hass):
    coord, _ = _make_coordinator(hass)
    assert coord.config_entry.domain == DOMAIN


async def test_update_data_serves_last_known_data_within_grace_period(
    hass, sample_payload
):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_readings.side_effect = MetragenApiClientError("blip")
    assert await coord._async_update_data() == sample_payload


async def test_update_data_raises_update_failed_after_grace_period(
    hass, sample_payload
):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_readings.side_effect = MetragenApiClientError("down")
    coord._first_failure_at = (
        dt_util.utcnow() - FAILURE_GRACE_PERIOD - timedelta(seconds=1)
    )
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()


async def test_update_data_raises_update_failed_without_previous_data(hass):
    coord, client = _make_coordinator(hass)
    coord.data = None
    client.async_get_readings.side_effect = MetragenApiClientError("down")
    with pytest.raises(UpdateFailed):
        await coord._async_update_data()


async def test_update_data_clears_failure_window_after_success(hass, sample_readings):
    coord, _ = _make_coordinator(hass, readings=sample_readings)
    coord._first_failure_at = dt_util.utcnow()
    await coord._async_update_data()
    assert coord._first_failure_at is None


async def test_auth_error_is_not_absorbed_by_the_grace_period(hass, sample_payload):
    coord, client = _make_coordinator(hass)
    coord.data = sample_payload
    client.async_get_readings.side_effect = MetragenApiClientAuthenticationError("no")
    with pytest.raises(ConfigEntryAuthFailed):
        await coord._async_update_data()


async def _states(hass) -> set[str]:
    await hass.async_block_till_done()
    return {state.state for state in hass.states.async_all("sensor")}


async def test_the_poll_after_a_failure_recovers_without_a_reload(
    hass, setup_integration, mock_api_client
):
    coord = setup_integration.runtime_data.coordinator
    answer = mock_api_client.async_get_readings.side_effect
    before = await _states(hass)
    coord._first_failure_at = dt_util.utcnow() - FAILURE_GRACE_PERIOD
    mock_api_client.async_get_readings.side_effect = MetragenApiClientError("down")
    await coord.async_refresh()
    assert await _states(hass) == {"unavailable"}
    mock_api_client.async_get_readings.side_effect = answer
    await coord.async_refresh()
    assert await _states(hass) == before


async def test_failures_never_log_what_diagnostics_redact(
    hass, setup_integration, mock_api_client, sample_payload, caplog
):
    caplog.clear()
    mock_api_client.async_get_readings.side_effect = MetragenApiClientError("down")
    await setup_integration.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    records = [record for record in caplog.records if record.name.endswith("metragen")]
    assert records
    log = "".join(record.getMessage() for record in records)
    assert not [meter.code for meter in sample_payload.values() if meter.code in log]
    assert max(record.levelno for record in records) == logging.DEBUG
