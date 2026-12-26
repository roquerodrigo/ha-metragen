import probatio
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType

from ..conftest import setups_since_the_last_reset


async def test_the_form_starts_with_the_default(hass, setup_integration):
    result = await hass.config_entries.options.async_init(setup_integration.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["data_schema"]({}) == {"scan_interval": 3600}


async def test_the_form_starts_with_the_stored_option(hass, setup_integration):
    stored = {"scan_interval": 1200.0}
    hass.config_entries.async_update_entry(setup_integration, options=stored)
    result = await hass.config_entries.options.async_init(setup_integration.entry_id)
    assert result["data_schema"]({}) == stored


async def test_a_new_option_reloads_the_entry_once(
    hass, setup_integration, mock_api_client
):
    flow = await hass.config_entries.options.async_init(setup_integration.entry_id)
    mock_api_client.async_get_readings.reset_mock()
    options = {"scan_interval": 600}
    result = await hass.config_entries.options.async_configure(flow["flow_id"], options)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert setup_integration.options == options
    assert setup_integration.state is ConfigEntryState.LOADED
    coordinator = setup_integration.runtime_data.coordinator
    assert coordinator.update_interval.total_seconds() == 600
    assert setups_since_the_last_reset(mock_api_client) == 1


async def test_the_interval_is_never_shorter_than_five_minutes(hass, setup_integration):
    result = await hass.config_entries.options.async_init(setup_integration.entry_id)
    schema = result["data_schema"]
    assert schema({"scan_interval": 300}) == {"scan_interval": 300}
    with pytest.raises(probatio.Invalid):
        schema({"scan_interval": 299})
