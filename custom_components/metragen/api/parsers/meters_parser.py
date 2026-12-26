"""Parser dos grids de leituras."""

import json
from typing import TYPE_CHECKING, cast

from homeassistant.util import slugify

from ...models import MetragenMeter, MetragenMeterKind, MetragenMeterReading
from ..exceptions import MetragenApiClientError

if TYPE_CHECKING:
    from .read_response import MetragenReadResponse
    from .reading_row import MetragenReadingRow

_LITERS_PER_CUBIC_METER = 1000.0


def parse_meters(kind: MetragenMeterKind, text: str) -> tuple[MetragenMeter, ...]:
    """Agrupa as linhas de um grid por medidor, com as leituras em ordem de mês."""
    try:
        parsed = json.loads(text)
    except ValueError as exception:
        msg = f"Failed to parse the meter grid response: {exception}"
        raise MetragenApiClientError(msg) from exception
    if not isinstance(parsed, dict):
        msg = "Failed to parse the meter grid response: unexpected shape"
        raise MetragenApiClientError(msg)
    readings_by_code: dict[str, list[MetragenMeterReading]] = {}
    for row in cast("MetragenReadResponse", parsed)["Data"] or []:
        readings_by_code.setdefault(row["Medidor"], []).append(_parse_reading(row))
    return tuple(
        MetragenMeter(
            kind=kind,
            code=code,
            slug=slugify(code),
            readings=tuple(
                sorted(readings, key=lambda reading: (reading.year, reading.month)),
            ),
        )
        for code, readings in sorted(readings_by_code.items())
    )


def _parse_reading(row: MetragenReadingRow) -> MetragenMeterReading:
    """Monta uma leitura a partir de uma linha do grid."""
    return MetragenMeterReading(
        year=row["Ano"],
        month=row["Mes"],
        previous_reading=_cubic_meters(row["Anterior"]),
        current_reading=_cubic_meters(row["Leitura"]),
        consumption=row["Consumodiv"] or 0.0,
        cost=row["Valordiv"] or 0.0,
    )


def _cubic_meters(raw_liters: str | None) -> float:
    """Transforma o valor bruto do contador, informado em litros, em metros cúbicos."""
    return round(float(raw_liters or 0) / _LITERS_PER_CUBIC_METER, 3)
