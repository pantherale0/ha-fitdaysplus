"""Fitdays+ service actions for custom foods."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol
from bleak import BleakError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID, ATTR_NAME
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from pyfitdaysplus import IcomonKitchenError, NutritionFactType

from .const import (
    ATTR_FOOD_ID,
    ATTR_FOOD_INDEX,
    ATTR_WEIGHT,
    DEFAULT_FOOD_WEIGHT,
    DOMAIN,
    SERVICE_ADD_FOOD,
    SERVICE_DELETE_FOOD,
    SERVICE_GET_FOODS,
    SERVICE_START_FOOD_WEIGH,
    SERVICE_STOP_FOOD_WEIGH,
    SERVICE_UPDATE_FOOD,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from .data import FitdaysPlusConfigEntry

NUTRITION_KEYS = tuple(fact.name.lower() for fact in NutritionFactType)

NUTRITION_SCHEMA = {vol.Optional(key): vol.Coerce(float) for key in NUTRITION_KEYS}

DEVICE_SCHEMA = {vol.Required(ATTR_DEVICE_ID): cv.string}

ADD_FOOD_SCHEMA = vol.Schema(
    {
        **DEVICE_SCHEMA,
        vol.Required(ATTR_NAME): cv.string,
        vol.Optional(ATTR_FOOD_ID): cv.positive_int,
        vol.Optional(ATTR_FOOD_INDEX): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=255)
        ),
        vol.Optional(ATTR_WEIGHT, default=DEFAULT_FOOD_WEIGHT): cv.positive_int,
        **NUTRITION_SCHEMA,
    }
)

LOOKUP_FOOD_SCHEMA = vol.All(
    vol.Schema(
        {
            **DEVICE_SCHEMA,
            vol.Optional(ATTR_FOOD_ID): cv.positive_int,
            vol.Optional(ATTR_NAME): cv.string,
        }
    ),
    cv.has_at_least_one_key(ATTR_FOOD_ID, ATTR_NAME),
)

UPDATE_FOOD_SCHEMA = vol.All(
    vol.Schema(
        {
            **DEVICE_SCHEMA,
            vol.Optional(ATTR_FOOD_ID): cv.positive_int,
            vol.Optional(ATTR_NAME): cv.string,
            vol.Optional(ATTR_FOOD_INDEX): vol.All(
                vol.Coerce(int), vol.Range(min=0, max=255)
            ),
            vol.Optional(ATTR_WEIGHT): cv.positive_int,
            **NUTRITION_SCHEMA,
        }
    ),
    cv.has_at_least_one_key(ATTR_FOOD_ID, ATTR_NAME),
)

DEVICE_ONLY_SCHEMA = vol.Schema(DEVICE_SCHEMA)


def _facts_from_data(data: dict[str, Any]) -> dict[str, float]:
    """Extract nutrition facts from a service call."""
    nested = data.get("nutrition")
    source = nested if isinstance(nested, dict) else data
    return {key: float(source[key]) for key in NUTRITION_KEYS if key in source}


def _get_entry(hass: HomeAssistant, device_id: str) -> FitdaysPlusConfigEntry:
    """Return the loaded Fitdays+ entry for a device registry id."""
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_device",
        )
    for entry_id in device.config_entries:
        entry = hass.config_entries.async_get_entry(entry_id)
        if (
            entry is not None
            and entry.domain == DOMAIN
            and entry.state is ConfigEntryState.LOADED
        ):
            return entry
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="invalid_device",
    )


async def _async_device_command(action: str, coro: Awaitable[None]) -> None:
    """Run a library command and wrap BLE failures."""
    try:
        await coro
    except (IcomonKitchenError, BleakError, TimeoutError) as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="action_failed",
            translation_placeholders={"action": action, "error": str(err)},
        ) from err


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register Fitdays+ service actions."""

    async def async_add_food(call: ServiceCall) -> ServiceResponse:
        """Add a custom food to local storage."""
        entry = _get_entry(call.hass, call.data[ATTR_DEVICE_ID])
        food = await entry.runtime_data.food_store.async_add(
            name=call.data[ATTR_NAME],
            weight=call.data[ATTR_WEIGHT],
            facts=_facts_from_data(call.data),
            food_id=call.data.get(ATTR_FOOD_ID),
            food_index=call.data.get(ATTR_FOOD_INDEX),
        )
        return {"food": food.to_dict()}

    async def async_update_food(call: ServiceCall) -> ServiceResponse:
        """Edit a stored custom food."""
        entry = _get_entry(call.hass, call.data[ATTR_DEVICE_ID])
        food = entry.runtime_data.food_store.get(
            food_id=call.data.get(ATTR_FOOD_ID),
            name=call.data.get(ATTR_NAME) if ATTR_FOOD_ID not in call.data else None,
        )
        food = await entry.runtime_data.food_store.async_update(
            food,
            name=call.data.get(ATTR_NAME) if ATTR_FOOD_ID in call.data else None,
            weight=call.data.get(ATTR_WEIGHT),
            food_index=call.data.get(ATTR_FOOD_INDEX),
            facts=_facts_from_data(call.data) or None,
        )
        return {"food": food.to_dict()}

    async def async_delete_food(call: ServiceCall) -> ServiceResponse:
        """Delete a custom food from storage and the scale when connected."""
        entry = _get_entry(call.hass, call.data[ATTR_DEVICE_ID])
        food = entry.runtime_data.food_store.get(
            food_id=call.data.get(ATTR_FOOD_ID),
            name=call.data.get(ATTR_NAME),
        )
        await entry.runtime_data.food_store.async_delete(food)
        device = entry.runtime_data.device
        if device.connected:
            await _async_device_command(
                SERVICE_DELETE_FOOD,
                device.delete_common_foods([food.to_food_reference()]),
            )
        return {"food": food.to_dict()}

    async def async_start_food_weigh(call: ServiceCall) -> ServiceResponse:
        """Arm the scale with a stored food (D6 session)."""
        entry = _get_entry(call.hass, call.data[ATTR_DEVICE_ID])
        food = entry.runtime_data.food_store.get(
            food_id=call.data.get(ATTR_FOOD_ID),
            name=call.data.get(ATTR_NAME),
        )
        device = entry.runtime_data.device
        if not device.connected:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_not_connected",
            )
        await _async_device_command(
            SERVICE_START_FOOD_WEIGH,
            device.start_food_weigh(food.to_common_food()),
        )
        return {"food": food.to_dict()}

    async def async_stop_food_weigh(call: ServiceCall) -> ServiceResponse:
        """Leave food-weigh mode on the scale."""
        entry = _get_entry(call.hass, call.data[ATTR_DEVICE_ID])
        device = entry.runtime_data.device
        if not device.connected:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_not_connected",
            )
        await _async_device_command(
            SERVICE_STOP_FOOD_WEIGH,
            device.stop_food_weigh(),
        )
        return {}

    async def async_get_foods(call: ServiceCall) -> ServiceResponse:
        """Return custom foods stored for the targeted scale."""
        entry = _get_entry(call.hass, call.data[ATTR_DEVICE_ID])
        return {
            "foods": [food.to_dict() for food in entry.runtime_data.food_store.foods]
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_ADD_FOOD,
        async_add_food,
        schema=ADD_FOOD_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_UPDATE_FOOD,
        async_update_food,
        schema=UPDATE_FOOD_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_DELETE_FOOD,
        async_delete_food,
        schema=LOOKUP_FOOD_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_START_FOOD_WEIGH,
        async_start_food_weigh,
        schema=LOOKUP_FOOD_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_STOP_FOOD_WEIGH,
        async_stop_food_weigh,
        schema=DEVICE_ONLY_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_FOODS,
        async_get_foods,
        schema=DEVICE_ONLY_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
