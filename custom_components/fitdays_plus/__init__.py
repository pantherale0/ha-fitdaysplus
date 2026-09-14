"""The Fitdays+ integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth.match import ADDRESS, BluetoothCallbackMatcher
from homeassistant.const import CONF_ADDRESS, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from .coordinator import FitdaysPlusCoordinator
from .data import FitdaysPlusConfigEntry, FitdaysPlusData
from .foods import FoodStore
from .services import async_setup_services

if TYPE_CHECKING:
    from homeassistant.core import Event
    from homeassistant.helpers.typing import ConfigType

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.BUTTON,
    Platform.EVENT,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup(hass: HomeAssistant, _config: ConfigType) -> bool:
    """Register service actions when Home Assistant loads the integration."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FitdaysPlusConfigEntry) -> bool:
    """Set up a Fitdays+ device from a config entry."""
    address: str = entry.data[CONF_ADDRESS].upper()

    coordinator = FitdaysPlusCoordinator(hass, entry)
    food_store = FoodStore(hass, entry.entry_id)
    await food_store.async_load()
    entry.runtime_data = FitdaysPlusData(
        coordinator=coordinator,
        device=coordinator.device,
        food_store=food_store,
    )

    # The scale is often powered off; still mark the session as wanted so the
    # Bluetooth callback can connect when it next advertises.
    await coordinator.async_connect()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def _async_bluetooth_callback(
        _service_info: bluetooth.BluetoothServiceInfoBleak,
        _change: bluetooth.BluetoothChange,
    ) -> None:
        """Reconnect from a new advertisement with a fresh BLEDevice."""
        _LOGGER.debug("Bluetooth callback triggered")
        hass.async_create_task(coordinator.async_connect_if_expected())

    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            _async_bluetooth_callback,
            BluetoothCallbackMatcher({ADDRESS: address}),
            bluetooth.BluetoothScanningMode.ACTIVE,
        )
    )

    async def _async_stop(_event: Event) -> None:
        """Close the connection."""
        await coordinator.async_disconnect()

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_stop)
    )
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: FitdaysPlusConfigEntry
) -> bool:
    """Unload a Fitdays+ device config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        coordinator = entry.runtime_data.coordinator
        await coordinator.async_shutdown()
        await coordinator.async_disconnect()
        bluetooth.async_rediscover_address(hass, coordinator.address)
    return unload_ok
