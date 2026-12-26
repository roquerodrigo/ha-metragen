"""Coordinator que consulta as leituras no portal."""

from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from ..api import (
    MetragenApiClientAuthenticationError,
    MetragenApiClientError,
    MetragenApiClientSessionExpiredError,
)
from ..const import DOMAIN, FAILURE_GRACE_PERIOD, LOGGER
from ..history import MetragenReadingsHistory
from ..statistics import MetragenStatisticsImporter

if TYPE_CHECKING:
    from datetime import datetime, timedelta

    from homeassistant.core import HomeAssistant

    from ..api import MetragenApiClient
    from ..models import MetragenConfigEntry, MetragenPayload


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
        self._history = MetragenReadingsHistory(client)
        self._importer = MetragenStatisticsImporter(hass, self._history)
        self._first_failure_at: datetime | None = None

    async def _async_update_data(self) -> MetragenPayload:
        """Busca os dados da API, tolerando quedas mais curtas que a carência."""
        current_year = dt_util.now().year
        try:
            payload = await self._history.async_refresh(current_year)
        except MetragenApiClientAuthenticationError as exception:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN,
                translation_key="invalid_auth",
            ) from exception
        except MetragenApiClientError as exception:
            return self._handle_failure(exception)
        # Uma conta nova ainda não tem medidores; uma que já os tinha não os perde
        # todos de uma vez.
        if not payload and self.data:
            msg = "Failed to list the meters: the portal returned no rows"
            return self._handle_failure(MetragenApiClientError(msg))

        self._first_failure_at = None
        await self._importer.async_import(payload.values(), current_year)
        return payload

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

        if isinstance(exception, MetragenApiClientSessionExpiredError):
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="no_access_after_login",
            ) from exception
        raise UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="update_failed",
            translation_placeholders={"error": str(exception)},
        ) from exception
