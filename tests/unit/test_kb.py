"""Tests for knowledge-base loading and contextual chunking (Roadmap Step 3.5)."""

import json
from pathlib import Path

import pytest

from backend.services.kb import KB_FILE, chunk_kb, load_kb, sentences, tokenize

DATA_DIR = Path("data")


def test_real_kb_loads_with_unique_parents() -> None:
    docs = load_kb(DATA_DIR / KB_FILE)

    assert len(docs) >= 14
    assert len({doc.parent_id for doc in docs}) == len(docs)


def test_every_chunk_carries_its_office_and_points_to_its_parent() -> None:
    docs = load_kb(DATA_DIR / KB_FILE)
    chunks = chunk_kb(docs)
    wallet = next(doc for doc in docs if doc.parent_id == "lost_item_wallet_id_01")
    mine = [chunk for chunk in chunks if chunk.parent_id == wallet.parent_id]

    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    assert len(mine) == 1 + len(sentences(wallet.parent_text)) + len(wallet.windows)
    assert all(chunk.text.startswith("[Kayıp Eşya Bürosu | ") for chunk in mine)
    assert all(chunk.category == "kayip_esya" for chunk in mine)


def test_sentences_split_on_end_punctuation() -> None:
    assert sentences("Bir. İki? Üç! ") == ["Bir.", "İki?", "Üç!"]


def test_tokens_are_turkish_lowercase_prefixes() -> None:
    assert tokenize("Cüzdanımı İSKİ'ye bildirdim, IŞIK yok") == [
        "cüzda",
        "iski",
        "ye",
        "bildi",
        "ışık",
        "yok",
    ]


def test_suffixed_forms_share_a_token() -> None:
    assert tokenize("cüzdanımı")[0] == tokenize("Cüzdan")[0]


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ('{"parent_id": "x"}', "line 1"),
        ("not json", "line 1"),
    ],
)
def test_bad_lines_name_their_line_number(tmp_path: Path, line: str, message: str) -> None:
    path = tmp_path / "sops.jsonl"
    path.write_text(line + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load_kb(path)


def test_duplicate_parent_ids_are_refused(tmp_path: Path) -> None:
    record = (DATA_DIR / KB_FILE).read_text(encoding="utf-8").splitlines()[0]
    path = tmp_path / "sops.jsonl"
    path.write_text(f"{record}\n\n{record}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate parent_id"):
        load_kb(path)


def test_blank_lines_are_ignored(tmp_path: Path) -> None:
    record = json.loads((DATA_DIR / KB_FILE).read_text(encoding="utf-8").splitlines()[0])
    path = tmp_path / "sops.jsonl"
    path.write_text("\n" + json.dumps(record, ensure_ascii=False) + "\n\n", encoding="utf-8")

    assert [doc.parent_id for doc in load_kb(path)] == [record["parent_id"]]
