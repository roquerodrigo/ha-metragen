"""Suporte a diagnóstico do metragen."""

from dataclasses import asdict
from typing import TYPE_CHECKING, cast

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .models import JsonObject, MetragenConfigEntry, MetragenDiagnosticsPayload

# O código do medidor identifica a unidade.
TO_REDACT: frozenset[str] = frozenset({CONF_PASSWORD, CONF_USERNAME, "code", "slug"})


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001 -- parte da assinatura que o Home Assistant chama
    entry: MetragenConfigEntry,
) -> MetragenDiagnosticsPayload:
    """
    Retorna o diagnóstico sem o título da entry, que é o login.

    Ele também é pedido quando o setup falhou, e o runtime_data só existe numa entry
    carregada.
    """
    diagnostics: MetragenDiagnosticsPayload = {
        "entry": {
            "version": entry.version,
            "domain": entry.domain,
            "data": async_redact_data(entry.data, TO_REDACT),
            "options": async_redact_data(entry.options, TO_REDACT),
        },
        "coordinator_data": None,
    }
    if entry.state is ConfigEntryState.LOADED:
        # Os medidores são indexados pelo código, e a redação só apaga valores.
        diagnostics["coordinator_data"] = {
            f"meter_{index}": cast(
                "JsonObject", async_redact_data(asdict(meter), TO_REDACT)
            )
            for index, meter in enumerate(
                entry.runtime_data.coordinator.data.values(), start=1
            )
        }
    return diagnostics
