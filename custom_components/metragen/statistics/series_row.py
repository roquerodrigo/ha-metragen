"""Linha de uma série guardada no recorder."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime


@dataclass(frozen=True, slots=True)
class MetragenSeriesRow:
    """Estado e soma acumulada de um mês."""

    start: datetime
    state: float | None
    total: float
