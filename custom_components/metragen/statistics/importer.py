"""Importação do histórico mensal do portal para as estatísticas de longo prazo."""

from typing import TYPE_CHECKING

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.const import UnitOfVolume
from homeassistant.helpers.translation import async_get_cached_translations
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import VolumeConverter

from ..api import MetragenApiClientError
from ..const import CURRENCY_BRAZILIAN_REAL, DOMAIN, LOGGER
from .listed_month import MetragenListedMonth
from .revision import month_of, revise_series
from .series_row import MetragenSeriesRow

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from homeassistant.core import HomeAssistant

    from ..api import MetragenApiClient
    from ..models import MetragenMeter, MetragenMeterReading, MetragenReadings

MAX_HISTORY_YEARS = 10
_VOLUME_DIGITS = 3
_COST_DIGITS = 2


class MetragenStatisticsImporter:
    """
    Importa as leituras mensais de cada medidor como estatísticas externas.

    O estado de um sensor traz só a leitura mais recente, enquanto o portal
    guarda uma linha por mês. É nas estatísticas de longo prazo que o Home
    Assistant armazena esse tipo de histórico: elas alimentam o painel de
    energia e o card de gráfico de estatísticas. Cada medidor recebe
    ``metragen:<code>_<kind>`` em metros cúbicos, com a leitura como estado, e
    ``metragen:<code>_<kind>_cost`` em BRL, com o mesmo nome do dispositivo do
    medidor, para que o seletor do painel de energia leia igual à lista de
    dispositivos.

    A primeira importação volta um ano de cada vez até o portal não informar nenhum
    medidor. As seguintes conferem o ano corrente e o anterior, e os que faltarem
    até a última linha guardada, então um mês corrigido ou publicado com atraso
    acerta a série, e um ajuste que o usuário fez nas somas é mantido. Os metadados
    são enviados a cada atualização para que as séries acompanhem uma troca de
    idioma.
    """

    def __init__(self, hass: HomeAssistant, client: MetragenApiClient) -> None:
        """Vincula o importador à conta cujos medidores ele importa."""
        self._hass = hass
        self._client = client
        self._listed: Mapping[int, MetragenReadings] = {}

    async def async_import(
        self,
        meters: Iterable[MetragenMeter],
        recent: Mapping[int, MetragenReadings],
    ) -> None:
        """
        Importa cada medidor, ou adia a importação quando o portal falha.

        ``recent`` são os anos que a atualização acabou de consultar, a começar pelo
        corrente. Os anos já encerrados não são consultados de novo.
        """
        current_year = max(recent)
        previously_listed = self._listed
        listed = {
            year: readings
            for year, readings in previously_listed.items()
            if year < current_year - 1
        } | dict(recent)
        try:
            for meter in meters:
                await self._async_import_meter(
                    meter, current_year, listed, previously_listed
                )
        except MetragenApiClientError as exception:
            LOGGER.debug(
                "Failed to fetch the reading history, retrying on the next refresh: %s",
                exception,
            )
            return
        self._listed = listed

    async def _async_import_meter(
        self,
        meter: MetragenMeter,
        current_year: int,
        listed: dict[int, MetragenReadings],
        previously_listed: Mapping[int, MetragenReadings],
    ) -> None:
        """Acerta as duas séries de um medidor com os meses que o portal informa."""
        consumption_id = f"{DOMAIN}:{meter.slug}_{meter.kind}"
        cost_id = f"{consumption_id}_cost"
        stored_consumption = await self._async_stored_rows(consumption_id)
        await self._async_complete_history(listed, current_year, stored_consumption)
        readings = _readings_of(meter, listed)
        previous_readings = _readings_of(meter, previously_listed)
        device_name = self._device_name(meter)
        self._import_series(
            self._metadata(
                consumption_id,
                device_name,
                unit_class=VolumeConverter.UNIT_CLASS,
                unit=UnitOfVolume.CUBIC_METERS,
            ),
            revise_series(
                stored_consumption,
                _listed_consumption(readings),
                _listed_consumption(previous_readings),
                digits=_VOLUME_DIGITS,
            ),
        )
        self._import_series(
            self._metadata(
                cost_id,
                f"{device_name} {self._monthly_cost_name()}",
                unit_class=None,
                unit=CURRENCY_BRAZILIAN_REAL,
            ),
            revise_series(
                await self._async_stored_rows(cost_id),
                _listed_cost(readings),
                _listed_cost(previous_readings),
                digits=_COST_DIGITS,
            ),
        )

    async def _async_complete_history(
        self,
        listed: dict[int, MetragenReadings],
        current_year: int,
        stored: list[MetragenSeriesRow],
    ) -> None:
        """Consulta os anos anteriores que ainda podem ter meses fora da série."""
        oldest_year = current_year - MAX_HISTORY_YEARS
        if stored:
            last_stored_year, _ = month_of(stored[-1].start)
            oldest_year = max(oldest_year, min(last_stored_year, current_year - 1))
        for year in range(current_year - 1, oldest_year - 1, -1):
            if year not in listed:
                listed[year] = await self._client.async_get_readings(year)
            if not listed[year].meters:
                return

    def _import_series(
        self, metadata: StatisticMetaData, rows: list[MetragenSeriesRow]
    ) -> None:
        """Grava só o que muda na série, e sempre os metadados dela."""
        if rows:
            LOGGER.debug("Importing %d months of statistics", len(rows))
        async_add_external_statistics(
            self._hass, metadata, [_statistic_data(row) for row in rows]
        )

    async def _async_stored_rows(self, statistic_id: str) -> list[MetragenSeriesRow]:
        """Retorna todas as linhas guardadas da série, uma por mês."""
        series = await get_instance(self._hass).async_add_executor_job(
            statistics_during_period,
            self._hass,
            dt_util.utc_from_timestamp(0),
            None,
            {statistic_id},
            "hour",
            None,
            {"state", "sum"},
        )
        return [
            MetragenSeriesRow(
                start=dt_util.utc_from_timestamp(row["start"]),
                state=row.get("state"),
                total=row.get("sum") or 0.0,
            )
            for row in series.get(statistic_id, [])
        ]

    def _device_name(self, meter: MetragenMeter) -> str:
        """Nomeia a série como o dispositivo do medidor, no idioma configurado."""
        translations = async_get_cached_translations(
            self._hass, self._hass.config.language, "device", DOMAIN
        )
        template = translations.get(
            f"component.{DOMAIN}.device.{meter.device_translation_key}.name",
            "{code}",
        )
        return template.format(code=meter.code)

    def _monthly_cost_name(self) -> str:
        """Retorna o nome traduzido do sensor de valor mensal."""
        translations = async_get_cached_translations(
            self._hass, self._hass.config.language, "entity", DOMAIN
        )
        return translations.get(
            f"component.{DOMAIN}.entity.sensor.monthly_cost.name", "cost"
        )

    def _metadata(
        self,
        statistic_id: str,
        name: str,
        *,
        unit_class: str | None,
        unit: str,
    ) -> StatisticMetaData:
        """Descreve uma série para o recorder."""
        return StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=name,
            source=DOMAIN,
            statistic_id=statistic_id,
            unit_class=unit_class,
            unit_of_measurement=unit,
        )


def _readings_of(
    meter: MetragenMeter, listed: Mapping[int, MetragenReadings]
) -> Iterable[MetragenMeterReading]:
    """Reúne as leituras de um medidor em todos os anos, uma por mês."""
    return {
        (reading.year, reading.month): reading
        for year in listed.values()
        for candidate in year.meters
        if candidate.key == meter.key
        for reading in candidate.readings
    }.values()


def _listed_consumption(
    readings: Iterable[MetragenMeterReading],
) -> list[MetragenListedMonth]:
    """Retorna o consumo dos meses em que ele é conhecido."""
    return [
        MetragenListedMonth(
            start=dt_util.start_of_local_day(reading.period_start),
            value=reading.consumption,
            state=reading.current_reading,
        )
        for reading in readings
        if reading.consumption is not None
    ]


def _listed_cost(
    readings: Iterable[MetragenMeterReading],
) -> list[MetragenListedMonth]:
    """Retorna o valor dos meses em que ele é conhecido."""
    return [
        MetragenListedMonth(
            start=dt_util.start_of_local_day(reading.period_start),
            value=reading.cost,
            state=reading.cost,
        )
        for reading in readings
        if reading.cost is not None
    ]


def _statistic_data(row: MetragenSeriesRow) -> StatisticData:
    """Passa uma linha para o formato que o recorder importa."""
    data = StatisticData(start=row.start, sum=row.total)
    if row.state is not None:
        data["state"] = row.state
    return data
