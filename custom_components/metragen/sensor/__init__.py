"""Plataforma de sensores do metragen."""

from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr

from ..entities import meter_identifier
from .monthly_consumption_sensor import MetragenMonthlyConsumptionSensor
from .monthly_cost_sensor import MetragenMonthlyCostSensor
from .reading_sensor import MetragenReadingSensor
from .yearly_consumption_sensor import MetragenYearlyConsumptionSensor

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from ..coordinators import MetragenPortalCoordinator
    from ..entities import MetragenEntity
    from ..models import MetragenConfigEntry, MetragenMeter


PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MetragenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Configura os sensores de cada medidor, conforme o portal os lista."""
    coordinator = entry.runtime_data.coordinator
    devices = dr.async_get(hass)
    followed_keys: set[str] = set()
    last_listed_keys: frozenset[str] = frozenset()

    @callback
    def _has_device(meter_key: str) -> bool:
        identifier = meter_identifier(entry.entry_id, meter_key)
        return (
            devices.async_get_device_by_identifier(identifier, entry.entry_id)
            is not None
        )

    @callback
    def _async_add_new_meters() -> None:
        nonlocal last_listed_keys
        listed = coordinator.data
        # Um medidor que o usuário excluiu enquanto o portal não o listava perdeu os
        # sensores, e precisa deles de volta quando o portal torna a listá-lo.
        followed_keys.difference_update(
            [key for key in listed.keys() - last_listed_keys if not _has_device(key)]
        )
        last_listed_keys = frozenset(listed)
        new_keys = listed.keys() - followed_keys
        followed_keys.update(new_keys)
        async_add_entities(
            entity
            for key, meter in listed.items()
            if key in new_keys
            for entity in _entities_for_meter(coordinator, meter)
        )

    _async_add_new_meters()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_meters))


def _entities_for_meter(
    coordinator: MetragenPortalCoordinator,
    meter: MetragenMeter,
) -> tuple[MetragenEntity, ...]:
    """Retorna os sensores que todo medidor expõe."""
    return (
        MetragenReadingSensor(coordinator, meter),
        MetragenMonthlyConsumptionSensor(coordinator, meter),
        MetragenMonthlyCostSensor(coordinator, meter),
        MetragenYearlyConsumptionSensor(coordinator, meter),
    )
