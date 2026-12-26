"""Plataforma de sensores do metragen."""

from typing import TYPE_CHECKING

from homeassistant.core import callback

from .monthly_consumption_sensor import MetragenMonthlyConsumptionSensor
from .monthly_cost_sensor import MetragenMonthlyCostSensor
from .reading_sensor import MetragenReadingSensor
from .yearly_consumption_sensor import MetragenYearlyConsumptionSensor

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from ..coordinators import MetragenPortalCoordinator
    from ..entities import MetragenEntity
    from ..models import MetragenConfigEntry, MetragenMeter, MetragenPayload


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: MetragenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Configura os sensores, adicionando medidores conforme o portal os lista."""
    coordinator = entry.runtime_data.coordinator
    known_meter_keys: set[str] = set()

    @callback
    def _async_add_new_meters() -> None:
        payload: MetragenPayload | None = coordinator.data
        if payload is None:
            return
        new_meters = [
            meter for key, meter in payload.items() if key not in known_meter_keys
        ]
        if not new_meters:
            return
        known_meter_keys.update(meter.key for meter in new_meters)
        async_add_entities(
            [
                entity
                for meter in new_meters
                for entity in _entities_for_meter(coordinator, meter)
            ],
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
