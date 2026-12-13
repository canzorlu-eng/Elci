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

    assert "Konu: cüzdan, kimlik" in llm.prompts[0]
    assert "Süre: dün" in llm.prompts[0]
    assert "Durum: yok" in llm.prompts[0]
    assert "Dün cüzdan ve kimlik kayboldu." in llm.prompts[0]
    assert "Kayıp eşya" not in llm.prompts[0]  # an intent label leaks words like "hasar"


@pytest.mark.parametrize(
    "sentence",
    [
        "Cüzdanımı kaybettim.",  # dropped the ID card and "yesterday"
        "Dün saat 5'te cüzdanımı ve kimliğimi kaybettim.",  # invented a time
        "Dün Kadıköy'de cüzdanımı ve kimliğimi kaybettim.",  # invented a place
        "Dün cüzdanımı ve kimliğimi kaybettim, bulabilir misiniz?",  # asks a question
        "Dün çok önemli cüzdanımı ve kimliğimi otobüste bıraktığım için kaybettim ve şimdi "
        "ne yapacağımı hiç bilmiyorum gerçekten çok üzgünüm, lütfen bana yardım edin, "
        "bu benim için gerçekten çok önemli bir konu",  # far too long
    ],
)
def test_an_unfaithful_sentence_is_rejected(fake_llm: FakeLlm, sentence: str) -> None:
    common = extract(DEMO, CATALOG)

    polished, outcome = polish(common, CATALOG, fake_llm({"sentence": sentence}))

    assert polished == common
    assert outcome is not None and outcome.error == "guardrail"
    assert outcome.llm_ms > 0


def test_two_short_sentences_are_allowed(fake_llm: FakeLlm) -> None:
    common = extract(DEMO, CATALOG)
    llm = fake_llm({"sentence": "Dün cüzdanımı kaybettim. Kimliğim de içindeydi."})

    polished, outcome = polish(common, CATALOG, llm)

    assert polished.description == "Dün cüzdanımı kaybettim. Kimliğim de içindeydi."
    assert outcome is not None and outcome.error is None


@pytest.mark.parametrize(
    "sentence",
    [
        "Köprüde hasar var.",  # dropped "para"
        "Köprü hasarlı ve para kaybettim.",  # invented damage nobody signed
    ],
)
def test_the_llm_may_neither_drop_a_sign_nor_invent_a_state(
    fake_llm: FakeLlm, sentence: str
) -> None:
    common = extract(["KOPRU", "PARA"], CATALOG)

    polished, outcome = polish(common, CATALOG, fake_llm({"sentence": sentence}))

    assert polished == common
    assert outcome is not None and outcome.error == "guardrail"


def test_the_llm_may_not_add_a_place_nobody_signed(fake_llm: FakeLlm) -> None:
    common = extract(["MUSLUK", "KOTU", "DUN"], CATALOG)
    llm = fake_llm({"sentence": "Dün evdeki musluklar akıyordu."})

    polished, outcome = polish(common, CATALOG, llm)

    assert polished == common
    assert outcome is not None and outcome.error == "guardrail"


def test_a_signed_state_may_be_said(fake_llm: FakeLlm) -> None:
    common = extract(["ISIK", "HATA", "EV"], CATALOG)

    polished, _ = polish(common, CATALOG, fake_llm({"sentence": "Evimdeki ışık arızalı."}))

    assert polished.description == "Evimdeki ışık arızalı."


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
