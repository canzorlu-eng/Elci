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
from itertools import pairwise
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

# {objects} is the supporting signs as a Turkish list. Time and place go in front.
TEMPLATES = {
    "lost_item": "{objects} kayboldu.",
    "water_issue": "{objects} ile ilgili su sorunu var.",
    "heating_issue": "{objects} ile ilgili ısınma sorunu var.",
    "lighting_issue": "{objects} ile ilgili aydınlatma sorunu var.",
    "road_damage": "{objects} ile ilgili bir sorun var.",
    "danger_report": "{objects} var.",
    "stray_animal": "{objects} ile ilgili sokak hayvanı sorunu var.",
    "park_tree": "{objects} ile ilgili sorun var.",
    "health_referral": "{objects} konusunda sağlık yardımı istiyorum.",
    "security_referral": "{objects} ile ilgili güvenlik sorunu var.",
    "social_support": "{objects} konusunda sosyal yardıma ihtiyacım var.",
    "payment_tax": "{objects} ile ilgili ödeme konusunda yardım istiyorum.",
}
# A state is said only when the citizen signed it: KOPRU alone is "a problem", not "damaged".
OFF_GLOSSES = frozenset({"YOK", "HIC"})
BAD_GLOSSES = frozenset({"KOTU", "HATA", "YANLIS"})
STATE_TEMPLATES = {
    ("lighting_issue", "off"): "{objects} yanmıyor.",
    ("lighting_issue", "bad"): "{objects} arızalı.",
    ("road_damage", "bad"): "{objects} kötü durumda.",
}
NO_OBJECT_TEMPLATES = {"social_support": "sosyal yardıma ihtiyacım var."}
# Signs that only name the intent itself ("Sosyal yardım … : yardım") are not listed again.
INTENT_NAME_GLOSSES = {"social_support": frozenset({"YARDIM"})}
# Turkish suffixes are fixed per word, and there are three place signs: a table is safest.
PLACE_AT = {"EV": "evimde", "OKUL": "okulda", "KAPI": "kapıda"}
PLACE_FOR = {"EV": "evim için", "OKUL": "okul için", "KAPI": "kapı için"}
FOR_INTENTS = frozenset({"social_support", "payment_tax", "health_referral"})
AMBIGUOUS_RATIO = 0.5  # a runner-up with half the winner's votes is a real second reading
MAX_ALTERNATIVES = 2


def _ranked(signs: Sequence[SignEntry]) -> list[tuple[str, float]]:
    scores: dict[str, float] = defaultdict(float)
    first_seen: dict[str, tuple[int, int]] = {}
    for position, sign in enumerate(signs):
        for rank, hint in enumerate(sign.intent_hints):
            scores[hint] += 1 / len(sign.intent_hints)
            first_seen.setdefault(hint, (position, rank))
    order = sorted(scores, key=lambda hint: (-scores[hint], first_seen[hint]))
    return [(hint, scores[hint]) for hint in order]


def _vote(signs: Sequence[SignEntry]) -> str:
    ranked = _ranked(signs)
    return ranked[0][0] if ranked else OTHER


def _duration(glosses: Sequence[str]) -> Duration | None:
    return next((DURATION_BY_GLOSS[g] for g in glosses if g in DURATION_BY_GLOSS), None)


def _urgency(base: Urgency, glosses: Sequence[str], escalation: Mapping[str, Urgency]) -> Urgency:
    floors = [escalation[g] for g in glosses if g in escalation]
    return max([base, *floors], key=URGENCY_ORDER.index)


def _labels(signs: Sequence[SignEntry]) -> list[str]:
    return list(dict.fromkeys(lower_tr(sign.label_tr) for sign in signs))


def _template(intent: str, signs: Sequence[SignEntry], has_objects: bool) -> str:
    if not has_objects:
        return NO_OBJECT_TEMPLATES.get(intent, "{objects} konusunda yardım istiyorum.")
    glosses = {s.gloss for s in signs}
    states = [
        name for name, group in (("off", OFF_GLOSSES), ("bad", BAD_GLOSSES)) if glosses & group
    ]
    return next(
        (
            STATE_TEMPLATES[(intent, state)]
            for state in states
            if (intent, state) in STATE_TEMPLATES
        ),
        TEMPLATES[intent],
    )


def _place_phrase(intent: str, places: Sequence[SignEntry]) -> tuple[str, list[SignEntry]]:
    """The places said in the sentence ("evimde ") and those left for a "Yer:" note."""
    table = PLACE_FOR if intent in FOR_INTENTS else PLACE_AT
    said = [table[s.gloss] for s in places if s.gloss in table]
    unsaid = [s for s in places if s.gloss not in table]
    return (f"{join_tr(list(dict.fromkeys(said)))} " if said else ""), unsaid


def _extras(intent: str, signs: Sequence[SignEntry]) -> list[SignEntry]:
    """Topic signs the intent does not explain: shown, never silently dropped."""
    return [s for s in signs if s.role is SignRole.TOPIC and intent not in s.intent_hints]


def _describe(
    intent: str, signs: Sequence[SignEntry], duration: Duration | None, label: str
) -> str:
    skipped = INTENT_NAME_GLOSSES.get(intent, frozenset())
    supporting = [s for s in signs if intent in s.intent_hints and s.gloss not in skipped]
    objects = join_tr(_labels(supporting))
    where, unsaid = _place_phrase(intent, [s for s in signs if s.role is SignRole.PLACE])
    when = f"{WHEN_TR[duration]} " if duration else ""
    body = _template(intent, signs, bool(objects)).format(objects=objects or lower_tr(label))
    parts = [capitalize_tr(f"{when}{where}{body}")]
    if extras := _extras(intent, signs):
        parts.append(f"Ayrıca: {join_tr(_labels(extras))}.")
    if unsaid:
        parts.append(f"Yer: {join_tr(_labels(unsaid))}.")
    return " ".join(parts)


def _describe_other(glosses: Sequence[str], catalog: MunicipalCatalog) -> str:
    words = [lower_tr(s.label_tr) if (s := catalog.sign(g)) else g for g in glosses]
    return f"Seçilen işaretler: {join_tr(list(dict.fromkeys(words)))}."


def extract(
    glosses: Sequence[str],
    catalog: MunicipalCatalog,
    location: str | None = None,
    intent: str | None = None,
) -> CommonRequest:
    """The request the signs describe; `intent` is the reading the citizen picked, if any."""
    if not glosses:
        raise ValueError("at least one confirmed gloss is needed")
    if intent is not None and intent not in catalog.intents:
        raise ValueError(f"unknown intent: {intent}")
    signs = [s for g in glosses if (s := catalog.sign(g)) is not None]
    intent = intent or _vote(signs)
    duration = _duration(glosses) if intent != OTHER else None
    place = location.strip() if location and location.strip() else None
    filled = {"location": place, "duration": duration}
    required = catalog.intent(intent).required_slots
    description = (
        _describe(intent, signs, duration, catalog.intent(intent).label_tr)
        if intent != OTHER
        else _describe_other(glosses, catalog)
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


def alternatives(
    common: CommonRequest, catalog: MunicipalCatalog, chosen: bool = False
) -> tuple[tuple[str, str], ...]:
    """Other readings of the same signs, as (intent, sentence), when the vote was not clear.

    Unclear means a runner-up with at least half the winner's votes, or a topic sign the
    winner does not explain (KOPRU + PARA). A reading the citizen already picked offers none.
    """
    if chosen or common.intent == OTHER:
        return ()
    signs = [s for g in common.source_glosses if (s := catalog.sign(g)) is not None]
    ranked = _ranked(signs)
    top = dict(ranked).get(common.intent, 0.0)
    others = [(hint, score) for hint, score in ranked if hint != common.intent]
    close = bool(others) and others[0][1] >= AMBIGUOUS_RATIO * top
    if not (close or _extras(common.intent, signs)):
        return ()
    return tuple(
        (hint, _describe(hint, signs, common.duration, catalog.intent(hint).label_tr))
        for hint, _ in others[:MAX_ALTERNATIVES]
    )


POLISH_MAX_WORDS = 28  # one or two short sentences
STEM_CHARS = 4  # "kimlik" → "kiml" still matches "kimliğimi"
KEPT_ROLES = frozenset({SignRole.TOPIC, SignRole.PLACE, SignRole.URGENCY})
STATE_ROLES = frozenset({SignRole.POLARITY, SignRole.QUALITY})
# States the LLM likes to add on its own ("Köprü hasarlı"): allowed only if the draft says them.
INVENTED_STATES = ("hasar", "kırık", "kırıl", "arıza", "arızal", "bozu", "çök", "yıkı", "çatla")
# Short on purpose: Ollama re-reads the whole prompt on every call (about 18 ms a token on the
# demo CPU), and an intent label such as "Yol / altyapı hasarı" made the model say "hasar".
POLISH_SYSTEM = (
    "İBB Beyaz Masa'da işitme engelli vatandaşın işaretlerinden, onun ağzından 1-2 kısa, "
    "doğal Türkçe cümle yaz (en fazla 25 kelime). Her Konu, Yer ve Süre bilgisini kullan. "
    "İşaretlerde olmayan hiçbir şey ekleme: yer, saat, sayı, kişi, neden ya da hasar, arıza "
    "gibi bir durum. Soru sorma.\n"
    "Örnek: Konu: cüzdan, kimlik · Süre: dün · Durum: yok → Dün cüzdanımı ve kimliğimi kaybettim.\n"
    "Örnek: Konu: ışık · Yer: evimde · Durum: yok → Evimdeki ışıklar yanmıyor."
)


class PolishedSentence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sentence: Annotated[str, Field(min_length=1, max_length=240)]


def _stem(word: str) -> str:
    return lower_tr(word)[:STEM_CHARS]


def _as_sentence(text: str) -> str:
    return capitalize_tr(" ".join(text.split()).rstrip(" .!")) + "."


def _kept_stems(common: CommonRequest, signs: Sequence[SignEntry]) -> set[str]:
    """Every topic, place and urgency sign, and the duration: none may be dropped."""
    stems = {
        _stem(words(s.label_tr)[0]) for s in signs if s.role in KEPT_ROLES and words(s.label_tr)
    }
    if common.duration:
        stems.add(_stem(WHEN_TR[common.duration].split()[-1]))
    return stems


def _new_names(sentence: str, known: set[str]) -> list[str]:
    """Capitalised words that do not start a sentence and are not one of the signs."""
    tokens = sentence.split()
    return [
        word
        for previous, word in pairwise(tokens)
        if word[:1].isupper()
        and not previous.endswith((".", "!"))
        and (letters := words(word))
        and _stem(letters[0]) not in known
    ]


def _invents_state(said: Sequence[str], draft_words: Sequence[str]) -> bool:
    return any(
        any(w.startswith(state) for w in said) and not any(w.startswith(state) for w in draft_words)
        for state in INVENTED_STATES
    )


def _invents_place(said: Sequence[str], unsigned_places: Sequence[str]) -> bool:
    return any(w.startswith(place) for w in said for place in unsigned_places)


def _keeps_meaning(
    sentence: str,
    common: CommonRequest,
    signs: Sequence[SignEntry],
    unsigned_places: Sequence[str] = (),
) -> bool:
    draft_words = words(common.description)
    said = words(sentence)
    known = {_stem(w) for w in [*draft_words, *(w for s in signs for w in words(s.label_tr))]}
    return (
        len(sentence.split()) <= POLISH_MAX_WORDS
        and "?" not in sentence
        and all(any(w.startswith(stem) for w in said) for stem in _kept_stems(common, signs))
        and numbers(sentence) <= numbers(common.description)
        and not _new_names(sentence, known)
        and not _invents_state(said, draft_words)
        and not _invents_place(said, unsigned_places)
    )


def _polish_prompt(common: CommonRequest, signs: Sequence[SignEntry]) -> str:
    """The signs by meaning, so SAAT reads as "for hours", never as "the watch"."""

    def listed(roles: frozenset[SignRole]) -> str:
        return ", ".join(_labels([s for s in signs if s.role in roles]))

    places, _ = _place_phrase(common.intent, [s for s in signs if s.role is SignRole.PLACE])
    fields = [
        ("Konu", listed(frozenset({SignRole.TOPIC}))),
        ("Aciliyet", listed(frozenset({SignRole.URGENCY}))),
        ("Yer", places.strip() or listed(frozenset({SignRole.PLACE}))),
        ("Süre", WHEN_TR[common.duration] if common.duration else ""),
        ("Durum", listed(STATE_ROLES)),
    ]
    meaning = " · ".join(f"{name}: {value}" for name, value in fields if value)
    return f"İşaretler: {meaning}\nTaslak: {common.description}"


def polish(
    common: CommonRequest, catalog: MunicipalCatalog, llm: StructuredLlm
) -> tuple[CommonRequest, LlmOutcome[PolishedSentence] | None]:
    """A more natural description, or the template's if the LLM fails or strays."""
    if common.intent == OTHER:
        return common, None
    signs = [s for g in common.source_glosses if (s := catalog.sign(g)) is not None]
    prompt = _polish_prompt(common, signs)
    outcome = llm.generate(POLISH_SYSTEM, prompt, PolishedSentence)
    if outcome.value is None:
        return common, outcome
    sentence = _as_sentence(outcome.value.sentence)
    signed = {s.gloss for s in signs}
    unsigned_places = [
        _stem(s.label_tr)
        for s in catalog.vocabulary
        if s.role is SignRole.PLACE and s.gloss not in signed
    ]
    if not _keeps_meaning(sentence, common, signs, unsigned_places):
        return common, outcome.rejected()
    return common.model_copy(update={"description": sentence}), outcome
