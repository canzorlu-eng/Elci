"""Staff reply simplifier and pictogram mapper (Roadmap Step 4.2, FR-009)."""

from pathlib import Path

import pytest

from backend.services.simplify import (
    MAX_PICTOGRAMS,
    MAX_WORDS,
    PictogramRule,
    load_pictogram_rules,
    pictograms_for,
    simplify,
    split_sentences,
)

RULES = load_pictogram_rules(Path("data"))


def test_prd_journey_two_reply_becomes_short_sentences_with_fault_and_clock() -> None:
    reply = simplify("Bölgenizde arıza var, akşam 6'ya kadar düzelecek.", RULES)

    assert reply.sentences == ("Bölgenizde arıza var.", "Akşam 6'ya kadar düzelecek.")
    assert reply.pictograms == ("fault", "clock")


def test_sentences_keep_question_marks_and_turkish_capitals() -> None:
    assert split_sentences("ismail bey burada mı? iyi günler") == (
        "İsmail bey burada mı?",
        "İyi günler.",
    )


def test_decimal_commas_and_times_do_not_split_a_sentence() -> None:
    assert split_sentences("Ücret 2,5 lira, saat 18.30'da kapanır.") == (
        "Ücret 2,5 lira.",
        "Saat 18.30'da kapanır.",
    )


def test_a_long_clause_is_split_before_a_connector() -> None:
    sentences = split_sentences(
        "Ekiplerimiz su arızası için mahallenize yola çıktı ama trafik nedeniyle "
        "biraz geç kalabilirler"
    )

    assert sentences == (
        "Ekiplerimiz su arızası için mahallenize yola çıktı.",
        "Ama trafik nedeniyle biraz geç kalabilirler.",
    )
    assert all(len(sentence.split()) <= MAX_WORDS for sentence in sentences)


def test_blank_or_punctuation_only_text_gives_nothing() -> None:
    assert split_sentences("  ... ,  ") == ()


def test_pictograms_follow_first_mention_without_duplicates() -> None:
    text = "Suyunuz yarın sabah gelir, su faturası değişmez, su kesintisi bitti."

    icons = pictograms_for(text, RULES)

    assert icons == ("tap", "calendar_next", "clock", "bill")


def test_short_stems_only_match_whole_words() -> None:
    # "evet" must not become a house, "sunmak" must not become water.
    assert pictograms_for("Evet, belgeyi sunmanız yeterli.", RULES) == ()


def test_pictograms_are_capped() -> None:
    text = "Otobüs durağında arıza var, saat beşte elektrik ve su gelir, yol kapalı."

    assert len(pictograms_for(text, RULES)) == MAX_PICTOGRAMS


def test_turkish_capitals_match_lowercase_rules() -> None:
    assert pictograms_for("İSKİ ekibi ADRESİNİZE geliyor", RULES) == ("tap", "where")


def test_rules_file_icons_are_unique_and_stems_are_lowercase() -> None:
    icons = [rule.icon for rule in RULES]

    assert len(icons) == len(set(icons))
    assert all(stem == stem.strip() and stem for rule in RULES for stem in rule.stems)


def test_an_uppercase_rule_is_refused() -> None:
    with pytest.raises(ValueError, match="lowercase"):
        PictogramRule(icon="bus", prefixes=("Otobüs",), words=())
