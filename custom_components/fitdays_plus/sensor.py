"""Support for Fitdays+ BLE sensors."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfMass

from .entity import FitdaysPlusEntity
from .foods import user_food_id

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
    from pyfitdaysplus import Device

    from .coordinator import FitdaysPlusCoordinator
    from .data import FitdaysPlusConfigEntry

PARALLEL_UPDATES = 0


def _weight_grams(device: Device) -> float | None:
    """Return signed mass in grams from the last weight notify."""
    reading = device.weight
    if reading is None:
        return None
    grams = reading.grams
    return -grams if reading.is_negative else grams


def _weight_attributes(device: Device) -> Mapping[str, Any]:
    """Return extra attributes from the last weight notify."""
    reading = device.weight
    if reading is None:
        return {}
    return {
        "stable": reading.stable,
        "tare": reading.is_tare,
        "food_id": user_food_id(reading.food_id) if reading.food_id else None,
        "display_unit": reading.unit.symbol,
        "display_value": reading.value,
    }


def _battery_percent(device: Device) -> int | None:
    """Return battery percent from the last funInfo notify."""
    battery = device.battery
    return None if battery is None else battery.percent


def _food_id(device: Device) -> int | None:
    """Return the user-facing food id from the last notify, if any."""
    reading = device.weight
    if reading is not None and reading.food_id:
        return user_food_id(reading.food_id)
    food = device.food
    if food is None or not food.foods:
        return None
    return user_food_id(food.foods[0].food_id)


@dataclass(frozen=True, kw_only=True)
class FitdaysPlusSensorEntityDescription(SensorEntityDescription):
    """Description for Fitdays+ sensor entities."""

    value_fn: Callable[[Device], float | int | None]
    extra_state_fn: Callable[[Device], Mapping[str, Any]] | None = None


SENSOR_DESCRIPTIONS: tuple[FitdaysPlusSensorEntityDescription, ...] = (
    FitdaysPlusSensorEntityDescription(
        key="weight",
        translation_key="weight",
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        suggested_display_precision=1,
        value_fn=_weight_grams,
        extra_state_fn=_weight_attributes,
    ),
    FitdaysPlusSensorEntityDescription(
        key="battery",
        translation_key="battery",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_battery_percent,
    ),
    FitdaysPlusSensorEntityDescription(
        key="food_id",
        translation_key="food_id",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_food_id,
    ),
)

STACKED_WEIGHT_DESCRIPTION = SensorEntityDescription(
    key="stacked_weight",
    translation_key="stacked_weight",
    device_class=SensorDeviceClass.WEIGHT,
    state_class=SensorStateClass.MEASUREMENT,
    native_unit_of_measurement=UnitOfMass.GRAMS,
    suggested_display_precision=1,
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: FitdaysPlusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Fitdays+ sensors."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            FitdaysPlusSensor(coordinator, description)
            for description in SENSOR_DESCRIPTIONS
        ]
        + [FitdaysPlusStackedWeightSensor(coordinator)]
    )


class FitdaysPlusSensor(FitdaysPlusEntity, SensorEntity):
    """A Fitdays+ sensor described by an entity description."""

    entity_description: FitdaysPlusSensorEntityDescription

    @property
    @override
    def native_value(self) -> float | int | None:
        """Return the state of the sensor."""
        return self.entity_description.value_fn(self.device)

    @property
    @override
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Return extra attributes from the description, if any."""
        extra_state_fn = self.entity_description.extra_state_fn
        if extra_state_fn is None:
            return None
        return extra_state_fn(self.device)


class FitdaysPlusStackedWeightSensor(FitdaysPlusEntity, SensorEntity):
    """Confirmed ingredient total while stacked weigh mode is on."""

    entity_description = STACKED_WEIGHT_DESCRIPTION

    def __init__(self, coordinator: FitdaysPlusCoordinator) -> None:
        """Initialize the stacked weight sensor."""
        super().__init__(coordinator, STACKED_WEIGHT_DESCRIPTION)

    @property
    @override
    def native_value(self) -> float | None:
        """Return the stacked total, or None when mode is off."""
        return self.coordinator.stacked_weight_grams

    @property
    @override
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Return addition count and last confirmed amount while mode is on."""
        if not self.coordinator.stack_weigh:
            return None
        return {
            "additions": self.coordinator.stack_additions,
            "last_addition": self.coordinator.stack_last_addition,
        }
