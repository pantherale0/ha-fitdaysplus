"""Support for Fitdays+ BLE selects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from bleak import BleakError
from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from pyfitdaysplus import IcomonKitchenError, Unit

from .const import DOMAIN
from .entity import FitdaysPlusEntity

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
    from pyfitdaysplus import Device

    from .coordinator import FitdaysPlusCoordinator
    from .data import FitdaysPlusConfigEntry
    from .foods import FoodStore

PARALLEL_UPDATES = 0

UNIT_OPTIONS = [unit.name.lower() for unit in Unit]


def _current_unit(device: Device) -> str | None:
    """Return the scale's current unit as a select option."""
    reading = device.weight
    if reading is None:
        return None
    return reading.unit.name.lower()


async def _set_unit(device: Device, option: str) -> None:
    """Change the scale display/weighing unit."""
    await device.set_unit(Unit[option.upper()])


@dataclass(frozen=True, kw_only=True)
class FitdaysPlusSelectEntityDescription(SelectEntityDescription):
    """Description for Fitdays+ select entities."""

    current_option_fn: Callable[[Device], str | None]
    select_option_fn: Callable[[Device, str], Awaitable[None]]


SELECT_DESCRIPTIONS: tuple[FitdaysPlusSelectEntityDescription, ...] = (
    FitdaysPlusSelectEntityDescription(
        key="unit",
        translation_key="unit",
        entity_category=EntityCategory.CONFIG,
        options=UNIT_OPTIONS,
        current_option_fn=_current_unit,
        select_option_fn=_set_unit,
    ),
)

FOOD_SELECT_DESCRIPTION = SelectEntityDescription(
    key="food",
    translation_key="food",
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: FitdaysPlusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Fitdays+ selects."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            FitdaysPlusSelect(coordinator, description)
            for description in SELECT_DESCRIPTIONS
        ]
        + [FitdaysPlusFoodSelect(coordinator, entry.runtime_data.food_store)]
    )


class FitdaysPlusSelect(FitdaysPlusEntity, SelectEntity):
    """A Fitdays+ select described by an entity description."""

    entity_description: FitdaysPlusSelectEntityDescription

    @property
    @override
    def current_option(self) -> str | None:
        """Return the currently selected option."""
        return self.entity_description.current_option_fn(self.device)

    @override
    async def async_select_option(self, option: str) -> None:
        """Change the selected option on the scale."""
        try:
            await self.entity_description.select_option_fn(self.device, option)
        except (IcomonKitchenError, BleakError, TimeoutError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={
                    "action": self.entity_description.key,
                    "error": str(err),
                },
            ) from err


class FitdaysPlusFoodSelect(FitdaysPlusEntity, SelectEntity):
    """Select a stored food to start food-weigh mode."""

    entity_description = FOOD_SELECT_DESCRIPTION

    def __init__(
        self, coordinator: FitdaysPlusCoordinator, food_store: FoodStore
    ) -> None:
        """Initialize the food select."""
        super().__init__(coordinator, FOOD_SELECT_DESCRIPTION)
        self._food_store = food_store

    @override
    async def async_added_to_hass(self) -> None:
        """Refresh options when the food store changes."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._food_store.async_add_listener(self._handle_store_update)
        )

    @callback
    def _handle_store_update(self) -> None:
        """Write state when stored foods change."""
        self.async_write_ha_state()

    @property
    @override
    def options(self) -> list[str]:
        """Return stored food names."""
        return self._food_store.option_labels()

    @property
    @override
    def current_option(self) -> str | None:
        """Return the food currently in food-weigh mode, if it is still stored."""
        armed = self.device.food_weigh
        if armed is None:
            return None
        food = self._food_store.get_optional(armed.food_id)
        if food is None:
            return None
        return self._food_store.option_label(food)

    @override
    async def async_select_option(self, option: str) -> None:
        """Start a food-weigh session with the selected stored food."""
        if not self.device.connected:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_not_connected",
            )
        food = self._food_store.get_by_option(option)
        try:
            await self.device.start_food_weigh(food.to_common_food())
        except (IcomonKitchenError, BleakError, TimeoutError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="action_failed",
                translation_placeholders={
                    "action": "start_food_weigh",
                    "error": str(err),
                },
            ) from err
        self.async_write_ha_state()
