"""Support for Fitdays+ events."""

from __future__ import annotations

from typing import TYPE_CHECKING, override

from homeassistant.components.event import EventEntity, EventEntityDescription
from homeassistant.core import callback
from pyfitdaysplus import Event

from .const import EVENT_TYPE_ON_DEVICE_CONFIRM
from .coordinator import reading_event_data
from .entity import FitdaysPlusEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
    from pyfitdaysplus import WeightReading

    from .data import FitdaysPlusConfigEntry

PARALLEL_UPDATES = 0

EVENT_DESCRIPTIONS: tuple[EventEntityDescription, ...] = (
    EventEntityDescription(
        key=EVENT_TYPE_ON_DEVICE_CONFIRM,
        translation_key=EVENT_TYPE_ON_DEVICE_CONFIRM,
        event_types=[EVENT_TYPE_ON_DEVICE_CONFIRM],
    ),
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: FitdaysPlusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Fitdays+ event entities."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        FitdaysPlusEvent(coordinator, description) for description in EVENT_DESCRIPTIONS
    )


class FitdaysPlusEvent(EventEntity, FitdaysPlusEntity):
    """A Fitdays+ event described by an entity description."""

    entity_description: EventEntityDescription

    @property
    @override
    def available(self) -> bool:
        """Return True so device triggers can attach before the scale connects."""
        return True

    @override
    async def async_added_to_hass(self) -> None:
        """Subscribe to on-device confirm from the scale."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.device.subscribe(Event.ON_DEVICE_CONFIRM, self._handle_confirm)
        )

    @callback
    def _handle_confirm(self, reading: WeightReading) -> None:
        """Record a front-panel confirm as an event entity update."""
        self._trigger_event(
            EVENT_TYPE_ON_DEVICE_CONFIRM,
            reading_event_data(reading),
        )
        self.async_write_ha_state()
