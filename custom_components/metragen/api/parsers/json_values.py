"""Leitura de valores de um payload cujos tipos a origem não garante."""

import json
import math
from collections.abc import Mapping
from typing import TYPE_CHECKING

from ...const import LOGGER
from ..exceptions import MetragenApiClientError

if TYPE_CHECKING:
    from ...models import JsonObject, JsonValue


def parse_json_object(text: str, what: str) -> JsonObject:
    """Interpreta um objeto JSON, nomeando no erro o que não era um."""
    try:
        parsed: JsonValue = json.loads(text)
    except ValueError:
        msg = f"Failed to parse {what}: the answer is not JSON"
        raise MetragenApiClientError(msg) from None
    if not isinstance(parsed, Mapping):
        msg = f"Failed to parse {what}: unexpected shape"
        raise MetragenApiClientError(msg)
    return parsed


def read_number(value: JsonValue) -> float | None:
    """
    Lê um número que pode vir como texto.

    Retorna None quando ele falta ou não é um número. Um 0 no lugar entraria nas
    estatísticas como se fosse uma leitura.
    """
    if value is None or value == "":
        return None
    try:
        number = float(value) if isinstance(value, str | int | float) else math.nan
    except ValueError, OverflowError:
        number = math.nan
    if isinstance(value, bool) or not math.isfinite(number):
        LOGGER.debug("Ignored a field that is not a number")
        return None
    return number


def read_integer(value: JsonValue) -> int | None:
    """Lê um número inteiro; um com casas decimais não é um, e dá None."""
    number = read_number(value)
    return int(number) if number is not None and number.is_integer() else None
