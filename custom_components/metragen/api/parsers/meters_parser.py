"""Parser dos grids de leituras."""

from collections.abc import Mapping
from typing import TYPE_CHECKING

from homeassistant.util import slugify

from ...const import LOGGER
from ...models import MetragenMeter, MetragenMeterReading
from ..exceptions import MetragenApiClientError
from .json_values import parse_json_object, read_integer, read_number

if TYPE_CHECKING:
    from ...models import JsonObject, JsonValue, MetragenMeterKind

_LITERS_PER_CUBIC_METER = 1000
_YEARS = range(1000, 10000)
_MONTHS = range(1, 13)


def parse_meters(kind: MetragenMeterKind, text: str) -> tuple[MetragenMeter, ...]:
    """
    Agrupa as linhas de um grid por medidor, com as leituras em ordem de mês.

    De duas linhas do mesmo medidor e mês vale a última. Somá-las mudaria o valor já
    guardado nas estatísticas.

    Um grid sem linhas é um ano sem leituras. Já um grid em que nenhuma linha se
    aproveita é um formato desconhecido, e levanta um erro em vez de passar por vazio.
    """
    what = f"the {kind} grid"
    body = parse_json_object(text, what)
    rows = body.get("Data")
    if rows is None and "Data" in body:
        return ()
    if not isinstance(rows, list):
        msg = f"Failed to parse {what}: unexpected shape"
        raise MetragenApiClientError(msg)

    readings_by_code: dict[str, dict[tuple[int, int], MetragenMeterReading]] = {}
    unreadable = 0
    for row in rows:
        code = row.get("Medidor") if isinstance(row, Mapping) else None
        reading = _parse_reading(row) if isinstance(row, Mapping) else None
        if reading is None or not isinstance(code, str) or not code.strip():
            unreadable += 1
        else:
            months = readings_by_code.setdefault(code, {})
            months[reading.year, reading.month] = reading
    if unreadable:
        LOGGER.debug("Skipped %d unreadable rows of %s", unreadable, what)
        if not readings_by_code:
            msg = f"Failed to parse {what}: no row is readable"
            raise MetragenApiClientError(msg)
    return tuple(
        MetragenMeter(
            kind=kind,
            code=code,
            slug=slugify(code),
            readings=tuple(months[month] for month in sorted(months)),
        )
        for code, months in sorted(readings_by_code.items())
    )


def _parse_reading(row: JsonObject) -> MetragenMeterReading | None:
    """
    Monta uma leitura, ou None quando a linha não diz de que mês ela é.

    ``Anterior`` e ``Leitura`` trazem o contador bruto, em litros e como texto. Os
    campos ``*div`` já vêm convertidos para metros cúbicos e BRL.
    """
    year, month = read_integer(row.get("Ano")), read_integer(row.get("Mes"))
    if year is None or month is None or year not in _YEARS or month not in _MONTHS:
        return None
    return MetragenMeterReading(
        year=year,
        month=month,
        previous_reading=_cubic_meters(row.get("Anterior")),
        current_reading=_cubic_meters(row.get("Leitura")),
        consumption=read_number(row.get("Consumodiv")),
        cost=read_number(row.get("Valordiv")),
    )


def _cubic_meters(liters: JsonValue) -> float | None:
    """Transforma o valor do contador, informado em litros, em metros cúbicos."""
    number = read_number(liters)
    return None if number is None else round(number / _LITERS_PER_CUBIC_METER, 3)
