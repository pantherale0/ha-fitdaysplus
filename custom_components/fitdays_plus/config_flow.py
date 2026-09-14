"""Config flow for the Fitdays+ Bluetooth integration."""

from __future__ import annotations

import dataclasses
import logging
from typing import Any, override

import voluptuous as vol
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS, CONF_MODEL

from .const import DEFAULT_BLE_NAME, DOMAIN, SERVICE_UUID

_LOGGER = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True)
class Discovery:
    """A discovered Fitdays+ Bluetooth device."""

    title: str
    discovery_info: BluetoothServiceInfoBleak


def title(discovery_info: BluetoothServiceInfoBleak) -> str:
    """Return a unique title for the discovered device."""
    name = discovery_info.name or DEFAULT_BLE_NAME
    return f"{name} {discovery_info.address}"


def is_supported(discovery_info: BluetoothServiceInfoBleak) -> bool:
    """Return whether discovery looks like a Fitdays+ kitchen scale."""
    return (
        discovery_info.name == DEFAULT_BLE_NAME
        or SERVICE_UUID in discovery_info.service_uuids
    )


class FitdaysPlusConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle Fitdays+ Bluetooth discovery."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovered_devices: dict[str, Discovery] = {}

    @override
    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle Bluetooth discovery."""
        _LOGGER.debug("Discovered BT device: %s", discovery_info)
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        if not is_supported(discovery_info):
            return self.async_abort(reason="not_supported")

        self.context["title_placeholders"] = {"name": title(discovery_info)}
        self._discovered_devices[discovery_info.address] = Discovery(
            title(discovery_info), discovery_info
        )
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the discovered device."""
        unique_id = self.unique_id
        if unique_id is None:
            return self.async_abort(reason="no_devices_found")

        if user_input is not None:
            self._abort_if_unique_id_configured()
            discovery = self._discovered_devices[unique_id]
            return self.async_create_entry(
                title=discovery.title,
                data={
                    CONF_ADDRESS: discovery.discovery_info.address,
                    CONF_MODEL: discovery.discovery_info.name,
                },
            )

        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={
                "name": title(self._discovered_devices[unique_id].discovery_info)
            },
        )

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the user step to pick a discovered device."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            discovery = self._discovered_devices[address]
            return self.async_create_entry(
                title=discovery.title,
                data={
                    CONF_ADDRESS: address,
                    CONF_MODEL: discovery.discovery_info.name,
                },
            )

        current_addresses = self._async_current_ids(include_ignore=False)
        for discovery_info in async_discovered_service_info(self.hass):
            address = discovery_info.address
            if address in current_addresses or address in self._discovered_devices:
                continue
            if not is_supported(discovery_info):
                continue
            self._discovered_devices[address] = Discovery(
                title(discovery_info), discovery_info
            )

        if not self._discovered_devices:
            return self.async_abort(reason="no_devices_found")

        titles = {
            address: discovery.title
            for address, discovery in self._discovered_devices.items()
        }
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(titles)}),
        )
