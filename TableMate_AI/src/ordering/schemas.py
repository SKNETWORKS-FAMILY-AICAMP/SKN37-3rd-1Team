from typing import Annotated, Literal

from pydantic import ConfigDict, Field

from .common import Language, Meta, Model, Note, ShortText

Allergen = Literal["Peanuts", "Milk", "Eggs", "Soy", "Wheat", "Shellfish", "Fish", "Tree Nuts", "Sesame"]
Diet = Literal["Vegetarian", "Vegan", "No Pork", "No Beef", "Halal Preference"]
Spice = Literal["default", "not_spicy", "less_spicy"]


class OrderItem(Model):
    menu_name_ko: ShortText
    quantity: Annotated[int, Field(strict=True, ge=1, le=99)]
    translated_name: ShortText | None = None
    note: Note = ""


class OrderRequest(Model):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "items": [{"menu_name_ko": "비빔밥", "quantity": 2, "note": "sauce on the side"}],
                    "language": "en",
                    "allergies": ["Peanuts"],
                    "spice_preference": "less_spicy",
                }
            ]
        }
    )
    items: list[OrderItem] = Field(min_length=1, max_length=50)
    language: Language = "en"
    allergies: list[Allergen] = Field(default_factory=list, max_length=9)
    dietary_preferences: list[Diet] = Field(default_factory=list, max_length=5)
    spice_preference: Spice = "default"
    note: Note = ""


class OrderResponse(Model):
    korean_text: str
    translated_text: str
    language: Language
    untranslated_requests: list[str] = Field(default_factory=list)
    translation_complete: bool
    safety_notice: str
    meta: Meta
