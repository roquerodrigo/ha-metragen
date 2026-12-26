"""Config flow do metragen."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import probatio
from homeassistant import config_entries
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.util import slugify

from .api import MetragenApiClient
from .const import DOMAIN, LOGGER
from .exceptions import (
    MetragenApiClientAuthenticationError,
    MetragenApiClientCommunicationError,
    MetragenApiClientError,
)
from .options_flow import MetragenOptionsFlow

if TYPE_CHECKING:
    from collections.abc import Mapping

    from .data import MetragenConfigData, MetragenConfigEntry


def _credentials_schema(default_username: str | None = None) -> probatio.Schema:
    """Monta o schema de usuário e senha, opcionalmente já preenchido."""
    return probatio.Schema(
        {
            probatio.Required(
                CONF_USERNAME,
                default=default_username
                if default_username is not None
                else probatio.UNDEFINED,
            ): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT),
            ),
            probatio.Required(CONF_PASSWORD): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD),
            ),
        },
    )


class MetragenFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow do Metragen."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: MetragenConfigEntry,  # noqa: ARG004
    ) -> MetragenOptionsFlow:
        """Retorna o handler do options flow."""
        return MetragenOptionsFlow()

    # O parâmetro restrito a ``MetragenConfigData`` é intencional — a classe
    # base do HA declara ``dict[str, Any] | None`` aqui, e trocamos a
    # conformidade estrita com LSP por uma tipagem mais forte do nosso schema.
    async def async_step_user(  # type: ignore[override]
        self,
        user_input: MetragenConfigData | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Trata o passo inicial."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await self._validate(user_input)
            if not errors:
                await self.async_set_unique_id(slugify(user_input["username"]))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input["username"],
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_credentials_schema(
                default_username=user_input["username"] if user_input else None,
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, str],  # noqa: ARG002
    ) -> config_entries.ConfigFlowResult:
        """Dispara a reautenticação quando a API rejeita as credenciais salvas."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: MetragenConfigData | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Pede novas credenciais ao usuário e atualiza a entry."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        existing = cast("MetragenConfigData", entry.data)

        if user_input is not None:
            errors = await self._validate(user_input)
            if not errors:
                await self.async_set_unique_id(slugify(user_input["username"]))
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates=dict(user_input),
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=_credentials_schema(
                default_username=existing.get("username"),
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self,
        user_input: MetragenConfigData | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Permite editar as credenciais de uma entry existente."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        existing = cast("MetragenConfigData", entry.data)

        if user_input is not None:
            errors = await self._validate(user_input)
            if not errors:
                await self.async_set_unique_id(slugify(user_input["username"]))
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates=dict(user_input),
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_credentials_schema(
                default_username=existing.get("username"),
            ),
            errors=errors,
        )

    async def _validate(
        self,
        user_input: MetragenConfigData,
    ) -> dict[str, str]:
        """Testa as credenciais e retorna um dict de erros (vazio no sucesso)."""
        try:
            await self._test_credentials(
                username=user_input["username"],
                password=user_input["password"],
            )
        except MetragenApiClientAuthenticationError as exception:
            LOGGER.warning("Failed to authenticate: %s", exception)
            return {"base": "auth"}
        except MetragenApiClientCommunicationError as exception:
            LOGGER.error("Failed to connect to the API: %s", exception)
            return {"base": "connection"}
        except MetragenApiClientError:
            LOGGER.exception("Failed to validate credentials")
            return {"base": "unknown"}
        return {}

    async def _test_credentials(self, username: str, password: str) -> None:
        """Valida as credenciais na API."""
        session = async_create_clientsession(self.hass)
        try:
            await MetragenApiClient(
                username=username,
                password=password,
                session=session,
            ).async_login()
        finally:
            await session.close()
