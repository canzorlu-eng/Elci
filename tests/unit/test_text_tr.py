"""Tests for Turkish-aware casing and normalization (Roadmap D16)."""

import unicodedata

import pytest

from backend.services.text_tr import capitalize_tr, join_tr, lower_tr, normalize_tr, upper_tr


@pytest.mark.parametrize(
    ("text", "expected"),
    [("İSKİ", "iski"), ("İstanbulkart", "istanbulkart"), ("ISITMA", "ısıtma"), ("Işık", "ışık")],
)
def test_lower_maps_dotted_and_dotless_i_correctly(text: str, expected: str) -> None:
    assert lower_tr(text) == expected


def test_lower_never_leaves_a_combining_dot() -> None:
    assert "̇" not in lower_tr("İZMİT İSKELESİ")


@pytest.mark.parametrize(("text", "expected"), [("iski", "İSKİ"), ("ışık", "IŞIK")])
def test_upper_maps_dotted_and_dotless_i_correctly(text: str, expected: str) -> None:
    assert upper_tr(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("ilçe", "İlçe"), ("ışık yok", "Işık yok"), ("dün", "Dün"), ("", "")],
)
def test_capitalize_touches_only_the_first_letter(text: str, expected: str) -> None:
    assert capitalize_tr(text) == expected


def test_normalize_composes_lowers_and_collapses_whitespace() -> None:
    decomposed = unicodedata.normalize("NFD", "  İSKİ   Su  Kesintisi ")

    assert normalize_tr(decomposed) == "iski su kesintisi"


@pytest.mark.parametrize(
    ("items", "expected"),
    [([], ""), (["cüzdan"], "cüzdan"), (["a", "b"], "a ve b"), (["a", "b", "c"], "a, b ve c")],
)
def test_join_reads_as_a_turkish_list(items: list[str], expected: str) -> None:
    assert join_tr(items) == expected
