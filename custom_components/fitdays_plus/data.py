"""Runtime data for the Fitdays+ integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry

if TYPE_CHECKING:
    from pyfitdaysplus import Device

    from .coordinator import FitdaysPlusCoordinator
    from .foods import FoodStore


@dataclass
class FitdaysPlusData:
    """Runtime objects for a Fitdays+ config entry."""

    coordinator: FitdaysPlusCoordinator
    device: Device
    food_store: FoodStore


type FitdaysPlusConfigEntry = ConfigEntry[FitdaysPlusData]
