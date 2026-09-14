"""Constants for Fitdays+."""

from typing import Final

DOMAIN: Final = "fitdays_plus"
SERVICE_UUID: Final = "0000ffb0-0000-1000-8000-00805f9b34fb"
DEFAULT_BLE_NAME: Final = "MY_SCALE"

STORAGE_VERSION: Final = 1
STORAGE_KEY: Final = DOMAIN

ATTR_FOOD_ID: Final = "food_id"
ATTR_FOOD_INDEX: Final = "food_index"
ATTR_WEIGHT: Final = "weight"
ATTR_FACTS: Final = "facts"

DEFAULT_FOOD_WEIGHT: Final = 100
DEFAULT_CUSTOM_FOOD_ID: Final = 1
# Added to user-facing food ids (1, 2, …) on the wire so they miss the catalog.
FOOD_ID_OFFSET: Final = 1_000_000

SERVICE_ADD_FOOD: Final = "add_food"
SERVICE_UPDATE_FOOD: Final = "update_food"
SERVICE_DELETE_FOOD: Final = "delete_food"
SERVICE_START_FOOD_WEIGH: Final = "start_food_weigh"
SERVICE_STOP_FOOD_WEIGH: Final = "stop_food_weigh"
SERVICE_GET_FOODS: Final = "get_foods"

EVENT_ON_DEVICE_CONFIRM: Final = f"{DOMAIN}_on_device_confirm"
EVENT_TYPE_ON_DEVICE_CONFIRM: Final = "on_device_confirm"
