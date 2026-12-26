from datetime import timedelta
from unittest.mock import MagicMock, patch

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.metragen.api import (
    MetragenApiClientAuthenticationError,
    MetragenApiClientError,
)
from custom_components.metragen.const import DEFAULT_SCAN_INTERVAL_SECONDS, DOMAIN


async def test_setup_entry_loads_successfully(hass, setup_integration):
    assert setup_integration.state == ConfigEntryState.LOADED


async def test_setup_entry_creates_sensors_for_every_meter(
    hass, setup_integration, sample_payload
):
    assert len(hass.states.async_all("sensor")) == len(sample_payload) * 4


async def test_setup_entry_gives_the_client_a_dedicated_session(
    recorder_mock, hass, mock_api_client
):
    session = MagicMock()
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"username": "user", "password": "pass"},
        unique_id="user",
    )
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.metragen.async_create_clientsession",
            return_value=session,
        ) as create_session,
        patch("custom_components.metragen.MetragenApiClient") as client_class,
    ):
        client_class.return_value = mock_api_client
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state == ConfigEntryState.LOADED
    create_session.assert_called_once_with(hass)
    assert client_class.call_args.kwargs["session"] is session


async def test_unload_entry_succeeds(hass, setup_integration):
    assert await hass.config_entries.async_unload(setup_integration.entry_id)
    assert setup_integration.state == ConfigEntryState.NOT_LOADED


async def test_unload_removes_the_listeners(hass, setup_integration):
    coordinator = setup_integration.runtime_data.coordinator
    assert coordinator._listeners
    await hass.config_entries.async_unload(setup_integration.entry_id)
    assert not coordinator._listeners


async def test_unload_entry_makes_entities_unavailable(hass, setup_integration):
    await hass.config_entries.async_unload(setup_integration.entry_id)
    await hass.async_block_till_done()
    for state in hass.states.async_all("sensor"):
        assert state.state == "unavailable"


async def test_reload_entry_restores_loaded_state(
    hass, setup_integration, mock_api_client
):
    await hass.config_entries.async_reload(setup_integration.entry_id)
    await hass.async_block_till_done()
    assert setup_integration.state == ConfigEntryState.LOADED


async def test_scan_interval_defaults_to_const(hass, setup_integration):
    assert setup_integration.runtime_data.coordinator.update_interval == timedelta(
        seconds=DEFAULT_SCAN_INTERVAL_SECONDS
    )


async def test_scan_interval_picks_up_options(recorder_mock, hass, mock_api_client):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"username": "user", "password": "pass"},
        options={CONF_SCAN_INTERVAL: 600},
        unique_id="user",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.coordinator.update_interval == timedelta(seconds=600)


async def _remove_device(hass, hass_ws_client, entry, meter_key: str) -> bool:
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, f"{entry.entry_id}_{meter_key}")},
    )
    assert await async_setup_component(hass, "config", {})
    client = await hass_ws_client(hass)
    response = await client.remove_device(device.id)
    await hass.async_block_till_done()
    return response["success"]


async def test_remove_device_refuses_a_meter_the_portal_lists(
    hass, hass_ws_client, setup_integration
):
    assert not await _remove_device(
        hass, hass_ws_client, setup_integration, "water_af1234"
    )


async def test_remove_device_allows_a_meter_the_portal_no_longer_lists(
    hass, hass_ws_client, setup_integration
):
    assert await _remove_device(hass, hass_ws_client, setup_integration, "water_gone")


async def test_remove_device_of_an_unloaded_entry(
    hass, hass_ws_client, setup_integration
):
    await hass.config_entries.async_unload(setup_integration.entry_id)
    assert await _remove_device(hass, hass_ws_client, setup_integration, "water_gone")


async def test_a_removed_meter_that_returns_gets_its_sensors_back(
    hass, hass_ws_client, setup_integration, sample_payload
):
    coordinator = setup_integration.runtime_data.coordinator
    coordinator.async_set_updated_data(
        {key: meter for key, meter in sample_payload.items() if key != "gas_aq1234"}
    )
    assert await _remove_device(hass, hass_ws_client, setup_integration, "gas_aq1234")
    assert len(hass.states.async_all("sensor")) == 8
    coordinator.async_set_updated_data(sample_payload)
    await hass.async_block_till_done()
    assert len(hass.states.async_all("sensor")) == 12


async def test_setup_retries_while_the_portal_is_down(
    recorder_mock, hass, config_entry, mock_api_client
):
    mock_api_client.async_get_readings.side_effect = MetragenApiClientError("down")
    with patch(
        "custom_components.metragen.async_create_clientsession"
    ) as create_session:
        sessions = []
        create_session.side_effect = lambda hass: (
            sessions.append(async_create_clientsession(hass)) or sessions[-1]
        )
        await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert [session.closed for session in sessions] == [True]


async def test_setup_starts_reauth_when_the_credentials_are_rejected(
    recorder_mock, hass, config_entry, mock_api_client
):
    mock_api_client.async_get_readings.side_effect = (
        MetragenApiClientAuthenticationError("rejected")
    )
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == SOURCE_REAUTH


async def test_unloading_stops_the_polling(
    hass, setup_integration, mock_api_client, freezer
):
    await hass.config_entries.async_unload(setup_integration.entry_id)
    mock_api_client.async_get_readings.reset_mock()
    freezer.tick(timedelta(seconds=DEFAULT_SCAN_INTERVAL_SECONDS + 60))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    mock_api_client.async_get_readings.assert_not_awaited()
