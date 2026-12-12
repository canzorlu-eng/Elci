"""Build data/vocab_autsl226.json: the 49 İBB signs plus the other 177 AUTSL classes.

The İBB entries keep their curated metadata. The rest get their gloss from the AUTSL TR label,
a display label with Turkish diacritics, a coarse role, and the EN label as icon key (unknown
icons fall back to the generic pictogram). Select it with VOCABULARY_FILE=vocab_autsl226.json.

    python -m ml.build_full_vocab
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

DATA = Path("data")
SIGN_LIST = DATA / "raw/autsl/SignList_ClassId_TR_EN.csv"
BASE = DATA / "vocab_ibb.json"
OUT = DATA / "vocab_autsl226.json"

# AUTSL TR labels are ASCII; these restore the Turkish spelling shown to the citizen.
DISPLAY = {
    "acikmak": "acıkmak",
    "agabey": "ağabey",
    "agir": "ağır",
    "aglamak": "ağlamak",
    "akilli": "akıllı",
    "akilsiz": "akılsız",
    "alisveris": "alışveriş",
    "arkadas": "arkadaş",
    "ataturk": "Atatürk",
    "ayakkabi": "ayakkabı",
    "ayni": "aynı",
    "calismak": "çalışmak",
    "carsamba": "çarşamba",
    "catal": "çatal",
    "cay": "çay",
    "caydanlik": "çaydanlık",
    "cekic": "çekiç",
    "cirkin": "çirkin",
    "cocuk": "çocuk",
    "corba": "çorba",
    "degistirmek": "değiştirmek",
    "dugun": "düğün",
    "dusman": "düşman",
    "fotograf": "fotoğraf",
    "gecmis_olsun": "geçmiş olsun",
    "gomlek": "gömlek",
    "gormek": "görmek",
    "gostermek": "göstermek",
    "gulmek": "gülmek",
    "hakli": "haklı",
    "hali": "halı",
    "hayirli_olsun": "hayırlı olsun",
    "hoscakal": "hoşça kal",
    "icmek": "içmek",
    "igne": "iğne",
    "ilac": "ilaç",
    "kacmak": "kaçmak",
    "kahvalti": "kahvaltı",
    "kardes": "kardeş",
    "keske": "keşke",
    "kiyma": "kıyma",
    "kiz": "kız",
    "maas": "maaş",
    "masallah": "maşallah",
    "mudur": "müdür",
    "nasil": "nasıl",
    "ogretmen": "öğretmen",
    "oruc": "oruç",
    "ozur_dilemek": "özür dilemek",
    "pastirma": "pastırma",
    "persembe": "perşembe",
    "salca": "salça",
    "sali": "salı",
    "sampiyon": "şampiyon",
    "sapka": "şapka",
    "savas": "savaş",
    "seker": "şeker",
    "semsiye": "şemsiye",
    "seytan": "şeytan",
    "soylemek": "söylemek",
    "soz": "söz",
    "sut": "süt",
    "tatli": "tatlı",
    "tesekkur": "teşekkür",
    "turkiye": "Türkiye",
    "uzgun": "üzgün",
    "yakin": "yakın",
    "yalniz": "yalnız",
    "yarabandi": "yara bandı",
    "yastik": "yastık",
    "yavas": "yavaş",
    "yemek_pisirmek": "yemek pişirmek",
    "yildiz": "yıldız",
}
ROLES = {
    "time": {
        "carsamba",
        "cuma",
        "cumartesi",
        "pazar",
        "pazartesi",
        "persembe",
        "sali",
        "tarih",
        "hep",
    },
    "question": {"kim", "nasil", "neden"},
    "answer": {"olmaz", "olur", "tesekkur", "rica_etmek", "selam", "hoscakal"},
    "quality": {
        "agir",
        "hafif",
        "akilli",
        "akilsiz",
        "cirkin",
        "iyi",
        "zor",
        "yavas",
        "uzak",
        "yakin",
        "dolu",
        "tatli",
        "uzgun",
        "yorgun",
        "hakli",
        "ayni",
        "serbest",
        "yalniz",
    },
    "polarity": {"yasak"},
}


def display_label(tr: str) -> str:
    text = DISPLAY.get(tr, tr.replace("_", " "))
    first = {"i": "İ", "ı": "I"}.get(text[0], text[0].upper())
    return first + text[1:]


def role_of(tr: str) -> str:
    return next((role for role, words in ROLES.items() if tr in words), "topic")


def icon_key(en: str) -> str:
    return re.sub(r"[^a-z]+", "_", en.lower()).strip("_") or "sign"


def build() -> dict[str, object]:
    base = json.loads(BASE.read_text(encoding="utf-8"))
    signs = list(base["signs"])
    known = {sign["autsl_class_id"] for sign in signs}
    with SIGN_LIST.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            class_id = int(row["ClassId"])
            if class_id in known:
                continue
            tr = row["TR"]
            signs.append(
                {
                    "gloss": tr.upper(),
                    "autsl_class_id": class_id,
                    "label_tr": display_label(tr),
                    "label_en": row["EN"].replace("_", " "),
                    "role": role_of(tr),
                    "icon": icon_key(row["EN"]),
                    "intent_hints": [],
                }
            )
    signs.sort(key=lambda sign: sign["autsl_class_id"])
    meta = dict(base["meta"])
    meta["description"] = (
        "All 226 AUTSL classes: the 49 İBB signs with curated metadata plus 177 generated "
        "entries (ml/build_full_vocab.py). Select with VOCABULARY_FILE=vocab_autsl226.json."
    )
    return {"meta": meta, "signs": signs}


def main() -> None:
    vocabulary = build()
    OUT.write_text(json.dumps(vocabulary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(vocabulary['signs'])} signs)")  # type: ignore[arg-type]


if __name__ == "__main__":
    main()
