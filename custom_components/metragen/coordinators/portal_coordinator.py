"""Coordinator que consulta as leituras no portal."""

from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from ..api import MetragenApiClientAuthenticationError, MetragenApiClientError
from ..const import DOMAIN, FAILURE_GRACE_PERIOD, LOGGER
from ..statistics import MetragenStatisticsImporter

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime, timedelta

    from homeassistant.core import HomeAssistant

    from ..api import MetragenApiClient
    from ..models import MetragenConfigEntry, MetragenPayload, MetragenReadings


class MetragenPortalCoordinator(DataUpdateCoordinator["MetragenPayload"]):
    """Coordinator que busca os medidores e as leituras no portal."""

    config_entry: MetragenConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: MetragenConfigEntry,
        client: MetragenApiClient,
        scan_interval: timedelta,
    ) -> None:
        """Inicializa."""
        super().__init__(
            hass=hass,
            logger=LOGGER,
            name=DOMAIN,
            update_interval=scan_interval,
            always_update=False,
            config_entry=config_entry,
        )
        self._client = client
        self._importer = MetragenStatisticsImporter(hass, client)
        self._first_failure_at: datetime | None = None

    async def _async_update_data(self) -> MetragenPayload:
        """Busca os dados da API, tolerando quedas mais curtas que a carência."""
        current_year = dt_util.now().year
        try:
            listed = await self._fetch_recent_years(current_year)
        except MetragenApiClientAuthenticationError as exception:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="invalid_auth",
            ) from exception
        except MetragenApiClientError as exception:
            return self._handle_failure(exception)

        self._first_failure_at = None
        payload = _latest_meters(listed)
        await self._importer.async_import(payload.values(), listed)
        return payload

    async def _fetch_recent_years(
        self, current_year: int
    ) -> dict[int, MetragenReadings]:
        """
        Consulta o ano corrente e, quando falta algum tipo de medidor, o anterior.

        As leituras são publicadas mensalmente, então no começo do ano um tipo pode
        ainda não ter linhas.
        """
        current = await self._client.async_get_readings(current_year)
        listed = {current_year: current}
        if not current.water or not current.gas:
            previous_year = current_year - 1
            listed[previous_year] = await self._client.async_get_readings(previous_year)
        return listed

    def _handle_failure(self, exception: MetragenApiClientError) -> MetragenPayload:
        """
        Serve os últimos dados conhecidos enquanto a queda é menor que a carência.

        As leituras só mudam uma vez por mês, então manter os últimos valores
        conhecidos durante uma queda do portal não custa nada em precisão e
        mantém todas as entidades disponíveis para automações e histórico. Uma
        queda de verdade ainda aparece quando a janela se encerra, e erros de
        autenticação nunca chegam aqui, então a reautenticação é pedida na hora.
        """
        now = dt_util.utcnow()
        if self._first_failure_at is None:
            self._first_failure_at = now

        last_known_data: MetragenPayload | None = self.data
        if (
            last_known_data is not None
            and now - self._first_failure_at < FAILURE_GRACE_PERIOD
        ):
            LOGGER.debug("Serving the last known portal data: %s", exception)
            return last_known_data

        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="update_failed",
            translation_placeholders={"error": str(exception)},
        ) from exception


def _latest_meters(listed: Mapping[int, MetragenReadings]) -> MetragenPayload:
    """
    Reúne, por medidor, o ano mais recente em que cada tipo tem linhas.

    Assim a leitura mais recente continua sendo informada na virada do ano.
    """
    water = next((year.water for year in listed.values() if year.water), ())
    gas = next((year.gas for year in listed.values() if year.gas), ())
    return {meter.key: meter for meter in (*water, *gas)}
