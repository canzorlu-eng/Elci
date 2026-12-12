"""Confirmed glosses → Common Request Schema, by deterministic rules (Roadmap Step 3.1, FR-006).

- **Intent:** every sign votes for its `intent_hints`, a sign with several hints splitting its
  vote. Ties go to the hint the earliest sign lists first. No votes → `other`.
- **Duration:** only from time signs that mean a duration (DÜN → since_yesterday); YARIN or
  ZAMAN set nothing. Nothing is guessed.
- **Urgency:** the routed department's default. TEHLİKE raises it to at least high, and ACELE
  raises it one more level. It stays advisory until staff approves it.
- **Location:** only what the citizen or staff typed. Place signs (EV, OKUL) are described,
  not turned into an address.
- **Description:** one short, plain Turkish sentence, for the confirmation screen and staff.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from backend.schemas.catalog import SignEntry, SignRole, Urgency
from backend.schemas.request import CommonRequest, Duration
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.text_tr import capitalize_tr, join_tr, lower_tr

OTHER = "other"
DURATION_BY_GLOSS: dict[str, Duration] = {
    "DUN": "since_yesterday",
    "GECMIS": "since_a_while",
    "SAAT": "for_hours",
    "DAKIKA": "for_minutes",
}
WHEN_TR: dict[Duration, str] = {
    "since_yesterday": "dün",
    "since_a_while": "bir süredir",
    "for_hours": "saatlerdir",
    "for_minutes": "birkaç dakikadır",
}
URGENCY_ORDER = (Urgency.LOW, Urgency.MEDIUM, Urgency.HIGH, Urgency.CRITICAL)
URGENCY_FLOOR = {"TEHLIKE": Urgency.HIGH}
URGENCY_BUMP = frozenset({"ACELE"})

# {when} is "dün " etc. or empty; {objects} is the supporting signs as a Turkish list.
TEMPLATES = {
    "lost_item": "{when}{objects} kayboldu.",
    "water_issue": "{when}{objects} ile ilgili su sorunu var.",
    "heating_issue": "{when}{objects} ile ilgili ısınma sorunu var.",
    "lighting_issue": "{when}{objects} arızalı.",
    "road_damage": "{when}{objects} hasarlı.",
    "danger_report": "{when}{objects} var.",
    "stray_animal": "{when}sokak hayvanı sorunu var: {objects}.",
    "park_tree": "{when}{objects} ile ilgili sorun var.",
    "health_referral": "Sağlık konusunda yardım istiyorum: {objects}.",
    "security_referral": "{when}güvenlik sorunu var: {objects}.",
    "social_support": "Sosyal destek istiyorum: {objects}.",
    "payment_tax": "Ödeme konusunda yardım istiyorum: {objects}.",
}


def _vote(signs: Sequence[SignEntry]) -> str:
    scores: dict[str, float] = defaultdict(float)
    first_seen: dict[str, tuple[int, int]] = {}
    for position, sign in enumerate(signs):
        for rank, hint in enumerate(sign.intent_hints):
            scores[hint] += 1 / len(sign.intent_hints)
            first_seen.setdefault(hint, (position, rank))
    if not scores:
        return OTHER
    return max(scores, key=lambda hint: (scores[hint], [-n for n in first_seen[hint]]))


def _duration(glosses: Sequence[str]) -> Duration | None:
    return next((DURATION_BY_GLOSS[g] for g in glosses if g in DURATION_BY_GLOSS), None)


def _urgency(base: Urgency, glosses: Sequence[str]) -> Urgency:
    level = URGENCY_ORDER.index(base)
    for gloss, floor in URGENCY_FLOOR.items():
        if gloss in glosses:
            level = max(level, URGENCY_ORDER.index(floor))
    if URGENCY_BUMP & set(glosses):
        level += 1
    return URGENCY_ORDER[min(level, len(URGENCY_ORDER) - 1)]


def _labels(signs: Sequence[SignEntry]) -> list[str]:
    return list(dict.fromkeys(lower_tr(sign.label_tr) for sign in signs))


def _describe(intent: str, signs: Sequence[SignEntry], duration: Duration | None) -> str:
    supporting = [s for s in signs if intent in s.intent_hints]
    when = f"{WHEN_TR[duration]} " if duration else ""
    sentence = capitalize_tr(
        TEMPLATES[intent].format(when=when, objects=join_tr(_labels(supporting)))
    )
    places = [s for s in signs if s.role is SignRole.PLACE]
    return f"{sentence} Yer: {join_tr(_labels(places))}." if places else sentence


def _describe_other(glosses: Sequence[str], catalog: MunicipalCatalog) -> str:
    words = [lower_tr(s.label_tr) if (s := catalog.sign(g)) else g for g in glosses]
    return f"Seçilen işaretler: {join_tr(list(dict.fromkeys(words)))}."


def extract(
    glosses: Sequence[str], catalog: MunicipalCatalog, location: str | None = None
) -> CommonRequest:
    if not glosses:
        raise ValueError("at least one confirmed gloss is needed")
    signs = [s for g in glosses if (s := catalog.sign(g)) is not None]
    intent = _vote(signs)
    duration = _duration(glosses) if intent != OTHER else None
    place = location.strip() if location and location.strip() else None
    filled = {"location": place, "duration": duration}
    required = catalog.intent(intent).required_slots
    description = (
        _describe(intent, signs, duration) if intent != OTHER else _describe_other(glosses, catalog)
    )
    return CommonRequest(
        intent=intent,
        location=place,
        duration=duration,
        description=description,
        urgency=_urgency(catalog.route(catalog.intent(intent).category).default_urgency, glosses),
        source_glosses=tuple(glosses),
        missing_slots=tuple(slot for slot in required if filled.get(slot) is None),
    )
