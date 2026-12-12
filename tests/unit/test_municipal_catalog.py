"""Tests for the İBB vocabulary / intent / routing catalog (Roadmap 0.5, 0.8; D7, D15, D16)."""

import csv
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from backend.services.municipal_catalog import MunicipalCatalog, load_catalog

DATA_DIR = Path("data")
AUTSL_SIGNLIST = DATA_DIR / "raw" / "autsl" / "SignList_ClassId_TR_EN.csv"
DEMO_PHRASE = ("CUZDAN", "KIMLIK", "YOK", "DUN")
AUTSL_CLASS_COUNT = 226


@pytest.fixture(scope="module")
def catalog() -> MunicipalCatalog:
    return load_catalog(DATA_DIR)


def test_vocabulary_size_is_within_mvp_scope(catalog: MunicipalCatalog) -> None:
    assert 30 <= len(catalog.vocabulary) <= 50


def test_demo_phrase_signs_are_in_vocabulary(catalog: MunicipalCatalog) -> None:
    for gloss in DEMO_PHRASE:
        assert catalog.sign(gloss) is not None, gloss


def test_gloss_ids_are_unique_ascii_uppercase(catalog: MunicipalCatalog) -> None:
    glosses = [entry.gloss for entry in catalog.vocabulary]

    assert len(glosses) == len(set(glosses))
    assert all(gloss.isascii() and gloss == gloss.upper() for gloss in glosses)


def test_class_ids_are_unique_and_within_autsl_range(catalog: MunicipalCatalog) -> None:
    ids = [entry.autsl_class_id for entry in catalog.vocabulary]

    assert len(ids) == len(set(ids))
    assert all(0 <= class_id < AUTSL_CLASS_COUNT for class_id in ids)


def test_vocabulary_class_ids_sorted_for_logit_mask(catalog: MunicipalCatalog) -> None:
    assert list(catalog.class_ids) == sorted(entry.autsl_class_id for entry in catalog.vocabulary)


def test_demo_phrase_routes_to_lost_property(catalog: MunicipalCatalog) -> None:
    intent = catalog.intent("lost_item")

    assert catalog.route(intent.category).department == "Kayıp Eşya Bürosu"


def test_every_intent_routes_to_a_department(catalog: MunicipalCatalog) -> None:
    for key, intent in catalog.intents.items():
        assert catalog.route(intent.category).department, key


def test_unknown_gloss_returns_none(catalog: MunicipalCatalog) -> None:
    assert catalog.sign("SU") is None  # AUTSL has no water sign (D15)


def _copy_data_with(tmp_path: Path, name: str, document: dict[str, Any]) -> Path:
    """Copy the real data files into tmp_path, replacing `name` with `document`."""
    for source in (
        "vocab_ibb.json",
        "intents.json",
        "department_routing.json",
        "cag_core_policies.json",
    ):
        text = (DATA_DIR / source).read_text(encoding="utf-8")
        (tmp_path / source).write_text(text, encoding="utf-8")
    (tmp_path / name).write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def _load_json(name: str) -> dict[str, Any]:
    document: dict[str, Any] = json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
    return document


def test_unknown_intent_hint_is_rejected(tmp_path: Path) -> None:
    vocab = _load_json("vocab_ibb.json")
    vocab["signs"][0]["intent_hints"] = ["no_such_intent"]

    with pytest.raises(ValidationError, match="no_such_intent"):
        load_catalog(_copy_data_with(tmp_path, "vocab_ibb.json", vocab))


def test_duplicate_class_id_is_rejected(tmp_path: Path) -> None:
    vocab = _load_json("vocab_ibb.json")
    vocab["signs"][1]["autsl_class_id"] = vocab["signs"][0]["autsl_class_id"]

    with pytest.raises(ValidationError, match="duplicate autsl_class_id"):
        load_catalog(_copy_data_with(tmp_path, "vocab_ibb.json", vocab))


def test_intent_category_without_route_is_rejected(tmp_path: Path) -> None:
    routing = _load_json("department_routing.json")
    del routing["routes"]["kayip_esya"]

    with pytest.raises(ValidationError, match="kayip_esya"):
        load_catalog(_copy_data_with(tmp_path, "department_routing.json", routing))


def test_escalation_comes_from_the_core_policies(catalog: MunicipalCatalog) -> None:
    assert catalog.escalation["TEHLIKE"] == "critical"
    assert catalog.escalation["ACELE"] == "high"


def test_policies_missing_a_routed_category_are_rejected(tmp_path: Path) -> None:
    policies = _load_json("cag_core_policies.json")
    del policies["categories"]["kayip_esya"]

    with pytest.raises(ValidationError, match="exactly the routed categories"):
        load_catalog(_copy_data_with(tmp_path, "cag_core_policies.json", policies))


@pytest.mark.parametrize(
    ("glosses", "message"),
    [(["NO_SUCH_SIGN"], "not in the vocabulary"), (["TEHLIKE"], "duplicate escalation")],
)
def test_bad_escalation_glosses_are_rejected(
    tmp_path: Path, glosses: list[str], message: str
) -> None:
    policies = _load_json("cag_core_policies.json")
    policies["escalation_keywords"]["low"] = glosses

    with pytest.raises(ValidationError, match=message):
        load_catalog(_copy_data_with(tmp_path, "cag_core_policies.json", policies))


def _kb_records() -> list[dict[str, Any]]:
    lines = (DATA_DIR / "kb" / "sops.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_kb_sops_match_routing_table(catalog: MunicipalCatalog) -> None:
    records = _kb_records()

    assert len({r["parent_id"] for r in records}) == len(records)
    for record in records:
        assert catalog.route(record["category"]).department == record["department"]
        assert record["windows"], record["parent_id"]


def test_every_category_has_at_least_one_sop(catalog: MunicipalCatalog) -> None:
    assert {r["category"] for r in _kb_records()} == set(catalog.routes)


@pytest.mark.skipif(not AUTSL_SIGNLIST.exists(), reason="AUTSL sign list not downloaded")
def test_class_ids_match_autsl_sign_list(catalog: MunicipalCatalog) -> None:
    with AUTSL_SIGNLIST.open(encoding="utf-8") as handle:
        autsl = {int(row["ClassId"]): row["TR"] for row in csv.DictReader(handle)}

    for entry in catalog.vocabulary:
        assert autsl[entry.autsl_class_id].upper() == entry.gloss, entry.gloss


def test_full_autsl_vocabulary_covers_all_classes_and_keeps_ibb_metadata(
    catalog: MunicipalCatalog,
) -> None:
    full = load_catalog(DATA_DIR, "vocab_autsl226.json")
    assert full.class_ids == tuple(range(226))
    for sign in catalog.vocabulary:
        assert full.sign(sign.gloss) == sign


def test_full_autsl_vocabulary_file_is_up_to_date() -> None:
    from ml.build_full_vocab import OUT, build

    assert json.loads(OUT.read_text(encoding="utf-8")) == build()
