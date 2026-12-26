"""Cliente do portal do morador Metragen."""

import asyncio
from http import HTTPStatus
from typing import TYPE_CHECKING

import aiohttp

from ..const import API_BASE_URL, LOGGER
from ..models import MetragenMeterKind, MetragenReadings
from .exceptions import (
    MetragenApiClientAuthenticationError,
    MetragenApiClientCommunicationError,
    MetragenApiClientError,
    MetragenApiClientSessionExpiredError,
)
from .parsers import parse_meters

if TYPE_CHECKING:
    from collections.abc import Mapping

REQUEST_TIMEOUT_SECONDS = 30
_LOGIN_FORM_MARKER = 'name="Senhaportal"'
_GRID_READ_FORM: Mapping[str, str] = {
    "sort": "",
    "page": "1",
    "pageSize": "1000",
    "group": "",
    "filter": "",
}


class MetragenApiClient:
    """
    Cliente do portal do morador Metragen.

    O portal é um site ASP.NET MVC autenticado por cookie, então o cliente
    precisa ter uma sessão com cookie jar próprio e se reautenticar sempre que
    o portal responder a uma requisição de grid com corpo vazio — a forma dele
    de dizer que a sessão expirou. O morador entra por
    ``Portal/AcessoAoPortal`` com o código ou e-mail cadastrado; um login
    rejeitado redireciona de volta à página de login em vez de falhar a
    requisição.
    """

    def __init__(
        self,
        username: str,
        password: str,
        session: aiohttp.ClientSession,
    ) -> None:
        """Inicializa o cliente sem se conectar."""
        self._username = username
        self._password = password
        self._session = session

    async def async_login(self) -> None:
        """Autentica no portal, levantando erro quando ele rejeita as credenciais."""
        landing_page = await self._async_post(
            "AcessoAoPortal",
            {"Morador_id": self._username, "Senhaportal": self._password},
        )
        if _LOGIN_FORM_MARKER in landing_page:
            msg = "Failed to log in: the portal rejected the credentials"
            raise MetragenApiClientAuthenticationError(msg)
        LOGGER.debug("Logged in to the Metragen portal")

    async def async_get_readings(self, year: int) -> MetragenReadings:
        """
        Busca os medidores de água e gás de um ano, fazendo login quando preciso.

        Só o formulário de login rejeita as credenciais. Um grid que continua vazio
        depois de um login aceito é um problema do portal, e não da senha.
        """
        try:
            return await self._async_fetch_readings(year)
        except MetragenApiClientSessionExpiredError:
            LOGGER.debug("Portal session missing or expired; logging in")
        await self.async_login()
        return await self._async_fetch_readings(year)

    async def _async_fetch_readings(self, year: int) -> MetragenReadings:
        """Seleciona o ano na sessão do portal e lê os dois grids de medidores."""
        await self._async_post("AreaMorador", {})
        await self._async_post("FiltroAno", {"ano": str(year)})
        water = await self._async_read_grid("LeiturasMorador_Read")
        gas = await self._async_read_grid("LeiturasMoradorGas_Read")
        return MetragenReadings(
            water=parse_meters(MetragenMeterKind.WATER, water),
            gas=parse_meters(MetragenMeterKind.GAS, gas),
        )

    async def _async_read_grid(self, endpoint: str) -> str:
        """Lê um grid Kendo, tratando corpo vazio como sessão expirada."""
        text = await self._async_post(endpoint, _GRID_READ_FORM)
        if not text.strip():
            msg = f"Failed to fetch {endpoint}: the portal session is not authenticated"
            raise MetragenApiClientSessionExpiredError(msg)
        return text

    async def _async_post(self, endpoint: str, form: Mapping[str, str]) -> str:
        """
        Envia um formulário ao portal e retorna o corpo da resposta.

        Os erros citam só o endpoint e são levantados com ``from None``: o aiohttp cita
        a URL nas mensagens dele, e um redirecionamento do login pode levar dados da
        sessão na query string.
        """
        try:
            async with (
                asyncio.timeout(REQUEST_TIMEOUT_SECONDS),
                self._session.post(
                    f"{API_BASE_URL}/Portal/{endpoint}", data=form
                ) as response,
            ):
                if response.status >= HTTPStatus.BAD_REQUEST:
                    msg = f"Failed to fetch {endpoint}: HTTP {response.status}"
                    raise MetragenApiClientCommunicationError(msg)
                return await response.text()
        except TimeoutError:
            msg = (
                f"Failed to fetch {endpoint}: no answer in {REQUEST_TIMEOUT_SECONDS} s"
            )
            raise MetragenApiClientCommunicationError(msg) from None
        except (aiohttp.ClientError, OSError) as exception:
            msg = f"Failed to fetch {endpoint}: {type(exception).__name__}"
            raise MetragenApiClientCommunicationError(msg) from None
        except ValueError:
            msg = f"Failed to fetch {endpoint}: the answer is not readable"
            raise MetragenApiClientError(msg) from None
