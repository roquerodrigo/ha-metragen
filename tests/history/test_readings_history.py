from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from custom_components.metragen.api import MetragenApiClientError
from custom_components.metragen.history import MetragenReadingsHistory
from custom_components.metragen.models import MetragenMeterKind, MetragenReadings

from ..conftest import make_meter, make_reading

EMPTY = MetragenReadings(water=(), gas=())
HOUR = timedelta(hours=1)


def _year(year, *water, gas=()):
    """Monta um ano com uma leitura de janeiro por medidor."""
    readings = (make_reading(year, 1, year - 2000.0, 1.0),)
    return MetragenReadings(
        water=tuple(
            make_meter(MetragenMeterKind.WATER, code, readings) for code in water
        ),
        gas=tuple(make_meter(MetragenMeterKind.GAS, code, readings) for code in gas),
    )


@pytest.fixture
def client() -> AsyncMock:
    client = AsyncMock()
    client.answers = {}

    async def _answer(year):
        answer = client.answers.get(year, EMPTY)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client.async_get_readings.side_effect = _answer
    return client


@pytest.fixture
def history(client) -> MetragenReadingsHistory:
    return MetragenReadingsHistory(client)


def _asked(client) -> list[int]:
    years = [call.args[0] for call in client.async_get_readings.await_args_list]
    client.async_get_readings.reset_mock()
    return years


def _years_shown(payload) -> dict[str, int]:
    return {key: meter.latest.year for key, meter in payload.items()}


async def test_the_previous_year_is_asked_once_a_day(client, history, freezer):
    client.answers = {2027: _year(2027, "AF1"), 2026: _year(2026, "AF1")}
    await history.async_refresh(2027)
    assert _asked(client) == [2027, 2026]
    freezer.tick(timedelta(hours=23))
    await history.async_refresh(2027)
    assert _asked(client) == [2027]
    freezer.tick(HOUR)
    await history.async_refresh(2027)
    assert _asked(client) == [2027, 2026]


async def test_a_new_year_asks_for_the_one_that_ended(client, history):
    client.answers = {2026: _year(2026, "AF1")}
    await history.async_refresh(2026)
    _asked(client)
    assert _years_shown(await history.async_refresh(2027)) == {"water_af1": 2026}
    assert _asked(client) == [2027, 2026]


async def test_a_previous_year_that_failed_is_asked_again(client, history):
    client.answers = {2027: _year(2027, "AF1"), 2026: MetragenApiClientError("down")}
    assert _years_shown(await history.async_refresh(2027)) == {"water_af1": 2027}
    client.answers[2026] = _year(2026, "AF1", "AQ1")
    assert _years_shown(await history.async_refresh(2027)) == {
        "water_af1": 2027,
        "water_aq1": 2026,
    }


async def test_a_failure_with_nothing_in_hand_is_raised(client, history):
    client.answers = {2026: MetragenApiClientError("down")}
    with pytest.raises(MetragenApiClientError, match="down"):
        await history.async_refresh(2027)


async def test_each_meter_without_a_reading_shows_the_previous_year(client, history):
    client.answers = {
        2027: _year(2027, "AF1"),
        2026: _year(2026, "AF1", "AQ1", gas=("AQ1",)),
    }
    assert _years_shown(await history.async_refresh(2027)) == {
        "water_af1": 2027,
        "water_aq1": 2026,
        "gas_aq1": 2026,
    }


async def test_a_meter_that_left_does_not_go_back_a_year(client, history):
    client.answers = {
        2027: _year(2027, "AF1", "AQ1"),
        2026: _year(2026, "AF1", "AQ1"),
    }
    await history.async_refresh(2027)
    client.answers[2027] = _year(2027, "AF1")
    for _ in range(2):
        assert _years_shown(await history.async_refresh(2027)) == {"water_af1": 2027}


async def test_an_empty_grid_keeps_the_known_readings(client, history, freezer):
    client.answers = {
        2027: _year(2027, "AF1", gas=("AQ1",)),
        2026: _year(2026, "AF1", gas=("AQ1",)),
    }
    before = await history.async_refresh(2027)
    years = history.years
    client.answers = {2027: _year(2027, "AF1")}
    freezer.tick(timedelta(days=1))
    assert await history.async_refresh(2027) == before
    assert history.years == years


async def test_losing_the_whole_year_is_an_empty_answer(client, history):
    client.answers = {2027: _year(2027, "AF1"), 2026: _year(2026, "AF1")}
    before = await history.async_refresh(2027)
    client.answers[2027] = EMPTY
    assert await history.async_refresh(2027) == {}
    client.answers[2027] = _year(2027, "AF1")
    assert await history.async_refresh(2027) == before


async def test_two_empty_years_stay_an_empty_answer(client, history, freezer):
    client.answers = {2026: _year(2026, "AF1")}
    assert await history.async_refresh(2027)
    client.answers = {}
    freezer.tick(timedelta(days=1))
    for _ in range(2):
        _asked(client)
        assert await history.async_refresh(2027) == {}
        assert _asked(client) == [2027, 2026]


async def test_older_years_are_asked_once(client, history):
    client.answers = {2020: _year(2020, "AF1")}
    for _ in range(2):
        assert await history.async_get_year(2020) == client.answers[2020]
    assert _asked(client) == [2020]


async def test_no_other_year_is_asked_after_a_failure(client, history):
    client.answers = {2027: _year(2027, "AF1"), 2020: MetragenApiClientError("down")}
    await history.async_refresh(2027)
    _asked(client)
    for year in (2020, 2019):
        with pytest.raises(MetragenApiClientError, match="down"):
            await history.async_get_year(year)
    assert _asked(client) == [2020]
    await history.async_refresh(2027)
    client.answers = {}
    assert await history.async_get_year(2019) == EMPTY
