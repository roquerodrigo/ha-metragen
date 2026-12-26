"""Uma leitura mensal de um medidor Metragen."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class MetragenMeterReading:
    """
    Leitura mensal de um medidor, volumes em metros cúbicos e valor em BRL.

    Um número que o portal não informou é None.
    """

    year: int
    month: int
    previous_reading: float | None
    current_reading: float | None
    consumption: float | None
    cost: float | None

    @property
    def period_start(self) -> date:
        """Retorna o primeiro dia do mês que a leitura cobre."""
        return date(self.year, self.month, 1)
