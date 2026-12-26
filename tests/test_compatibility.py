"""
Contrato com as instalações existentes.

Nada aqui pode mudar sem uma migração: são identificadores guardados nos registros
do Home Assistant, séries guardadas no recorder e estados e atributos lidos por
automações.
"""

from datetime import UTC, datetime
from itertools import accumulate

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    list_statistic_ids,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.recorder.common import (
    async_wait_recording_done,
)

from .fake_portal import GAS_GRID, WATER_GRID, FakePortal, make_row

ENTRY_ID = "01EXISTINGENTRY0000000000A"
DATA = {"username": "maria@example.com", "password": "test-password"}
SENSORS = ("reading", "monthly_consumption", "monthly_cost", "yearly_consumption")

# Por medidor: código, grid, nome dado pelo usuário e um mês por linha, com o
# período, a leitura em litros, o consumo em m³ e o valor em BRL.
METERS = {
    "water_af5678": (
        "AF5678",
        WATER_GRID,
        "Hidrômetro frio",
        [
            ((2025, 11), "100500", 4.5, 45.123),
            ((2025, 12), "106000", 5.5, 55.234),
            ((2026, 1), "112250", 6.25, 62.345),
            ((2026, 2), "117250", 5.0, 50.456),
        ],
    ),
    "water_aq5678": (
        "AQ5678",
        WATER_GRID,
        "Hidrômetro quente",
        [
            ((2025, 11), "50100", 2.1, 21.5),
            ((2025, 12), "52400", 2.3, 23.5),
            ((2026, 1), "54500", 2.1, 21.5),
            ((2026, 2), "56700", 2.2, 22.5),
        ],
    ),
    "gas_aq5678": (
        "AQ5678",
        GAS_GRID,
        "Aquecimento",
        [
            ((2025, 11), "50100", 2.1, 60.12345),
            ((2025, 12), "52400", 2.3, 66.23456),
            ((2026, 1), "54500", 2.1, 60.34567),
            ((2026, 2), "56700", 2.2, 63.45678),
        ],
    ),
}
STORED_MONTHS = 3
DEVICE_NAMES = {
    "en": {
        "water_af5678": "AF5678 Cold Water",
        "water_aq5678": "AQ5678 Hot Water",
        "gas_aq5678": "AQ5678 Gas",
    },
    "pt-BR": {
        "water_af5678": "AF5678 Água Fria",
        "water_aq5678": "AQ5678 Água Quente",
        "gas_aq5678": "AQ5678 Gás",
    },
}
COST_NAMES = {"en": "Monthly Cost", "pt-BR": "Custo Mensal"}


def _series_id(key: str) -> str:
    kind, code = key.split("_")
    return f"metragen:{code}_{kind}"


SERIES_IDS = {
    statistic_id
    for key in METERS
    for statistic_id in (_series_id(key), f"{_series_id(key)}_cost")
}


def _expected_rows() -> dict[str, list[tuple[datetime, float, float]]]:
    """Retorna ``(início, estado, soma)`` de cada mês, como as versões anteriores."""
    series = {}
    for key, (_, _, _, months) in METERS.items():
        starts = [datetime(*period, 1, 3, tzinfo=UTC) for period, *_ in months]
        readings = [int(liters) / 1000 for _, liters, _, _ in months]
        costs = [cost for *_, cost in months]
        volumes = accumulate(consumption for *_, consumption, _ in months)
        series[_series_id(key)] = [
            (start, reading, round(total, 3))
            for start, reading, total in zip(starts, readings, volumes, strict=True)
        ]
        series[f"{_series_id(key)}_cost"] = [
            (start, cost, round(total, 2))
            for start, cost, total in zip(starts, costs, accumulate(costs), strict=True)
        ]
    return series


@pytest.fixture
def portal(aioclient_mock) -> FakePortal:
    portal = FakePortal(aioclient_mock)
    for code, grid, _, months in METERS.values():
        portal.rows[grid] += [make_row(code, *month) for month in months]
    return portal


@pytest.fixture(params=["en"])
async def existing_entry(
    request, freezer, recorder_mock, hass, portal
) -> MockConfigEntry:
    """Entry de uma versão anterior, com os dispositivos renomeados pelo usuário."""
    freezer.move_to("2026-03-05 12:00:00+00:00")
    await hass.config.async_set_time_zone("America/Sao_Paulo")
    hass.config.language = request.param
    for statistic_id, rows in _expected_rows().items():
        is_cost = statistic_id.endswith("_cost")
        async_add_external_statistics(
            hass,
            {
                "mean_type": StatisticMeanType.NONE,
                "has_sum": True,
                "name": "AF5678",
                "source": "metragen",
                "statistic_id": statistic_id,
                "unit_class": None if is_cost else "volume",
                "unit_of_measurement": "BRL" if is_cost else "m³",
            },
            [
                {"start": start, "state": state, "sum": total}
                for start, state, total in rows[:STORED_MONTHS]
            ],
        )
    await async_wait_recording_done(hass)

    entry = MockConfigEntry(
        domain="metragen",
        entry_id=ENTRY_ID,
        title=DATA["username"],
        data=DATA,
        unique_id="maria_example_com",
        version=1,
    )
    entry.add_to_hass(hass)
    devices = dr.async_get(hass)
    for key, (_, _, name_by_user, _) in METERS.items():
        device = devices.async_get_or_create(
            config_entry_id=ENTRY_ID,
            identifiers={("metragen", f"{ENTRY_ID}_{key}")},
            name=DEVICE_NAMES[request.param][key],
        )
        devices.async_update_device(device.id, name_by_user=name_by_user)
        for sensor in SENSORS:
            er.async_get(hass).async_get_or_create(
                "sensor",
                "metragen",
                f"{ENTRY_ID}_{key}_{sensor}",
                config_entry=entry,
                device_id=device.id,
                suggested_object_id=f"{key}_{sensor}",
            )
    return entry


@pytest.fixture
async def loaded_entry(hass, existing_entry) -> MockConfigEntry:
    await hass.config_entries.async_setup(ENTRY_ID)
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)
    return existing_entry


async def test_the_entry_still_loads(loaded_entry):
    assert loaded_entry.state is ConfigEntryState.LOADED
    assert loaded_entry.version == 1
    assert loaded_entry.unique_id == "maria_example_com"
    assert loaded_entry.data == DATA
    assert loaded_entry.options == {}


async def test_entities_keep_their_identity(hass, loaded_entry):
    entities = er.async_entries_for_config_entry(er.async_get(hass), ENTRY_ID)
    assert {
        (entity.entity_id, entity.unique_id, entity.translation_key)
        for entity in entities
    } == {
        (f"sensor.{key}_{sensor}", f"{ENTRY_ID}_{key}_{sensor}", sensor)
        for key in METERS
        for sensor in SENSORS
    }


@pytest.mark.parametrize("existing_entry", ["en", "pt-BR"], indirect=True)
async def test_devices_keep_their_identity(hass, loaded_entry):
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), ENTRY_ID)
    assert {
        (
            *device.identifiers,
            device.name,
            device.name_by_user,
            device.manufacturer,
        )
        for device in devices
    } == {
        (
            ("metragen", f"{ENTRY_ID}_{key}"),
            DEVICE_NAMES[hass.config.language][key],
            name_by_user,
            "Metragen",
        )
        for key, (_, _, name_by_user, _) in METERS.items()
    }


EXPECTED_STATES = {
    "water_af5678": ("117.25", "5.0", "50.456", "11.25"),
    "water_aq5678": ("56.7", "2.2", "22.5", "4.3"),
    "gas_aq5678": ("56.7", "2.2", "63.45678", "4.3"),
}
SENSOR_ATTRIBUTES = {
    "reading": {
        "icon": "mdi:counter",
        "state_class": "total_increasing",
        "unit_of_measurement": "m³",
    },
    "monthly_consumption": {
        "last_reset": "2026-02-01T00:00:00-03:00",
        "state_class": "total",
        "unit_of_measurement": "m³",
    },
    "monthly_cost": {
        "device_class": "monetary",
        "last_reset": "2026-02-01T00:00:00-03:00",
        "state_class": "total",
        "unit_of_measurement": "BRL",
    },
    "yearly_consumption": {
        "last_reset": "2026-01-01T00:00:00-03:00",
        "state_class": "total",
        "unit_of_measurement": "m³",
    },
}
SENSOR_NAMES = {
    "en": {
        "reading": "Reading",
        "monthly_consumption": "Monthly Consumption",
        "monthly_cost": "Monthly Cost",
        "yearly_consumption": "Yearly Consumption",
    },
    "pt-BR": {
        "reading": "Leitura",
        "monthly_consumption": "Consumo Mensal",
        "monthly_cost": "Custo Mensal",
        "yearly_consumption": "Consumo Anual",
    },
}


@pytest.mark.parametrize("existing_entry", ["en", "pt-BR"], indirect=True)
@pytest.mark.parametrize("key", METERS)
async def test_states_and_attributes_stay_the_same(hass, loaded_entry, key):
    code, _, name_by_user, _ = METERS[key]
    names = SENSOR_NAMES[hass.config.language]
    for sensor, value in zip(SENSORS, EXPECTED_STATES[key], strict=True):
        state = hass.states.get(f"sensor.{key}_{sensor}")
        assert state.state == value
        assert state.attributes == {
            "attribution": "Data provided by Sistema Metragen",
            "device_class": key.split("_")[0],
            "friendly_name": f"{name_by_user} {names[sensor]}",
            "meter_code": code,
            "month": 2,
            "year": 2026,
            **SENSOR_ATTRIBUTES[sensor],
        }


async def test_the_statistics_continue_the_stored_series(hass, loaded_entry):
    series = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        dt_util.utc_from_timestamp(0),
        None,
        SERIES_IDS,
        "hour",
        None,
        {"state", "sum"},
    )
    assert {
        statistic_id: [
            (dt_util.utc_from_timestamp(row["start"]), row["state"], row["sum"])
            for row in rows
        ]
        for statistic_id, rows in series.items()
    } == _expected_rows()


@pytest.mark.parametrize("existing_entry", ["en", "pt-BR"], indirect=True)
async def test_the_statistics_keep_their_metadata(hass, loaded_entry):
    metadata = await get_instance(hass).async_add_executor_job(
        list_statistic_ids, hass, SERIES_IDS
    )
    language = hass.config.language
    assert {
        (
            item["statistic_id"],
            item["source"],
            item["name"],
            item["statistics_unit_of_measurement"],
            item["unit_class"],
            item["has_sum"],
            item["mean_type"],
        )
        for item in metadata
    } == {
        (statistic_id, "metragen", name, unit, unit_class, True, StatisticMeanType.NONE)
        for key, device_name in DEVICE_NAMES[language].items()
        for statistic_id, name, unit, unit_class in (
            (_series_id(key), device_name, "m³", "volume"),
            (
                f"{_series_id(key)}_cost",
                f"{device_name} {COST_NAMES[language]}",
                "BRL",
                None,
            ),
        )
    }
