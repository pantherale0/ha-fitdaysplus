"""Coordinator for the Fitdays+ integration."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any, override

from bleak import BleakError
from bluetooth_data_tools import monotonic_time_coarse
from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS, CONF_DEVICE_ID, CONF_MODEL
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, format_mac
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from pyfitdaysplus import Device, Event, IcomonKitchenError

from .const import (
    ATTR_FOOD_ID,
    DEFAULT_BLE_NAME,
    DOMAIN,
    EVENT_ON_DEVICE_CONFIRM,
)
from .foods import user_food_id

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pyfitdaysplus import WeightReading

    from .data import FitdaysPlusConfigEntry

_LOGGER = logging.getLogger(__name__)

# This scale stops advertising while a GATT session is up. Scanner callbacks
# can still deliver a few leftover ads after connect(); ignore those so we do
# not tear down a session we just opened.
_CONNECT_AD_GRACE_SECONDS = 10.0


class FitdaysPlusCoordinator(DataUpdateCoordinator[None]):
    """Connect when Home Assistant sees the scale advertise."""

    config_entry: FitdaysPlusConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FitdaysPlusConfigEntry) -> None:
        """Initialize the coordinator and construct the library device."""
        super().__init__(
            hass,
            _LOGGER,
            name=entry.title,
            config_entry=entry,
        )

        if bluetooth.async_scanner_count(hass, connectable=True) == 0:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key="no_bleak_scanner",
            )

        address: str = entry.data[CONF_ADDRESS].upper()
        name = entry.data.get(CONF_MODEL) or DEFAULT_BLE_NAME
        self.address = address
        self.device: Device = Device(
            address=address,
            name=name,
        )
        self._expected_connected = False
        self._connected_at: float | None = None
        self._reconnect_lock = asyncio.Lock()
        self._stack_weigh = False
        self._stacked_grams = 0.0
        self._stack_additions = 0
        self._stack_last_addition: float | None = None
        entry.async_on_unload(
            self.device.subscribe(
                [
                    Event.WEIGHT,
                    Event.BATTERY,
                    Event.FOOD,
                    Event.FOOD_WEIGH,
                ],
                self._handle_device_event,
            )
        )
        entry.async_on_unload(
            self.device.subscribe(Event.DISCONNECT, self._handle_disconnect)
        )
        entry.async_on_unload(
            self.device.subscribe(Event.ON_DEVICE_CONFIRM, self._handle_device_confirm)
        )

    def _handle_device_event(self, *_args: object) -> None:
        """Notify listeners when the scale pushes a live update."""
        self.async_update_listeners()

    def _handle_disconnect(self, *_args: object) -> None:
        """Mark entities unavailable after the scale drops the GATT link."""
        self._connected_at = None
        # Reconnect holds this lock while it closes the previous session.
        if not self._reconnect_lock.locked():
            self._clear_stack_weigh()
        self.async_update_listeners()

    def _handle_device_confirm(self, reading: WeightReading) -> None:
        """Notify listeners and fire the Home Assistant confirm event."""
        if self._stack_weigh:
            grams = float(reading.grams)
            if reading.is_negative:
                grams = -grams
            self._stacked_grams += grams
            self._stack_additions += 1
            self._stack_last_addition = grams
        self.async_update_listeners()
        if (device_id := self._async_ha_device_id()) is None:
            _LOGGER.debug(
                "Skipping confirm event; no device registry entry for %s",
                self.address,
            )
            return
        self.hass.bus.async_fire(
            EVENT_ON_DEVICE_CONFIRM,
            {CONF_DEVICE_ID: device_id, **reading_event_data(reading)},
        )

    def _async_ha_device_id(self) -> str | None:
        """Return the device registry id for this scale, if it exists."""
        mac = format_mac(self.address)
        device = dr.async_get(self.hass).async_get_device(
            identifiers={(DOMAIN, mac)},
            connections={
                (CONNECTION_BLUETOOTH, self.address),
                (CONNECTION_BLUETOOTH, mac),
            },
        )
        return None if device is None else device.id

    @property
    def stack_weigh(self) -> bool:
        """Return whether virtual stacked weigh mode is on."""
        return self._stack_weigh

    @property
    def stacked_weight_grams(self) -> float | None:
        """Return confirmed stack total in grams, or None when mode is off."""
        if not self._stack_weigh:
            return None
        return self._stacked_grams

    @property
    def stack_additions(self) -> int:
        """Return how many confirmed additions are in the current stack."""
        return self._stack_additions

    @property
    def stack_last_addition(self) -> float | None:
        """Return the last confirmed addition in grams, if any."""
        return self._stack_last_addition

    def set_stack_weigh(self, *, enabled: bool) -> None:
        """Turn stacked weigh mode on or off."""
        if enabled:
            if self._stack_weigh:
                return
            self._stack_weigh = True
            self._stacked_grams = 0.0
            self._stack_additions = 0
            self._stack_last_addition = None
        else:
            self._clear_stack_weigh()
        self.async_update_listeners()

    def _clear_stack_weigh(self) -> None:
        """Turn stacked weigh mode off and drop the running total."""
        self._stack_weigh = False
        self._stacked_grams = 0.0
        self._stack_additions = 0
        self._stack_last_addition = None

    def _session_is_fresh(self) -> bool:
        """Return True when a live session was opened recently enough to keep."""
        return bool(
            self.device.connected
            and self._connected_at is not None
            and monotonic_time_coarse() < self._connected_at + _CONNECT_AD_GRACE_SECONDS
        )

    async def async_connect(self, *, replace_session: bool = False) -> bool:
        """Connect to the scale using a fresh BLEDevice from Home Assistant."""
        _LOGGER.debug("Trying to connect %s", self.address)
        async with self._reconnect_lock:
            self._expected_connected = True
            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            if ble_device is None:
                _LOGGER.debug("No BLEDevice for %s", self.address)
                return False
            self.device.set_ble_device_and_advertisement_data(ble_device)
            if self.device.connected and (
                not replace_session or self._session_is_fresh()
            ):
                return True
            if self.device.connected:
                _LOGGER.debug(
                    "Scale %s is advertising again; closing stale session",
                    self.address,
                )
            # Unexpected disconnect only clears the Bleak client; funInfo can
            # stay set and the next handshake is then sent too early.
            await self.device.disconnect()
            self._connected_at = None
            try:
                await self.device.connect()
            except (IcomonKitchenError, BleakError, TimeoutError) as err:
                _LOGGER.warning("Could not connect to scale %s: %s", self.address, err)
                await self.device.disconnect()
                self._clear_stack_weigh()
                self.async_update_listeners()
                return False
            if not self.device.connected:
                _LOGGER.warning(
                    "Connect to scale %s returned without an open session",
                    self.address,
                )
                self._clear_stack_weigh()
                self.async_update_listeners()
                return False
            self._connected_at = monotonic_time_coarse()
            self.async_update_listeners()
            _LOGGER.debug("Connected to scale %s", self.address)
            return True

    async def async_disconnect(self) -> None:
        """Disconnect from the scale and stop reconnecting from advertisements."""
        self._expected_connected = False
        self._connected_at = None
        self._clear_stack_weigh()
        _LOGGER.debug("Disconnecting from %s", self.address)
        async with self._reconnect_lock:
            await self.device.disconnect()
        self.async_update_listeners()

    async def async_connect_if_expected(self) -> None:
        """Connect when an advertisement is seen and a session is still wanted."""
        if not self._expected_connected:
            return
        if self._session_is_fresh():
            return
        await self.async_connect(replace_session=self.device.connected)

    @override
    async def _async_update_data(self) -> None:
        """No periodic poll; the scale is advertisement-driven."""


def reading_event_data(reading: WeightReading) -> dict[str, Any]:
    """Return confirm/weight fields for Home Assistant events."""
    grams = reading.grams
    if reading.is_negative:
        grams = -grams
    return {
        ATTR_FOOD_ID: user_food_id(reading.food_id) if reading.food_id else None,
        "grams": grams,
        "unit": reading.unit.symbol,
        "stable": reading.stable,
        "tare": reading.is_tare,
    }
