"""Turkish-aware casing and normalization, shared by every text pipeline (Roadmap D16).

Python's casing is wrong for Turkish: `"İ".lower()` gives "i" plus a combining dot, and
`"I".lower()` gives "i", not "ı". That silently breaks keyword matching ("İSKİ", "ISITMA").
Everything that lowercases, tokenizes or compares Turkish text goes through here.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

_TO_LOWER = str.maketrans({"İ": "i", "I": "ı"})
_TO_UPPER = str.maketrans({"i": "İ", "ı": "I"})
_SPACES = re.compile(r"\s+")
_NUMBER = re.compile(r"\d+(?:[.,:]\d+)?")
_LETTERS = re.compile(r"[^\W\d_]+")


def lower_tr(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(_TO_LOWER).lower()


def upper_tr(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(_TO_UPPER).upper()


def capitalize_tr(text: str) -> str:
    """Upper-case the first letter only; the rest is left as written."""
    return upper_tr(text[:1]) + text[1:]


def normalize_tr(text: str) -> str:
    """NFC, Turkish lower case, single spaces: the form used for matching and indexing."""
    return _SPACES.sub(" ", lower_tr(text)).strip()


def join_tr(items: Sequence[str]) -> str:
    """["a", "b", "c"] → "a, b ve c"."""
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} ve {items[-1]}"


def numbers(text: str) -> frozenset[str]:
    """Every number as written ("6", "18.30", "2,5"): a rewrite must neither drop nor invent one."""
    return frozenset(_NUMBER.findall(text))


def words(text: str) -> list[str]:
    """Turkish-lowercased runs of letters: "Kadıköy'de 6" → ["kadıköy", "de"]."""
    return _LETTERS.findall(lower_tr(text))
