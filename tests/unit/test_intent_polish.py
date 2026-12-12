"""Optional LLM polishing of the draft sentence, with guardrails (Roadmap Step 4.5, P2)."""

from pathlib import Path
from typing import Any

import pytest

from backend.services.intent_slot import extract, polish
from backend.services.municipal_catalog import load_catalog

CATALOG = load_catalog(Path("data"))
DEMO = ["CUZDAN", "KIMLIK", "YOK", "DUN"]
FakeLlm = Any  # the conftest fixture's class


def test_a_faithful_sentence_replaces_the_template(fake_llm: FakeLlm) -> None:
    common = extract(DEMO, CATALOG)
    llm = fake_llm({"sentence": "dün cüzdanımı ve kimliğimi kaybettim"})

    polished, outcome = polish(common, CATALOG, llm)

    assert polished.description == "Dün cüzdanımı ve kimliğimi kaybettim."
    assert outcome is not None and outcome.error is None and outcome.llm_ms > 0
    # Nothing but the sentence changes: routing, urgency and slots stay rule-based.
    assert polished.model_copy(update={"description": common.description}) == common


def test_the_prompt_carries_the_signs_and_the_rule_based_draft(fake_llm: FakeLlm) -> None:
    llm = fake_llm({"sentence": "Dün cüzdanımı ve kimliğimi kaybettim."})

    polish(extract(DEMO, CATALOG), CATALOG, llm)

    assert "Cüzdan, Kimlik, Yok, Dün" in llm.prompts[0]
    assert "Dün cüzdan ve kimlik kayboldu." in llm.prompts[0]
    assert "Kayıp eşya" in llm.prompts[0]


@pytest.mark.parametrize(
    "sentence",
    [
        "Cüzdanımı kaybettim.",  # dropped the ID card and "yesterday"
        "Dün saat 5'te cüzdanımı ve kimliğimi kaybettim.",  # invented a time
        "Dün Kadıköy'de cüzdanımı ve kimliğimi kaybettim.",  # invented a place
        "Dün cüzdanımı ve kimliğimi kaybettim, bulabilir misiniz?",  # asks a question
        "Dün çok önemli cüzdanımı ve kimliğimi otobüste bıraktığım için kaybettim ve şimdi "
        "ne yapacağımı hiç bilmiyorum gerçekten çok üzgünüm",  # far too long
    ],
)
def test_an_unfaithful_sentence_is_rejected(fake_llm: FakeLlm, sentence: str) -> None:
    common = extract(DEMO, CATALOG)

    polished, outcome = polish(common, CATALOG, fake_llm({"sentence": sentence}))

    assert polished == common
    assert outcome is not None and outcome.error == "guardrail"
    assert outcome.llm_ms > 0


def test_llm_down_or_slow_keeps_the_rule_based_draft(fake_llm: FakeLlm) -> None:
    common = extract(DEMO, CATALOG)

    polished, outcome = polish(common, CATALOG, fake_llm(None, error="timeout"))

    assert polished == common
    assert outcome is not None and outcome.error == "timeout"


def test_an_unclear_request_is_never_given_to_the_llm(fake_llm: FakeLlm) -> None:
    common = extract(["EVET", "OKUL"], CATALOG)
    llm = fake_llm({"sentence": "Okulda bir sorun var."})

    polished, outcome = polish(common, CATALOG, llm)

    assert (polished, outcome) == (common, None)
    assert llm.prompts == []
