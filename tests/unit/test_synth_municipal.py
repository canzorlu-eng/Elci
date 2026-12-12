"""Tests for curating Claude-written municipal training texts (Roadmap Step 3.2)."""

from pathlib import Path
from typing import Any

import pytest

from ml.synth_municipal import (
    SOURCE_TAG,
    curate,
    held_out_category_texts,
    pii_reason,
    spot_check,
)

CATEGORIES = {"su_tesisat", "kayip_esya", "genel"}


def _row(text: str, category: str = "su_tesisat") -> dict[str, Any]:
    return {"text": text, "category": category}


def test_valid_rows_get_a_stable_id_and_the_draft_tag() -> None:
    first = curate([_row("Evimizde iki gündür su yok")], CATEGORIES, held_out=[])
    again = curate([_row("Evimizde iki gündür su yok")], CATEGORIES, held_out=[])

    [row] = first.rows
    assert row.id.startswith("syn_") and len(row.id) == 14
    assert row.id == again.rows[0].id
    assert row.source == SOURCE_TAG == "claude_synthetic_draft"


@pytest.mark.parametrize(
    ("record", "reason"),
    [
        (_row("Su yok", "uzay_istasyonu"), "unknown category"),
        (_row("yok"), "length"),
        (_row("x" * 301), "length"),
        ({"text": "Su yok burada"}, "schema"),
        ({"text": 5, "category": "genel"}, "schema"),
    ],
)
def test_invalid_rows_are_rejected_with_a_reason(record: dict[str, Any], reason: str) -> None:
    curated = curate([record], CATEGORIES, held_out=[])

    assert curated.rows == ()
    assert reason in curated.rejected[0].reason


def test_duplicates_are_found_after_turkish_normalization() -> None:
    curated = curate(
        [_row("Işık yok sokakta"), _row("ışık  yok   SOKAKTA")], CATEGORIES, held_out=[]
    )

    assert len(curated.rows) == 1
    assert curated.rejected[0].reason == "duplicate"
    assert curated.rejected[0].line == 2


def test_texts_from_the_test_set_never_enter_training() -> None:
    curated = curate(
        [_row("Mahallemde sabahtan beri su akmıyor")],
        CATEGORIES,
        held_out=["mahallemde sabahtan beri SU akmıyor"],
    )

    assert curated.rows == ()
    assert curated.rejected[0].reason == "in the test set"


@pytest.mark.parametrize(
    "text",
    [
        "Beni 0532 123 45 67 numarasından arayın",
        "TC kimlik numaram 12345678901",
        "Mail adresim ornek@ornek.com",
        "Bağdat Caddesi No: 12 önünde su var",
        "Gül Sokak 5 numarada su yok",
    ],
)
def test_personal_data_is_refused(text: str) -> None:
    assert pii_reason(text) is not None
    assert curate([_row(text)], CATEGORIES, held_out=[]).rows == ()


def test_ordinary_place_words_are_not_personal_data() -> None:
    assert pii_reason("Sokağımızdaki lambalar yanmıyor, 2 gündür karanlık") is None


def test_spot_check_takes_a_tenth_deterministically() -> None:
    curated = curate([_row(f"Su sorunu numara {chr(97 + i)}") for i in range(25)], CATEGORIES, [])

    sample = spot_check(curated.rows)

    assert len(sample) == 3  # ceil(25 / 10)
    assert sample == spot_check(curated.rows)


def test_real_test_set_has_kb_windows_and_rag_queries() -> None:
    held_out = held_out_category_texts(Path("data"))

    assert len(held_out) == 33 + 30
    assert ("Mahallemde sabahtan beri su akmıyor", "su_tesisat") in held_out
