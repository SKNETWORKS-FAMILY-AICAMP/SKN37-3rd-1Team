from typing import Any
from typing_extensions import TypedDict


class GraphState(TypedDict, total=False):
    allergen_evidence: list[dict]
    retrieval_mode: str
    question: str
    language: str
    request_type: str
    menu_name: str
    image: str
    history: list[dict]
    restrictions: list[str]
    allergies: list[str]
    dietary_preferences: list[str]
    cart: list[dict]
    note: str
    spice_preference: str
    vision_to_rag: bool
    intent: str
    query: str
    queries: list[str]
    retries: int
    documents: list[dict[str, Any]]
    context: str
    sources: list[dict]
    menu_items: list[dict]
    target_menus: list[str]
    comparison: bool
    missing_menus: list[str]
    answer: str
    status: str
    error: str
    trace: list[str]
    attempts: list[dict]
    order: dict
    warnings: list[str]
    started_at: float
    elapsed_time: float
