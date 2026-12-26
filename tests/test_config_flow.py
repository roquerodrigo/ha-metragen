import logging
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from custom_components.metragen.api import (
    MetragenApiClient,
    MetragenApiClientAuthenticationError,
    MetragenApiClientCommunicationError,
    MetragenApiClientError,
    MetragenApiClientSessionExpiredError,
)
from custom_components.metragen.const import DOMAIN

from .conftest import CREDENTIALS, UNIQUE_ID, setups_since_the_last_reset
from .fake_portal import LOGIN, LOGIN_PAGE, WATER_GRID, FakePortal

if TYPE_CHECKING:
    from collections.abc import Generator

NEW_CREDENTIALS = {**CREDENTIALS, "password": "new-test-password"}
OTHER_ACCOUNT = {"username": "jane@example.com", "password": "test-password"}
ERRORS = pytest.mark.parametrize(
    ("exception", "error"),
    [
        (MetragenApiClientAuthenticationError("rejected"), "auth"),
        (MetragenApiClientCommunicationError("offline"), "connection"),
        (MetragenApiClientSessionExpiredError("empty"), "no_access"),
        (MetragenApiClientError("unexpected"), "unknown"),
    ],
)
UPDATES = pytest.mark.parametrize(
    ("start", "reason"),
    [
        ("start_reauth_flow", "reauth_successful"),
        ("start_reconfigure_flow", "reconfigure_successful"),
    ],
)


@pytest.fixture
def portal(aioclient_mock) -> FakePortal:
    return FakePortal(aioclient_mock)


@pytest.fixture(autouse=True)
def log_in(recorder_mock, mock_api_client) -> Generator:
    """Substitui o login que valida as credenciais."""
    with patch(
        "custom_components.metragen.config_flow.MetragenApiClient"
    ) as client_class:
        login = AsyncMock(return_value=None)
        client_class.return_value.async_login = login
        client_class.return_value.async_get_readings = AsyncMock()
        yield login


async def _start_user_flow(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def _submit(hass, flow, user_input):
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], user_input)
    await hass.async_block_till_done(wait_background_tasks=True)
    return result


async def test_user_creates_the_entry(hass):
    flow = await _start_user_flow(hass)
    assert flow["type"] is FlowResultType.FORM
    result = await _submit(hass, flow, CREDENTIALS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == CREDENTIALS["username"]
    assert result["data"] == CREDENTIALS
    assert result["result"].unique_id == UNIQUE_ID


@ERRORS
async def test_user_recovers_from_an_error(hass, log_in, exception, error):
    flow = await _start_user_flow(hass)
    log_in.side_effect = exception
    result = await _submit(hass, flow, CREDENTIALS)
    assert result["errors"] == {"base": error}
    log_in.side_effect = None
    result = await _submit(hass, flow, CREDENTIALS)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_aborts_on_a_configured_account(hass, config_entry):
    result = await _submit(hass, await _start_user_flow(hass), CREDENTIALS)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    "failure", [None, MetragenApiClientCommunicationError("offline")]
)
async def test_validation_releases_its_session(hass, log_in, failure):
    log_in.side_effect = failure
    with patch(
        "custom_components.metragen.config_flow.async_create_clientsession"
    ) as create:
        sessions = []
        create.side_effect = lambda *args, **kwargs: (
            sessions.append(async_create_clientsession(*args, **kwargs)) or sessions[-1]
        )
        await _submit(hass, await _start_user_flow(hass), CREDENTIALS)
    create.assert_called_once_with(hass, auto_cleanup=False)
    assert [session.closed for session in sessions] == [True]


@UPDATES
async def test_new_credentials_reload_a_loaded_entry_once(
    hass, setup_integration, mock_api_client, start, reason
):
    flow = await getattr(setup_integration, start)(hass)
    mock_api_client.async_get_readings.reset_mock()
    result = await _submit(hass, flow, NEW_CREDENTIALS)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert setup_integration.data == NEW_CREDENTIALS
    assert setup_integration.state is ConfigEntryState.LOADED
    assert setups_since_the_last_reset(mock_api_client) == 1


@UPDATES
async def test_the_credentials_of_another_account_are_refused(
    hass, setup_integration, start, reason
):
    flow = await getattr(setup_integration, start)(hass)
    result = await _submit(hass, flow, OTHER_ACCOUNT)
    assert result["reason"] == "unique_id_mismatch"
    assert setup_integration.data == CREDENTIALS


@ERRORS
async def test_reauth_recovers_from_an_error(
    hass, setup_integration, log_in, exception, error
):
    flow = await setup_integration.start_reauth_flow(hass)
    log_in.side_effect = exception
    result = await _submit(hass, flow, NEW_CREDENTIALS)
    assert result["errors"] == {"base": error}
    log_in.side_effect = None
    result = await _submit(hass, flow, NEW_CREDENTIALS)
    assert result["reason"] == "reauth_successful"


async def test_a_login_that_shows_no_readings_creates_no_entry(hass, log_in, portal):
    portal.answers[WATER_GRID] = {"text": ""}
    with patch(
        "custom_components.metragen.config_flow.MetragenApiClient", MetragenApiClient
    ):
        result = await _submit(hass, await _start_user_flow(hass), CREDENTIALS)
        assert result["errors"] == {"base": "no_access"}
        portal.answers.clear()
        result = await _submit(hass, result, CREDENTIALS)
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    "answers",
    [
        {LOGIN: {"text": LOGIN_PAGE}},
        {LOGIN: {"status": 503}},
        {WATER_GRID: {"text": ""}},
        {WATER_GRID: {"text": "<html>"}},
    ],
)
async def test_the_log_never_holds_what_the_user_typed(
    hass, log_in, portal, caplog, answers
):
    caplog.set_level(logging.DEBUG)
    typed = {"username": "typed-login", "password": "typed-secret"}
    portal.answers = answers
    with patch(
        "custom_components.metragen.config_flow.MetragenApiClient", MetragenApiClient
    ):
        result = await _submit(hass, await _start_user_flow(hass), typed)
    assert result["errors"]
    records = [
        record
        for record in caplog.records
        if record.name == "custom_components.metragen"
    ]
    assert records
    assert "typed-" not in caplog.text
