"""Persist custom foods in Home Assistant's .storage folder."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from pyfitdaysplus import (
    CommonFood,
    FoodReference,
    NutritionFact,
    NutritionFactType,
)

from .const import (
    ATTR_FACTS,
    ATTR_FOOD_ID,
    ATTR_FOOD_INDEX,
    DEFAULT_CUSTOM_FOOD_ID,
    DOMAIN,
    FOOD_ID_OFFSET,
    STORAGE_VERSION,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant

# Wire types from a live D6 write that actually entered food-weigh mode.
_D6_FACT_TYPES = (
    NutritionFactType.CALORIE,
    NutritionFactType.TOTAL_CALORIE,
    NutritionFactType.TOTAL_FAT,
    NutritionFactType.TOTAL_CARBOHYDRATE,
    NutritionFactType.TOTAL_FIBER,
)


def user_food_id(food_id: int) -> int:
    """Return the id shown to the user (scale offset removed)."""
    if food_id >= FOOD_ID_OFFSET:
        return max(food_id - FOOD_ID_OFFSET, 1)
    return food_id


def wire_food_id(food_id: int) -> int:
    """Return the id sent to the scale."""
    return user_food_id(food_id) + FOOD_ID_OFFSET


@dataclass
class StoredFood:
    """A custom food stored for one scale."""

    food_id: int
    food_index: int
    name: str
    weight: int
    facts: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""
        return {
            ATTR_FOOD_ID: self.food_id,
            ATTR_FOOD_INDEX: self.food_index,
            "name": self.name,
            "weight": self.weight,
            ATTR_FACTS: dict(self.facts),
        }

    def to_common_food(self) -> CommonFood:
        """Return the library payload used to start food-weigh mode."""
        return CommonFood(
            food_id=wire_food_id(self.food_id),
            name=self.name,
            weight=self.weight,
            facts=tuple(facts_for_upload(self)),
        )

    def to_nutrition_facts(self) -> list[NutritionFact]:
        """Return stored nutrition facts."""
        return [
            NutritionFact(NutritionFactType[key.upper()], value)
            for key, value in self.facts.items()
        ]

    def to_food_reference(self) -> FoodReference:
        """Return the library delete target."""
        return FoodReference(
            food_id=wire_food_id(self.food_id),
            food_index=self.food_index,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StoredFood:
        """Create a stored food from JSON."""
        facts_raw = data.get(ATTR_FACTS, {})
        facts = {
            key: float(value)
            for key, value in facts_raw.items()
            if key.upper() in NutritionFactType.__members__
        }
        return cls(
            food_id=user_food_id(int(data[ATTR_FOOD_ID])),
            food_index=int(data[ATTR_FOOD_INDEX]),
            name=str(data["name"]),
            weight=int(data["weight"]),
            facts=facts,
        )


class FoodStore:
    """Load and save custom foods for one config entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Initialize the store for a config entry."""
        self._store: Store[dict[str, Any]] = Store(
            hass,
            STORAGE_VERSION,
            f"{DOMAIN}.{entry_id}",
            atomic_writes=True,
        )
        self._foods: dict[int, StoredFood] = {}
        self._listeners: list[Callable[[], None]] = []

    @property
    def foods(self) -> list[StoredFood]:
        """Return stored foods sorted by food index."""
        return sorted(self._foods.values(), key=lambda food: food.food_index)

    async def async_load(self) -> None:
        """Load foods from ``.storage``."""
        data = await self._store.async_load()
        foods: dict[int, StoredFood] = {}
        if data is not None:
            for item in data.get("foods", []):
                food = StoredFood.from_dict(item)
                foods[food.food_id] = food
        self._foods = foods

    async def async_add(
        self,
        *,
        name: str,
        weight: int,
        facts: dict[str, float],
        food_id: int | None = None,
        food_index: int | None = None,
    ) -> StoredFood:
        """Add a custom food and persist it."""
        assigned_id = (
            user_food_id(food_id) if food_id is not None else self._next_food_id()
        )
        if assigned_id in self._foods:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="food_exists",
                translation_placeholders={"food_id": str(assigned_id)},
            )
        assigned_index = (
            food_index if food_index is not None else self._next_food_index()
        )
        food = StoredFood(
            food_id=assigned_id,
            food_index=assigned_index,
            name=name,
            weight=weight,
            facts=facts,
        )
        self._foods[food.food_id] = food
        await self._async_save()
        return food

    async def async_update(
        self,
        food: StoredFood,
        *,
        name: str | None = None,
        weight: int | None = None,
        food_index: int | None = None,
        facts: dict[str, float] | None = None,
    ) -> StoredFood:
        """Update a stored food and persist it."""
        if name is not None:
            food.name = name
        if weight is not None:
            food.weight = weight
        if food_index is not None:
            food.food_index = food_index
        if facts:
            food.facts.update(facts)
        await self._async_save()
        return food

    async def async_delete(self, food: StoredFood) -> StoredFood:
        """Remove a stored food and persist the change."""
        self._foods.pop(food.food_id, None)
        await self._async_save()
        return food

    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Register a callback for store changes; returns an unsubscribe."""
        self._listeners.append(listener)

        def unsubscribe() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return unsubscribe

    def option_label(self, food: StoredFood) -> str:
        """Return a unique select option for ``food``."""
        if sum(1 for item in self._foods.values() if item.name == food.name) == 1:
            return food.name
        return f"{food.name} ({food.food_id})"

    def option_labels(self) -> list[str]:
        """Return select options for all stored foods."""
        return [self.option_label(food) for food in self.foods]

    def get_by_option(self, option: str) -> StoredFood:
        """Return the stored food for a select option."""
        for food in self.foods:
            if self.option_label(food) == option:
                return food
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="food_not_found",
            translation_placeholders={"food_id": "", "name": option},
        )

    def get_optional(self, food_id: int) -> StoredFood | None:
        """Return a stored food by user-facing id, if present."""
        return self._foods.get(user_food_id(food_id))

    def get(self, *, food_id: int | None = None, name: str | None = None) -> StoredFood:
        """Return a stored food by id or name."""
        if (
            food_id is not None
            and (food := self._foods.get(user_food_id(food_id))) is not None
        ):
            return food
        if name is not None:
            for food in self._foods.values():
                if food.name == name:
                    return food
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="food_not_found",
            translation_placeholders={
                "food_id": "" if food_id is None else str(food_id),
                "name": name or "",
            },
        )

    def _next_food_id(self) -> int:
        """Return the next unused custom food id."""
        if not self._foods:
            return DEFAULT_CUSTOM_FOOD_ID
        return max(max(self._foods) + 1, DEFAULT_CUSTOM_FOOD_ID)

    def _next_food_index(self) -> int:
        """Return the next unused on-scale food slot."""
        if not self._foods:
            return 0
        return max(food.food_index for food in self._foods.values()) + 1

    async def _async_save(self) -> None:
        """Write foods to ``.storage``."""
        await self._store.async_save({"foods": [food.to_dict() for food in self.foods]})
        for listener in list(self._listeners):
            listener()


def facts_for_upload(food: StoredFood) -> list[NutritionFact]:
    """Return D6 facts, filling the types the scale expects."""
    facts = {fact.type: fact for fact in food.to_nutrition_facts()}
    for fact_type in _D6_FACT_TYPES:
        facts.setdefault(fact_type, NutritionFact(fact_type, 0.0))
    return list(facts.values())
