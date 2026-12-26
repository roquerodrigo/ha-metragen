"""Dados de execução guardados na config entry."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

    from ..coordinators import MetragenPortalCoordinator


@dataclass(frozen=True, slots=True)
class MetragenData:
    """O que uma entry carregada do Metragen guarda."""

    coordinator: MetragenPortalCoordinator


type MetragenConfigEntry = ConfigEntry[MetragenData]
