"""Support for Fitdays+ switches."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, override

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .entity import FitdaysPlusEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .coordinator import FitdaysPlusCoordinator
    from .data import FitdaysPlusConfigEntry

PARALLEL_UPDATES = 0

STACK_WEIGH_DESCRIPTION = SwitchEntityDescription(
    key="stack_weigh",
    translation_key="stack_weigh",
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: FitdaysPlusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Fitdays+ switches."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities([FitdaysPlusStackWeighSwitch(coordinator)])


class FitdaysPlusStackWeighSwitch(FitdaysPlusEntity, SwitchEntity):
    """Turn virtual stacked weigh mode on or off."""

    entity_description = STACK_WEIGH_DESCRIPTION

    def __init__(self, coordinator: FitdaysPlusCoordinator) -> None:
        """Initialize the stack weigh switch."""
        super().__init__(coordinator, STACK_WEIGH_DESCRIPTION)

    @property
    @override
    def is_on(self) -> bool:
        """Return True when stacked weigh mode is on."""
        return self.coordinator.stack_weigh

    @override
    async def async_turn_on(self, **_kwargs: Any) -> None:
        """Start a stacked weigh session."""
        if not self.device.connected:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_not_connected",
            )
        self.coordinator.set_stack_weigh(enabled=True)

    @override
    async def async_turn_off(self, **_kwargs: Any) -> None:
        """Stop stacked weigh mode and clear the running total."""
        self.coordinator.set_stack_weigh(enabled=False)
