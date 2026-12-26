"""Classe base MetragenEntity."""

from typing import TYPE_CHECKING

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from ..const import ATTRIBUTION, DOMAIN
from ..coordinators import MetragenPortalCoordinator
from ..models import MetragenMeterKind

if TYPE_CHECKING:
    from collections.abc import Mapping

    from ..models import MetragenMeter, MetragenMeterReading

_DEVICE_CLASS_BY_KIND: Mapping[MetragenMeterKind, SensorDeviceClass] = {
    MetragenMeterKind.WATER: SensorDeviceClass.WATER,
    MetragenMeterKind.GAS: SensorDeviceClass.GAS,
}


def meter_identifier(entry_id: str, meter_key: str) -> tuple[str, str]:
    """Retorna o identificador do dispositivo de um medidor."""
    return (DOMAIN, f"{entry_id}_{meter_key}")


class MetragenEntity(CoordinatorEntity[MetragenPortalCoordinator]):
    """Entidade base vinculada a um medidor da conta do morador."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MetragenPortalCoordinator,
        meter: MetragenMeter,
    ) -> None:
        """Vincula a entidade ao medidor que ela informa."""
        super().__init__(coordinator)
        self._meter_key = meter.key
        self._meter_identity = meter

    @property
    def meter(self) -> MetragenMeter | None:
        """Retorna o medidor da última busca, ou None quando o portal o remove."""
        return self.coordinator.data.get(self._meter_key)

    @property
    def latest_reading(self) -> MetragenMeterReading | None:
        """Retorna a leitura mais recente do medidor, se houver."""
        meter = self.meter
        return None if meter is None else meter.latest

    @property
    def meter_device_class(self) -> SensorDeviceClass:
        """Retorna a device class do sensor conforme o insumo que o medidor mede."""
        return _DEVICE_CLASS_BY_KIND[self._meter_identity.kind]

    @property
    def available(self) -> bool:
        """Informa indisponível quando o portal deixa de listar o medidor."""
        return super().available and self.latest_reading is not None

    @property
    def device_info(self) -> DeviceInfo:
        """Retorna um dispositivo por medidor, nomeado pelo que ele mede."""
        meter = self._meter_identity
        return DeviceInfo(
            identifiers={
                meter_identifier(self.coordinator.config_entry.entry_id, meter.key)
            },
            manufacturer="Metragen",
            translation_key=meter.device_translation_key,
            translation_placeholders={"code": meter.code},
        )

    @property
    def extra_state_attributes(self) -> Mapping[str, str | int]:
        """Expõe a qual medidor e mês de cobrança o estado se refere."""
        latest = self.latest_reading
        if latest is None:
            return {}
        return {
            "meter_code": self._meter_identity.code,
            "year": latest.year,
            "month": latest.month,
        }
