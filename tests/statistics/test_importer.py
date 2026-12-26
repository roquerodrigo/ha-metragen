import json
import logging
from dataclasses import replace
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    list_statistic_ids,
    statistics_during_period,
)
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.metragen.api import MetragenApiClientCommunicationError
from custom_components.metragen.api.parsers import parse_meters
from custom_components.metragen.history import MetragenReadingsHistory
from custom_components.metragen.history.readings_history import PREVIOUS_YEAR_INTERVAL
from custom_components.metragen.models import MetragenMeterKind, MetragenReadings
from custom_components.metragen.statistics import MetragenStatisticsImporter

from ..conftest import make_meter, make_reading

CONSUMPTION_ID = "metragen:af5678_water"
COST_ID = "metragen:af5678_water_cost"
OCTOBER = make_reading(2026, 10, 100.0, 10.0, 100.10)
NOVEMBER = make_reading(2026, 11, 111.0, 11.0, 110.20)
DECEMBER = make_reading(2026, 12, 123.0, 12.0, 120.30)
JANUARY = make_reading(2027, 1, 136.0, 13.0, 130.40)
FEBRUARY = make_reading(2027, 2, 150.0, 14.0, 140.50)


def _listing(*readings, code="AF5678", kind=MetragenMeterKind.WATER):
    """Agrupa as leituras por ano, como o portal as lista."""
    listing: dict[int, MetragenReadings] = {}
    for year in {reading.year for reading in readings}:
        meter = make_meter(kind, code, [r for r in readings if r.year == year])
        is_water = kind is MetragenMeterKind.WATER
        listing[year] = MetragenReadings(
            water=(meter,) if is_water else (), gas=() if is_water else (meter,)
        )
    return listing


@pytest.fixture
def client() -> MagicMock:
    client = MagicMock()
    client.listing = {}
    client.async_get_readings = AsyncMock(
        side_effect=lambda year: client.listing.get(
            year, MetragenReadings(water=(), gas=())
        )
    )
    return client


@pytest.fixture
def import_readings(recorder_mock, hass, client, freezer):
    """Importa as leituras que o portal lista, como na consulta do dia seguinte."""
    history = MetragenReadingsHistory(client)
    importer = MetragenStatisticsImporter(hass, history)

    async def _import(*readings, after_restart=False) -> None:
        nonlocal history, importer
        if after_restart:
            history = MetragenReadingsHistory(client)
            importer = MetragenStatisticsImporter(hass, history)
        freezer.tick(PREVIOUS_YEAR_INTERVAL)
        client.async_get_readings.reset_mock()
        client.listing = _listing(*readings)
        current_year = max(client.listing)
        payload = await history.async_refresh(current_year)
        await importer.async_import(payload.values(), current_year)
        await async_wait_recording_done(hass)

    return _import


@pytest.fixture
def stored_series(recorder_mock, hass):
    """Lê de volta do recorder as linhas ``(início, estado, soma)`` de uma série."""

    async def _read(statistic_id: str) -> list[tuple]:
        series = await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            dt_util.utc_from_timestamp(0),
            None,
            {statistic_id},
            "hour",
            None,
            {"state", "sum"},
        )
        return [
            (
                dt_util.as_local(dt_util.utc_from_timestamp(row["start"])).date(),
                row["state"],
                row["sum"],
            )
            for row in series.get(statistic_id, [])
        ]

    return _read


@pytest.fixture
def adjust_sum(recorder_mock, hass):
    """Ajusta uma soma como as ferramentas de estatísticas do Home Assistant."""

    async def _adjust(statistic_id: str, month: date, amount: float, unit: str) -> None:
        get_instance(hass).async_adjust_statistics(
            statistic_id, dt_util.start_of_local_day(month), amount, unit
        )
        await async_wait_recording_done(hass)

    return _adjust


def _fail_on(client, *years) -> None:
    """Faz o portal falhar só nestes anos."""

    down = MetragenApiClientCommunicationError("down")

    async def _answer(year):
        if year in years:
            raise down
        return client.listing.get(year, MetragenReadings(water=(), gas=()))

    client.async_get_readings.side_effect = _answer


def _years_asked(client) -> list[int]:
    return [call.args[0] for call in client.async_get_readings.await_args_list]


async def test_first_import_writes_every_month(import_readings, stored_series):
    await import_readings(NOVEMBER, DECEMBER, JANUARY)
    assert await stored_series(CONSUMPTION_ID) == [
        (date(2026, 11, 1), 111.0, 11.0),
        (date(2026, 12, 1), 123.0, 23.0),
        (date(2027, 1, 1), 136.0, 36.0),
    ]
    assert await stored_series(COST_ID) == [
        (date(2026, 11, 1), 110.20, 110.20),
        (date(2026, 12, 1), 120.30, 230.50),
        (date(2027, 1, 1), 130.40, 360.90),
    ]


async def test_first_import_walks_back_until_an_empty_year(import_readings, client):
    await import_readings(
        make_reading(2022, 5, 1.0, 1.0), make_reading(2025, 5, 2.0, 1.0), DECEMBER
    )
    assert _years_asked(client) == [2026, 2025, 2024]


async def test_first_import_goes_back_ten_years_at_most(import_readings, client):
    await import_readings(
        *(make_reading(year, 5, 1.0, 1.0) for year in range(2005, 2027))
    )
    assert _years_asked(client) == list(range(2026, 2015, -1))


async def test_closed_years_are_asked_once(import_readings, client):
    unknown = replace(DECEMBER, consumption=None)
    history = [make_reading(year, 5, 1.0, None) for year in (2024, 2025)]
    await import_readings(*history, unknown)
    await import_readings(*history, unknown)
    assert _years_asked(client) == [2026, 2025]


async def test_later_imports_ask_only_the_previous_year(import_readings, client):
    history = [make_reading(year, 5, 1.0, 1.0) for year in (2024, 2025, 2026)]
    await import_readings(*history)
    await import_readings(*history, after_restart=True)
    assert _years_asked(client) == [2026, 2025]


async def test_a_reading_published_in_december_and_only_seen_in_january_is_kept(
    import_readings, stored_series
):
    await import_readings(OCTOBER, NOVEMBER)
    await import_readings(OCTOBER, NOVEMBER, DECEMBER, JANUARY, after_restart=True)
    assert await stored_series(CONSUMPTION_ID) == [
        (date(2026, 10, 1), 100.0, 10.0),
        (date(2026, 11, 1), 111.0, 21.0),
        (date(2026, 12, 1), 123.0, 33.0),
        (date(2027, 1, 1), 136.0, 46.0),
    ]
    assert [row[2] for row in await stored_series(COST_ID)] == [
        100.10,
        210.30,
        330.60,
        461.0,
    ]


async def test_the_years_missed_while_home_assistant_was_off_are_recovered(
    import_readings, stored_series
):
    skipped_year = make_reading(2027, 6, 200.0, 5.0)
    latest = make_reading(2028, 1, 210.0, 6.0)
    await import_readings(NOVEMBER)
    await import_readings(NOVEMBER, DECEMBER, skipped_year, latest, after_restart=True)
    assert [row[2] for row in await stored_series(CONSUMPTION_ID)] == [11, 23, 28, 34]


async def test_a_month_published_out_of_order_enters_in_order(
    import_readings, stored_series
):
    await import_readings(NOVEMBER, JANUARY)
    await import_readings(NOVEMBER, DECEMBER, JANUARY, FEBRUARY)
    assert [row[1:] for row in await stored_series(CONSUMPTION_ID)] == [
        (111.0, 11.0),
        (123.0, 23.0),
        (136.0, 36.0),
        (150.0, 50.0),
    ]


async def test_the_same_readings_change_nothing(import_readings, stored_series, caplog):
    await import_readings(NOVEMBER, DECEMBER)
    before = await stored_series(CONSUMPTION_ID)
    caplog.clear()
    await import_readings(NOVEMBER, DECEMBER)
    assert await stored_series(CONSUMPTION_ID) == before
    assert "months of statistics" not in caplog.text


@pytest.mark.parametrize("after_restart", [False, True])
async def test_a_revised_month_corrects_the_months_after_it(
    import_readings, stored_series, after_restart
):
    await import_readings(NOVEMBER, DECEMBER, JANUARY)
    revised = make_reading(2026, 12, 121.0, 10.0, 100.0)
    await import_readings(NOVEMBER, revised, JANUARY, after_restart=after_restart)
    assert [row[1:] for row in await stored_series(CONSUMPTION_ID)] == [
        (111.0, 11.0),
        (121.0, 21.0),
        (136.0, 34.0),
    ]
    assert [row[1:] for row in await stored_series(COST_ID)] == [
        (110.20, 110.20),
        (100.0, 210.20),
        (130.40, 340.60),
    ]


async def test_a_revised_consumption_with_the_same_reading_is_corrected(
    import_readings, stored_series
):
    await import_readings(NOVEMBER, DECEMBER, JANUARY)
    await import_readings(NOVEMBER, replace(DECEMBER, consumption=10.0), JANUARY)
    assert [row[1:] for row in await stored_series(CONSUMPTION_ID)] == [
        (111.0, 11.0),
        (123.0, 21.0),
        (136.0, 34.0),
    ]


async def test_a_sum_adjusted_by_hand_survives_the_next_imports(
    import_readings, stored_series, adjust_sum
):
    await import_readings(NOVEMBER, DECEMBER, JANUARY)
    await adjust_sum(CONSUMPTION_ID, date(2026, 12, 1), -2, "m³")
    await adjust_sum(COST_ID, date(2026, 12, 1), -50, "BRL")
    consumption = await stored_series(CONSUMPTION_ID)
    cost = await stored_series(COST_ID)
    assert [row[2] for row in consumption] == [11.0, 21.0, 34.0]
    assert [row[2] for row in cost] == pytest.approx([110.20, 180.50, 310.90])

    await import_readings(NOVEMBER, DECEMBER, JANUARY, after_restart=True)
    assert await stored_series(CONSUMPTION_ID) == consumption
    assert [row[2] for row in await stored_series(COST_ID)] == pytest.approx(
        [row[2] for row in cost]
    )

    revised = make_reading(2026, 11, 110.0, 10.0, 100.20)
    await import_readings(revised, DECEMBER, JANUARY, FEBRUARY)
    assert [row[2] for row in await stored_series(CONSUMPTION_ID)] == [10, 20, 33, 47]
    assert [row[2] for row in await stored_series(COST_ID)] == pytest.approx(
        [100.20, 170.50, 300.90, 441.40]
    )


async def test_a_month_without_a_value_is_skipped_until_it_arrives(
    import_readings, stored_series
):
    unknown = replace(DECEMBER, consumption=None, cost=None, current_reading=None)
    await import_readings(NOVEMBER, unknown, JANUARY)
    assert await stored_series(CONSUMPTION_ID) == [
        (date(2026, 11, 1), 111.0, 11.0),
        (date(2027, 1, 1), 136.0, 24.0),
    ]
    assert [row[0].month for row in await stored_series(COST_ID)] == [11, 1]

    await import_readings(NOVEMBER, DECEMBER, JANUARY)
    assert [row[2] for row in await stored_series(CONSUMPTION_ID)] == [11, 23, 36]


async def test_a_value_the_portal_stopped_informing_is_kept(
    import_readings, stored_series
):
    await import_readings(NOVEMBER, DECEMBER, JANUARY)
    before = await stored_series(CONSUMPTION_ID), await stored_series(COST_ID)
    unknown = replace(DECEMBER, consumption=None, cost=None, current_reading=None)
    await import_readings(NOVEMBER, unknown, JANUARY)
    assert (
        await stored_series(CONSUMPTION_ID),
        await stored_series(COST_ID),
    ) == before


async def test_a_zero_left_by_a_missing_value_is_corrected(
    import_readings, stored_series
):
    zeros = make_reading(2026, 12, 0.0, 0.0, 0.0)
    await import_readings(NOVEMBER, zeros)
    await import_readings(NOVEMBER, DECEMBER, after_restart=True)
    assert [row[1:] for row in await stored_series(CONSUMPTION_ID)] == [
        (111.0, 11.0),
        (123.0, 23.0),
    ]
    assert [row[2] for row in await stored_series(COST_ID)] == [110.20, 230.50]


async def test_a_month_without_a_reading_has_a_sum_and_no_state(
    import_readings, stored_series
):
    await import_readings(replace(NOVEMBER, current_reading=None), DECEMBER)
    assert [row[1:] for row in await stored_series(CONSUMPTION_ID)] == [
        (None, 11.0),
        (123.0, 23.0),
    ]


@pytest.mark.parametrize("new_time_zone", ["America/Manaus", "Europe/Madrid"])
async def test_a_new_time_zone_does_not_duplicate_the_months(
    hass, import_readings, stored_series, new_time_zone
):
    await hass.config.async_set_time_zone("America/Sao_Paulo")
    await import_readings(NOVEMBER, DECEMBER)
    await hass.config.async_set_time_zone(new_time_zone)
    before = await stored_series(CONSUMPTION_ID)
    await import_readings(NOVEMBER, DECEMBER, JANUARY)
    assert await stored_series(CONSUMPTION_ID) == [
        *before,
        (date(2027, 1, 1), 136.0, 36.0),
    ]


async def test_a_failed_previous_year_does_not_hold_the_current_one(
    client, import_readings, stored_series
):
    await import_readings(NOVEMBER)
    _fail_on(client, 2026)
    await import_readings(NOVEMBER, DECEMBER, JANUARY, after_restart=True)
    assert [row[1:] for row in await stored_series(CONSUMPTION_ID)] == [
        (111.0, 11.0),
        (136.0, 24.0),
    ]
    _fail_on(client)
    await import_readings(NOVEMBER, DECEMBER, JANUARY)
    assert [row[1:] for row in await stored_series(CONSUMPTION_ID)] == [
        (111.0, 11.0),
        (123.0, 23.0),
        (136.0, 36.0),
    ]


async def test_a_failed_year_asks_for_no_other_until_the_next_poll(
    client, import_readings
):
    _fail_on(client, 2026)
    await import_readings(OCTOBER, JANUARY)
    assert _years_asked(client) == [2027, 2026]


async def test_the_first_import_waits_for_the_whole_history(
    client, import_readings, stored_series
):
    older = make_reading(2024, 5, 50.0, 5.0)
    previous = make_reading(2025, 5, 60.0, 6.0)
    _fail_on(client, 2024)
    await import_readings(older, previous, DECEMBER)
    assert await stored_series(CONSUMPTION_ID) == []
    _fail_on(client)
    await import_readings(older, previous, DECEMBER)
    assert [row[2] for row in await stored_series(CONSUMPTION_ID)] == [5, 11, 23]


async def test_a_long_absence_waits_for_the_years_that_failed(
    client, import_readings, stored_series
):
    skipped_year = make_reading(2027, 6, 200.0, 5.0)
    latest = make_reading(2028, 1, 210.0, 6.0)
    await import_readings(NOVEMBER)
    _fail_on(client, 2026)
    await import_readings(NOVEMBER, DECEMBER, skipped_year, latest, after_restart=True)
    assert [row[2] for row in await stored_series(CONSUMPTION_ID)] == [11]
    _fail_on(client)
    await import_readings(NOVEMBER, DECEMBER, skipped_year, latest)
    assert [row[2] for row in await stored_series(CONSUMPTION_ID)] == [11, 23, 28, 34]


async def test_a_month_with_two_rows_keeps_what_was_stored(
    hass, import_readings, stored_series
):
    """
    A linha gravada por uma versão que somava as duas não é refeita.

    O estado do custo é o da última linha do mês, e somar as duas o mudaria.
    """
    first = {"Ano": 2026, "Mes": 12, "Medidor": "AF5678", "Leitura": "118000"}
    rows = [
        first | {"Consumodiv": 7.0, "Valordiv": 70.0},
        first | {"Leitura": "123000", "Consumodiv": 5.0, "Valordiv": 50.0},
    ]
    [meter] = parse_meters(MetragenMeterKind.WATER, json.dumps({"Data": rows}))
    for statistic_id, state, total in (
        (CONSUMPTION_ID, 123.0, 12.0),
        (COST_ID, 50.0, 120.0),
    ):
        async_add_external_statistics(
            hass,
            {
                "mean_type": StatisticMeanType.NONE,
                "has_sum": True,
                "name": "AF5678",
                "source": "metragen",
                "statistic_id": statistic_id,
                "unit_class": None if statistic_id == COST_ID else "volume",
                "unit_of_measurement": "BRL" if statistic_id == COST_ID else "m³",
            },
            [
                {
                    "start": dt_util.start_of_local_day(date(2026, 12, 1)),
                    "state": state,
                    "sum": total,
                }
            ],
        )
    await async_wait_recording_done(hass)
    await import_readings(*meter.readings)
    assert [row[1:] for row in await stored_series(CONSUMPTION_ID)] == [(123.0, 12.0)]
    assert [row[1:] for row in await stored_series(COST_ID)] == [(50.0, 120.0)]


async def test_the_series_follow_a_new_language_without_new_months(
    hass, setup_integration
):
    async def _names() -> dict[str, str]:
        await async_wait_recording_done(hass)
        metadata = await get_instance(hass).async_add_executor_job(
            list_statistic_ids,
            hass,
            {"metragen:af1234_water", "metragen:af1234_water_cost"},
        )
        return {item["statistic_id"]: item["name"] for item in metadata}

    assert await _names() == {
        "metragen:af1234_water": "AF1234 Cold Water",
        "metragen:af1234_water_cost": "AF1234 Cold Water Monthly Cost",
    }
    hass.config.language = "pt-BR"
    for category in ("device", "entity"):
        await async_get_translations(hass, "pt-BR", category, ["metragen"])
    await setup_integration.runtime_data.coordinator.async_refresh()
    assert await _names() == {
        "metragen:af1234_water": "AF1234 Água Fria",
        "metragen:af1234_water_cost": "AF1234 Água Fria Custo Mensal",
    }


async def test_the_log_never_names_the_meter(client, import_readings, caplog):
    caplog.set_level(logging.DEBUG)
    await import_readings(NOVEMBER, DECEMBER)
    _fail_on(client, 2025)
    await import_readings(NOVEMBER, DECEMBER, after_restart=True)
    messages = [
        record.getMessage().lower()
        for record in caplog.records
        if record.name == "custom_components.metragen"
    ]
    assert any("incomplete reading history" in message for message in messages)
    assert not [message for message in messages if "af5678" in message]


async def test_each_kind_of_the_same_code_has_its_own_series(
    recorder_mock, hass, client, stored_series
):
    listing = MetragenReadings(
        water=(make_meter(MetragenMeterKind.WATER, "AQ5678", [NOVEMBER]),),
        gas=(make_meter(MetragenMeterKind.GAS, "AQ5678", [DECEMBER]),),
    )
    client.listing = {2026: listing}
    history = MetragenReadingsHistory(client)
    payload = await history.async_refresh(2026)
    await MetragenStatisticsImporter(hass, history).async_import(payload.values(), 2026)
    await async_wait_recording_done(hass)
    assert [row[2] for row in await stored_series("metragen:aq5678_water")] == [11.0]
    assert [row[2] for row in await stored_series("metragen:aq5678_gas")] == [12.0]
