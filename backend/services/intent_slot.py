"""Confirmed glosses → Common Request Schema, by deterministic rules (Roadmap Step 3.1, FR-006).

- **Intent:** every sign votes for its `intent_hints`, a sign with several hints splitting its
  vote. Ties go to the hint the earliest sign lists first. No votes → `other`.
- **Duration:** only from time signs that mean a duration (DÜN → since_yesterday); YARIN or
  ZAMAN set nothing. Nothing is guessed.
- **Urgency:** the routed department's default, raised to the floor of any escalation sign
  in `cag_core_policies.json` (TEHLİKE, KAZA → critical; ACELE, HASTA → high). It stays
  advisory until staff approves it.
- **Location:** only what the citizen or staff typed. Place signs (EV, OKUL) are described,
  not turned into an address.
- **Description:** one short, plain Turkish sentence, for the confirmation screen and staff.
- **Polishing (optional, Step 4.5):** the local LLM may rewrite that sentence more naturally.
  Its answer is kept only if it still names every sign the template used, adds no number, no
  capitalised name and no question, and stays short; otherwise the template stays. Intent,
  slots, urgency and routing never come from the LLM, and an unclear request never reaches it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.catalog import SignEntry, SignRole, Urgency
from backend.schemas.request import CommonRequest, Duration
from backend.services.llm_ollama import LlmOutcome, StructuredLlm
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.text_tr import capitalize_tr, join_tr, lower_tr, numbers, words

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


def _urgency(base: Urgency, glosses: Sequence[str], escalation: Mapping[str, Urgency]) -> Urgency:
    floors = [escalation[g] for g in glosses if g in escalation]
    return max([base, *floors], key=URGENCY_ORDER.index)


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
        urgency=_urgency(
            catalog.route(catalog.intent(intent).category).default_urgency,
            glosses,
            catalog.escalation,
        ),
        source_glosses=tuple(glosses),
        missing_slots=tuple(slot for slot in required if filled.get(slot) is None),
    )


POLISH_MAX_WORDS = 18
STEM_CHARS = 4  # "kimlik" → "kiml" still matches "kimliğimi"
KEPT_ROLES = frozenset({SignRole.TOPIC, SignRole.PLACE, SignRole.TIME, SignRole.URGENCY})
POLISH_SYSTEM = (
    "Sen İstanbul Büyükşehir Belediyesi Beyaz Masa'da işitme engelli vatandaşlara yardım eden "
    "bir asistansın. Vatandaşın işaret dilindeki işaretlerinden ve kural tabanlı taslaktan, "
    "talebi anlatan TEK, kısa ve doğal bir Türkçe cümle yaz. Vatandaşın ağzından, birinci "
    'tekil şahısla yaz (örnek: "Dün cüzdanımı ve kimliğimi kaybettim."). Taslaktaki her '
    "bilgiyi koru. Taslakta olmayan hiçbir şey ekleme: yer, saat, sayı, kişi veya neden "
    "uydurma. En fazla 15 kelime kullan. Soru sorma."
)


class PolishedSentence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sentence: Annotated[str, Field(min_length=1, max_length=200)]


def _stem(word: str) -> str:
    return lower_tr(word)[:STEM_CHARS]


def _as_sentence(text: str) -> str:
    return capitalize_tr(" ".join(text.split()).rstrip(" .!")) + "."


def _keeps_meaning(sentence: str, common: CommonRequest, signs: Sequence[SignEntry]) -> bool:
    draft_words = words(common.description)
    said = words(sentence)
    kept = {
        _stem(s.label_tr)
        for s in signs
        if s.role in KEPT_ROLES and any(w.startswith(_stem(s.label_tr)) for w in draft_words)
    }
    known = {_stem(w) for w in [*draft_words, *(words(s.label_tr)[0] for s in signs)]}
    new_names = [
        w for w in sentence.split()[1:] if w[:1].isupper() and _stem(words(w)[0]) not in known
    ]
    return (
        len(sentence.split()) <= POLISH_MAX_WORDS
        and "?" not in sentence
        and all(any(w.startswith(stem) for w in said) for stem in kept)
        and numbers(sentence) <= numbers(common.description)
        and not new_names
    )


def _polish_prompt(common: CommonRequest, signs: Sequence[SignEntry], topic: str) -> str:
    labels = ", ".join(s.label_tr for s in signs)
    return f"İşaretler: {labels}\nTaslak: {common.description}\nKonu: {topic}"


def polish(
    common: CommonRequest, catalog: MunicipalCatalog, llm: StructuredLlm
) -> tuple[CommonRequest, LlmOutcome[PolishedSentence] | None]:
    """A more natural description, or the template's if the LLM fails or strays."""
    if common.intent == OTHER:
        return common, None
    signs = [s for g in common.source_glosses if (s := catalog.sign(g)) is not None]
    prompt = _polish_prompt(common, signs, catalog.intent(common.intent).label_tr)
    outcome = llm.generate(POLISH_SYSTEM, prompt, PolishedSentence)
    if outcome.value is None:
        return common, outcome
    sentence = _as_sentence(outcome.value.sentence)
    if not _keeps_meaning(sentence, common, signs):
        return common, outcome.rejected()
    return common.model_copy(update={"description": sentence}), outcome
