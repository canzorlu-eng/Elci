"""Validated shapes of the municipal data files in data/ (Roadmap D7, D16)."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

AUTSL_CLASS_COUNT = 226

GlossId = Annotated[str, Field(pattern=r"^[A-Z_]+$")]
Key = Annotated[str, Field(pattern=r"^[a-z_]+$")]


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SignRole(StrEnum):
    TOPIC = "topic"
    PLACE = "place"
    TIME = "time"
    POLARITY = "polarity"
    QUALITY = "quality"
    URGENCY = "urgency"
    ANSWER = "answer"
    QUESTION = "question"


class Urgency(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class SignEntry(Frozen):
    gloss: GlossId
    autsl_class_id: Annotated[int, Field(ge=0, lt=AUTSL_CLASS_COUNT)]
    label_tr: Annotated[str, Field(min_length=1)]
    label_en: Annotated[str, Field(min_length=1)]
    role: SignRole
    icon: Key
    intent_hints: tuple[Key, ...] = ()


class IntentEntry(Frozen):
    label_tr: Annotated[str, Field(min_length=1)]
    category: Key
    required_slots: tuple[Key, ...] = ()


class RouteEntry(Frozen):
    department: Annotated[str, Field(min_length=1)]
    default_urgency: Urgency


class VocabularyFile(Frozen):
    meta: dict[str, str]
    signs: tuple[SignEntry, ...]


class IntentsFile(Frozen):
    meta: dict[str, str]
    intents: dict[Key, IntentEntry]


class RoutingFile(Frozen):
    meta: dict[str, str]
    routes: dict[Key, RouteEntry]


class PolicyCategory(Frozen):
    mandatory_fields: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


class PoliciesFile(Frozen):
    """Static Beyaz Masa rules kept in memory for the CAG layer (ARCHITECTURE §5)."""

    meta: dict[str, str]
    global_rules: tuple[str, ...] = Field(alias="global")
    escalation_keywords: dict[Urgency, tuple[GlossId, ...]]
    categories: dict[Key, PolicyCategory]
