"""Fitdays+ base entity type."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

from homeassistant.const import CONF_ADDRESS, CONF_MODEL
from homeassistant.helpers.device_registry import (
    CONNECTION_BLUETOOTH,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import FitdaysPlusCoordinator

if TYPE_CHECKING:
    from homeassistant.helpers.entity import EntityDescription
    from pyfitdaysplus import Device


class FitdaysPlusEntity(CoordinatorEntity[FitdaysPlusCoordinator]):
    """Base class for Fitdays+ entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: FitdaysPlusCoordinator,
        entity_description: EntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        address = coordinator.config_entry.data[CONF_ADDRESS]
        self._attr_unique_id = f"{format_mac(address)}_{entity_description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, format_mac(address))},
            name=coordinator.device.info.ble_name,
            manufacturer="ICOMON",
            suggested_area="Kitchen",
            model=coordinator.config_entry.data.get(CONF_MODEL)
            or coordinator.device.info.model,
            connections={(CONNECTION_BLUETOOTH, address)},
        )

    @property
    @override
    def available(self) -> bool:
        """Return True if the scale is connected."""
        return super().available and self.coordinator.device.connected

    @property
    def device(self) -> Device:
        """Return the library device for this entity."""
        return self.coordinator.device
