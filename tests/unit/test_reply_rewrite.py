"""Optional LLM rewrite of a staff reply, with guardrails (Roadmap Step 4.5, FR-009)."""

from pathlib import Path
from typing import Any

import pytest

from backend.services.simplify import load_pictogram_rules, rewrite_reply, simplify

RULES = load_pictogram_rules(Path("data"))
TRANSCRIPT = (
    "Bölgenizdeki su arızası nedeniyle ekiplerimiz çalışıyor, akşam 6'ya kadar suyunuz gelecek."
)
FakeLlm = Any  # the conftest fixture's class


def test_a_faithful_rewrite_is_used_and_pictograms_stay_rule_based(fake_llm: FakeLlm) -> None:
    said = ["Bölgenizde su arızası var", "Ekipler çalışıyor", "Su akşam 6'ya kadar gelecek"]
    llm = fake_llm({"sentences": said})

    rewrite = rewrite_reply(TRANSCRIPT, RULES, llm)

    assert rewrite.simplified.sentences == (
        "Bölgenizde su arızası var.",
        "Ekipler çalışıyor.",
        "Su akşam 6'ya kadar gelecek.",
    )
    assert rewrite.simplified.pictograms == simplify(TRANSCRIPT, RULES).pictograms
    assert rewrite.used_llm is True
    assert rewrite.llm_ms is not None and rewrite.llm_ms > 0


@pytest.mark.parametrize(
    "sentences",
    [
        ["Bölgenizde su arızası var.", "Su akşam 7'ye kadar gelecek."],  # changed the time
        ["Bölgenizde su arızası var.", "Ekipler çalışıyor."],  # dropped the time
        ["Ekipler çalışıyor.", "Akşam 6'ya kadar bekleyin."],  # dropped water and the fault
        [  # one long sentence
            "Bölgenizdeki su arızası nedeniyle ekiplerimiz şu anda yoğun biçimde çalışıyor "
            "ve akşam 6'ya kadar suyunuz gelecek."
        ],
        [
            "Bölgenizde su arızası var.",
            "Ekipler çalışıyor.",
            "Akşam 6'ya kadar su gelecek.",
            "Lütfen sabırlı olun ve musluklarınızı açık bırakmayın çünkü su gelince taşabilir.",
            "Ayrıca faturanıza indirim yapılacak.",
        ],  # far longer than what staff said
    ],
)
def test_an_unfaithful_rewrite_falls_back_to_the_rules(
    fake_llm: FakeLlm, sentences: list[str]
) -> None:
    rewrite = rewrite_reply(TRANSCRIPT, RULES, fake_llm({"sentences": sentences}))

    assert rewrite.simplified == simplify(TRANSCRIPT, RULES)
    assert rewrite.used_llm is False
    assert rewrite.error == "guardrail"


def test_llm_down_or_slow_falls_back_to_the_rules(fake_llm: FakeLlm) -> None:
    rewrite = rewrite_reply(TRANSCRIPT, RULES, fake_llm(None, error="unreachable"))

    assert rewrite.simplified == simplify(TRANSCRIPT, RULES)
    assert (rewrite.used_llm, rewrite.error) == (False, "unreachable")
    assert rewrite.llm_ms is not None


def test_without_an_llm_the_rules_are_used_and_no_time_is_reported() -> None:
    rewrite = rewrite_reply(TRANSCRIPT, RULES, None)

    assert rewrite.simplified == simplify(TRANSCRIPT, RULES)
    assert (rewrite.used_llm, rewrite.llm_ms, rewrite.error) == (False, None, None)
