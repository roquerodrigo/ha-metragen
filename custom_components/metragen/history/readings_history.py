"""Memória das leituras de cada ano."""

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from ..api import MetragenApiClientError
from ..const import LOGGER
from ..models import MetragenReadings

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime

    from ..api import MetragenApiClient
    from ..models import MetragenPayload

PREVIOUS_YEAR_INTERVAL = timedelta(days=1)
_NO_READINGS = MetragenReadings(water=(), gas=())


class MetragenReadingsHistory:
    """
    Guarda os anos já consultados, para não pedir todos ao portal a cada vez.

    O ano corrente é consultado a cada atualização, o anterior uma vez por dia, porque
    ainda pode receber dezembro ou uma correção, e os outros uma vez só. Um grid vazio
    não apaga as leituras que o portal já informou.
    """

    def __init__(self, client: MetragenApiClient) -> None:
        """Começa sem nenhum ano."""
        self._client = client
        self._years: dict[int, MetragenReadings] = {}
        self._keys_seen: dict[int, set[str]] = {}
        self._previous_year_asked: tuple[int, datetime] | None = None
        self._failure: MetragenApiClientError | None = None

    @property
    def years(self) -> Mapping[int, MetragenReadings]:
        """Retorna uma cópia dos anos conhecidos."""
        return dict(self._years)

    async def async_refresh(self, current_year: int) -> MetragenPayload:
        """
        Consulta o portal e retorna os medidores, cada um no ano mais recente dele.

        O resultado vazio significa que o portal não listou nada, ou que deixou de
        listar tudo o que já tinha informado do ano.
        """
        self._failure = None
        previous_year = current_year - 1
        current = await self._client.async_get_readings(current_year)
        previous = self._years.get(previous_year, _NO_READINGS)
        if self._is_previous_year_due(previous_year):
            try:
                previous = await self._client.async_get_readings(previous_year)
            except MetragenApiClientError as exception:
                if not current.meters:
                    raise
                LOGGER.debug("Going on without the previous year: %s", exception)
                self._failure = exception
            else:
                # Com os dois anos vazios a resposta não vale, e é pedida de novo.
                if current.meters or previous.meters:
                    self._remember(previous_year, previous)
                    self._previous_year_asked = (previous_year, dt_util.utcnow())

        lost_the_year = bool(self._keys_seen.get(current_year))
        if not current.meters and (lost_the_year or not previous.meters):
            return {}
        self._remember(current_year, current)
        return self._latest_meters(current_year)

    async def async_get_year(self, year: int) -> MetragenReadings:
        """
        Retorna um ano, consultando o portal só quando ele ainda não é conhecido.

        Depois de uma falha, nenhum outro ano é pedido até a próxima atualização.
        """
        if year not in self._years:
            if self._failure is not None:
                raise self._failure
            try:
                self._years[year] = await self._client.async_get_readings(year)
            except MetragenApiClientError as exception:
                self._failure = exception
                raise
        return self._years[year]

    def _is_previous_year_due(self, previous_year: int) -> bool:
        if self._previous_year_asked is None:
            return True
        year, asked_at = self._previous_year_asked
        return (
            year != previous_year
            or dt_util.utcnow() - asked_at >= PREVIOUS_YEAR_INTERVAL
        )

    def _remember(self, year: int, answer: MetragenReadings) -> None:
        """Guarda a resposta, mantendo um tipo que já tinha linhas e voltou vazio."""
        known = self._years.get(year, _NO_READINGS)
        self._years[year] = MetragenReadings(
            water=answer.water or known.water, gas=answer.gas or known.gas
        )
        self._keys_seen.setdefault(year, set()).update(
            meter.key for meter in answer.meters
        )

    def _latest_meters(self, current_year: int) -> MetragenPayload:
        """
        Completa o ano corrente com os medidores que ainda não têm leitura nele.

        Um medidor que já teve e sumiu não volta ao ano anterior: a leitura dele
        andaria para trás.
        """
        current = self._years[current_year]
        previous = self._years.get(current_year - 1, _NO_READINGS)
        waiting = [
            meter
            for meter in previous.meters
            if meter.key not in self._keys_seen[current_year]
        ]
        return {meter.key: meter for meter in (*current.meters, *waiting)}
