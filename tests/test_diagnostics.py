import json

from custom_components.metragen.api import MetragenApiClientError
from custom_components.metragen.diagnostics import async_get_config_entry_diagnostics

from .conftest import CREDENTIALS


async def test_diagnostics_describe_the_entry(hass, setup_integration):
    diagnostics = await async_get_config_entry_diagnostics(hass, setup_integration)
    assert diagnostics["entry"] == {
        "version": 1,
        "domain": "metragen",
        "data": {"username": "**REDACTED**", "password": "**REDACTED**"},
        "options": {},
    }


async def test_diagnostics_describe_the_meters(hass, setup_integration):
    diagnostics = await async_get_config_entry_diagnostics(hass, setup_integration)
    meters = diagnostics["coordinator_data"]
    assert list(meters) == ["meter_1", "meter_2", "meter_3"]
    assert meters["meter_1"]["kind"] == "water"
    assert meters["meter_1"]["readings"][-1]["current_reading"] == 86.35


async def test_diagnostics_hold_nothing_that_identifies_the_resident(
    hass, setup_integration, sample_payload
):
    diagnostics = await async_get_config_entry_diagnostics(hass, setup_integration)
    dump = json.dumps(diagnostics).lower()
    codes = [meter.code.lower() for meter in sample_payload.values()]
    assert not [code for code in codes if code in dump]
    assert not [value for value in CREDENTIALS.values() if f'"{value}"' in dump]


async def test_diagnostics_of_an_entry_that_failed_to_load(
    recorder_mock, hass, config_entry, mock_api_client
):
    mock_api_client.async_get_readings.side_effect = MetragenApiClientError("down")
    await hass.config_entries.async_setup(config_entry.entry_id)
    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diagnostics["coordinator_data"] is None
    assert diagnostics["entry"]["domain"] == "metragen"
