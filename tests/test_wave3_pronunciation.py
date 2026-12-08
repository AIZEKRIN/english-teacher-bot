"""Тесты Волны 3: сравнение произношения, оценки, подбор фраз."""
from src.application.services.pronunciation_service import (
    PRONUNCIATION_PHRASES,
    compare_pronunciation,
    pick_phrase,
)


def test_perfect_match_scores_10():
    r = compare_pronunciation("Hello, how are you today?", "hello how are you today")
    assert r.score == 10
    assert not r.problem_words and not r.missed_words


def test_case_and_punctuation_ignored():
    r = compare_pronunciation("I'd like a cup of coffee, please.", "i'd like a cup of coffee please")
    assert r.score == 10


def test_wrong_word_detected():
    r = compare_pronunciation("I thought the thought through", "I tree the tree true")
    assert r.score < 8
    assert r.problem_words  # есть проблемные слова
    expected_words = {e for e, _ in r.problem_words}
    assert "thought" in expected_words or "through" in expected_words


def test_missed_words_reported():
    r = compare_pronunciation("The weather is getting colder every day", "the weather is cold")
    assert r.score < 8
    assert r.missed_words


def test_empty_recognition_scores_zero():
    r = compare_pronunciation("Hello world", "")
    assert r.score == 0
    assert r.missed_words == ["hello", "world"]


def test_similar_word_partial_credit():
    # близкое слово (опечатка распознавания) — частичный кредит, не полный провал
    r = compare_pronunciation("beautiful", "beautifull")
    assert r.score >= 8


def test_score_bounds():
    r = compare_pronunciation("one two three", "completely different unrelated words here extra")
    assert 0 <= r.score <= 10


def test_pick_phrase_by_level_and_exclude():
    p = pick_phrase("B2")
    assert p in PRONUNCIATION_PHRASES["B2"]
    # exclude единственной фразы не ломает подбор
    only = PRONUNCIATION_PHRASES["A1"][0]
    p2 = pick_phrase("A1", exclude=only)
    assert p2 in PRONUNCIATION_PHRASES["A1"]


def test_unknown_level_falls_back():
    assert pick_phrase("Z9") in PRONUNCIATION_PHRASES["A2"]
