import json
import logging

import pytest

from custom_components.metragen.api import MetragenApiClientError
from custom_components.metragen.api.parsers import parse_meters
from custom_components.metragen.models import MetragenMeterKind, MetragenMeterReading

from ...fake_portal import make_row

ROW = make_row("AF5678", (2026, 7), "86350", 6.1, 96.432) | {"Anterior": "80250"}


def _parse(*rows, kind=MetragenMeterKind.WATER):
    return parse_meters(kind, json.dumps({"Data": rows}))


def test_a_row_becomes_a_reading_in_cubic_meters():
    [meter] = _parse(ROW)
    assert (meter.kind, meter.code, meter.key) == ("water", "AF5678", "water_af5678")
    assert meter.readings == (
        MetragenMeterReading(
            year=2026,
            month=7,
            previous_reading=80.25,
            current_reading=86.35,
            consumption=6.1,
            cost=96.432,
        ),
    )


def test_rows_are_grouped_by_meter_in_chronological_order():
    meters = _parse(
        ROW | {"Medidor": "AQ5678"},
        ROW,
        ROW | {"Mes": 6},
        ROW | {"Ano": 2025, "Mes": 12},
        kind=MetragenMeterKind.GAS,
    )
    assert [meter.key for meter in meters] == ["gas_af5678", "gas_aq5678"]
    assert [(reading.year, reading.month) for reading in meters[0].readings] == [
        (2025, 12),
        (2026, 6),
        (2026, 7),
    ]


def test_the_last_row_of_a_month_wins():
    [meter] = _parse(ROW, ROW | {"Consumodiv": 1.0}, ROW | {"Mes": 6})
    assert [(reading.month, reading.consumption) for reading in meter.readings] == [
        (6, 6.1),
        (7, 1.0),
    ]
    assert meter.yearly_consumption == 7.1


@pytest.mark.parametrize("missing", [None, "", "n/d"])
@pytest.mark.parametrize(
    ("name", "field"),
    [
        ("Anterior", "previous_reading"),
        ("Leitura", "current_reading"),
        ("Consumodiv", "consumption"),
        ("Valordiv", "cost"),
    ],
)
def test_a_value_the_portal_does_not_inform_is_none(name, field, missing):
    [meter] = _parse(ROW | {name: missing})
    assert getattr(meter.latest, field) is None


def test_a_field_absent_from_the_row_is_none():
    [meter] = _parse({"Ano": 2026, "Mes": 7, "Medidor": "AF5678"})
    assert meter.latest == MetragenMeterReading(2026, 7, None, None, None, None)


def test_a_real_zero_is_kept():
    [meter] = _parse(ROW | {"Leitura": "0", "Consumodiv": 0, "Valordiv": 0.0})
    assert meter.latest.current_reading == 0
    assert meter.latest.consumption == 0
    assert meter.latest.cost == 0


@pytest.mark.parametrize("text", ['{"Data": []}', '{"Data": null, "Total": 0}'])
def test_a_grid_without_rows_has_no_meters(text):
    assert parse_meters(MetragenMeterKind.GAS, text) == ()


BAD_ROWS = pytest.mark.parametrize(
    "bad_row",
    [
        None,
        "AF5678",
        {},
        ROW | {"Medidor": None},
        ROW | {"Medidor": " "},
        ROW | {"Ano": None},
        ROW | {"Mes": "julho"},
        ROW | {"Mes": 13},
        ROW | {"Ano": 0},
    ],
)


@BAD_ROWS
def test_an_unreadable_row_spares_the_others(bad_row, caplog):
    with caplog.at_level(logging.DEBUG):
        [meter] = _parse(bad_row, ROW)
    assert len(meter.readings) == 1
    assert "Skipped 1 unreadable rows of the water grid" in caplog.text
    assert "AF5678" not in caplog.text


@BAD_ROWS
def test_a_grid_in_which_nothing_is_readable_is_an_error(bad_row):
    with pytest.raises(MetragenApiClientError, match="no row is readable"):
        _parse(bad_row)


@pytest.mark.parametrize("text", ["{}", '{"Data": {}}', '{"Data": "x"}'])
def test_a_grid_of_an_unexpected_shape_is_an_error(text):
    with pytest.raises(MetragenApiClientError, match="the gas grid: unexpected shape"):
        parse_meters(MetragenMeterKind.GAS, text)
