"""Support for Fitdays+ BLE buttons."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from bleak import BleakError
from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.exceptions import HomeAssistantError
from pyfitdaysplus import IcomonKitchenError

from .const import DOMAIN
from .entity import FitdaysPlusEntity

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
    from pyfitdaysplus import Device

    from .data import FitdaysPlusConfigEntry

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class FitdaysPlusButtonEntityDescription(ButtonEntityDescription):
    """Description for Fitdays+ button entities."""

    press_fn: Callable[[Device], Awaitable[None]]


BUTTON_DESCRIPTIONS: tuple[FitdaysPlusButtonEntityDescription, ...] = (
    FitdaysPlusButtonEntityDescription(
        key="tare",
        translation_key="tare",
        press_fn=lambda device: device.tare(),
    ),
    FitdaysPlusButtonEntityDescription(
        key="confirm",
        translation_key="confirm",
        press_fn=lambda device: device.confirm(),
    ),
    FitdaysPlusButtonEntityDescription(
        key="stop_food_weigh",
        translation_key="stop_food_weigh",
        press_fn=lambda device: device.stop_food_weigh(),
    ),
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: FitdaysPlusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Fitdays+ buttons."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        FitdaysPlusButton(coordinator, description)
        for description in BUTTON_DESCRIPTIONS
    )


class FitdaysPlusButton(FitdaysPlusEntity, ButtonEntity):
    """A Fitdays+ button described by an entity description."""

    entity_description: FitdaysPlusButtonEntityDescription

    @override
    async def async_press(self) -> None:
        """Press the button on the scale."""
        try:
            await self.entity_description.press_fn(self.device)
        except (IcomonKitchenError, BleakError, TimeoutError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={
                    "action": self.entity_description.key,
                    "error": str(err),
                },
            ) from err
