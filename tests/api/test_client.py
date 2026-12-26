import asyncio
import traceback

import aiohttp
import pytest
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from custom_components.metragen.api import (
    MetragenApiClient,
    MetragenApiClientAuthenticationError,
    MetragenApiClientCommunicationError,
    MetragenApiClientError,
)
from custom_components.metragen.api import client as client_module
from custom_components.metragen.api.client import REQUEST_TIMEOUT_SECONDS

from ..fake_portal import (
    BASE_URL,
    GAS_GRID,
    LOGIN,
    RESIDENT_AREA,
    WATER_GRID,
    YEAR_FILTER,
    FakePortal,
    make_row,
)


@pytest.fixture
def portal(aioclient_mock) -> FakePortal:
    portal = FakePortal(aioclient_mock)
    portal.logged_in = True
    portal.rows[WATER_GRID] = [
        make_row("AQ1234", (2026, 7), "39150", 5.5, 0.0),
        make_row("AF1234", (2026, 7), "86350", 6.1, 96.432),
        make_row("AF1234", (2025, 12), "72750", 7.5, 120.456),
    ]
    portal.rows[GAS_GRID] = [make_row("AQ1234", (2026, 5), "28450", 4.3, 140.98765)]
    return portal


@pytest.fixture
def client(hass, portal) -> MetragenApiClient:
    return MetragenApiClient(
        username="99886", password="p", session=async_create_clientsession(hass)
    )


async def test_login_posts_the_resident_credentials(client, portal):
    await client.async_login()
    assert portal.calls == [(LOGIN, {"Morador_id": "99886", "Senhaportal": "p"})]


async def test_login_rejected_raises_auth_error(client, portal):
    portal.accepts_credentials = False
    with pytest.raises(MetragenApiClientAuthenticationError, match="rejected"):
        await client.async_login()


async def test_get_readings_returns_the_meters_of_the_year(client):
    readings = await client.async_get_readings(2026)
    assert [meter.key for meter in readings.water] == ["water_af1234", "water_aq1234"]
    assert [meter.key for meter in readings.gas] == ["gas_aq1234"]
    assert [reading.month for reading in readings.water[0].readings] == [7]


async def test_get_readings_selects_the_year_before_reading_the_grids(client, portal):
    await client.async_get_readings(2025)
    assert [endpoint for endpoint, _ in portal.calls] == [
        RESIDENT_AREA,
        YEAR_FILTER,
        WATER_GRID,
        GAS_GRID,
    ]
    assert portal.forms_of(YEAR_FILTER) == [{"ano": "2025"}]
    assert portal.forms_of(WATER_GRID) == [
        {"sort": "", "page": "1", "pageSize": "1000", "group": "", "filter": ""}
    ]


async def test_get_readings_logs_in_when_the_session_lapsed(client, portal):
    portal.logged_in = False
    readings = await client.async_get_readings(2026)
    assert len(readings.water) == 2
    assert len(portal.forms_of(LOGIN)) == 1
    assert len(portal.forms_of(WATER_GRID)) == 2


async def test_get_readings_does_not_log_in_while_the_session_is_valid(client, portal):
    await client.async_get_readings(2026)
    assert portal.forms_of(LOGIN) == []


async def test_get_readings_propagates_rejected_credentials(client, portal):
    portal.logged_in = False
    portal.accepts_credentials = False
    with pytest.raises(MetragenApiClientAuthenticationError, match="rejected"):
        await client.async_get_readings(2026)


@pytest.mark.parametrize("grid", [WATER_GRID, GAS_GRID])
async def test_an_empty_grid_after_an_accepted_login_is_not_a_credentials_error(
    client, portal, grid
):
    portal.answers[grid] = {"text": " "}
    with pytest.raises(MetragenApiClientError, match="not authenticated") as raised:
        await client.async_get_readings(2026)
    assert not isinstance(raised.value, MetragenApiClientAuthenticationError)
    assert len(portal.forms_of(LOGIN)) == 1


@pytest.mark.parametrize("text", ["<html>oops</html>", "[]", '{"Data": [{}]}'])
async def test_an_unexpected_grid_is_an_api_error(client, portal, text):
    portal.answers[WATER_GRID] = {"text": text}
    with pytest.raises(MetragenApiClientError, match="Failed to parse the water grid"):
        await client.async_get_readings(2026)


@pytest.mark.parametrize(
    ("answer", "cause"),
    [
        ({"status": 400}, "HTTP 400"),
        ({"status": 404}, "HTTP 404"),
        ({"status": 503}, "HTTP 503"),
        ({"exc": aiohttp.ServerDisconnectedError()}, "ServerDisconnectedError"),
        ({"exc": ConnectionResetError()}, "ConnectionResetError"),
    ],
)
async def test_transport_failures_are_communication_errors(
    client, portal, answer, cause
):
    portal.answers[LOGIN] = answer
    with pytest.raises(
        MetragenApiClientCommunicationError,
        match=f"^Failed to fetch AcessoAoPortal: {cause}$",
    ):
        await client.async_login()


async def test_an_undecodable_answer_is_an_api_error(client, portal):
    portal.answers[LOGIN] = {"response": b"\xff"}
    with pytest.raises(MetragenApiClientError, match="not readable"):
        await client.async_login()


def test_the_portal_has_half_a_minute_to_answer():
    assert REQUEST_TIMEOUT_SECONDS == 30


async def test_a_request_that_is_never_answered_says_so(
    hass, aioclient_mock, monkeypatch
):
    async def _never_answer(*_args):
        await asyncio.Event().wait()

    monkeypatch.setattr(client_module, "REQUEST_TIMEOUT_SECONDS", 0.01)
    aioclient_mock.post(f"{BASE_URL}/{LOGIN}", side_effect=_never_answer)
    client = MetragenApiClient("99886", "p", async_create_clientsession(hass))
    with pytest.raises(
        MetragenApiClientCommunicationError, match=r"no answer in 0\.01 s"
    ):
        async with asyncio.timeout(1):
            await client.async_login()


async def test_the_traceback_does_not_quote_the_request(client, portal):
    portal.answers[LOGIN] = {
        "exc": aiohttp.ClientError(f"POST {BASE_URL}/{LOGIN}?token=hunter2")
    }
    with pytest.raises(MetragenApiClientCommunicationError) as raised:
        await client.async_login()
    assert "hunter2" not in "".join(traceback.format_exception(raised.value))
