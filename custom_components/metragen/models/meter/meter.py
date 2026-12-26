"""Um medidor Metragen e as leituras que o portal informa para ele."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .kind import MetragenMeterKind

if TYPE_CHECKING:
    from .reading import MetragenMeterReading

_HOT_WATER_CODE_PREFIX = "AQ"
_COLD_WATER_CODE_PREFIX = "AF"


@dataclass(frozen=True, slots=True)
class MetragenMeter:
    """
    Medidor e as leituras de um ano dele, em ordem cronológica.

    ``slug`` é o código do portal na forma usada nos identificadores do Home Assistant.
    """

    kind: MetragenMeterKind
    code: str
    slug: str
    readings: tuple[MetragenMeterReading, ...]

    @property
    def key(self) -> str:
        """Retorna o identificador que permanece estável entre atualizações."""
        return f"{self.kind}_{self.slug}"

    @property
    def latest(self) -> MetragenMeterReading | None:
        """Retorna a leitura mais recente, se o portal informou alguma."""
        return self.readings[-1] if self.readings else None

    @property
    def yearly_consumption(self) -> float | None:
        """
        Retorna o consumo acumulado no ano da leitura mais recente.

        Sem o consumo de um dos meses o total não é conhecido, e é None.
        """
        latest = self.latest
        if latest is None:
            return None
        total = 0.0
        for reading in self.readings:
            if reading.year == latest.year:
                if reading.consumption is None:
                    return None
                total += reading.consumption
        return round(total, 3)

    @property
    def device_translation_key(self) -> str:
        """
        Retorna a chave de tradução que nomeia o que o medidor mede.

        A medição individualizada rotula os medidores com um prefixo para água
        quente (``AQ``) e água fria (``AF``); qualquer outro código recai no
        tipo puro.
        """
        if self.kind is MetragenMeterKind.GAS:
            return "gas_meter"
        code = self.code.upper()
        if code.startswith(_HOT_WATER_CODE_PREFIX):
            return "hot_water_meter"
        if code.startswith(_COLD_WATER_CODE_PREFIX):
            return "cold_water_meter"
        return "water_meter"


type MetragenPayload = Mapping[str, MetragenMeter]
