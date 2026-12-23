"""Тесты pronunciation_service: сравнение речи с эталоном, эмодзи/вердикт, выбор фразы.

Чистые функции — проверяем пословное выравнивание, fuzzy-оценку и границы.
"""
from src.application.services.pronunciation_service import (
    PRONUNCIATION_PHRASES,
    PronunciationResult,
    _normalize,
    compare_pronunciation,
    pick_phrase,
)


def test_normalize_strips_punctuation_lowercases():
    assert _normalize("Hello, World!") == ["hello", "world"]
    assert _normalize("don’t") == ["don't"]


def test_exact_match_scores_ten():
    r = compare_pronunciation("hello world", "hello world")
    assert r.score == 10
    assert r.good_words == ["hello", "world"]


def test_empty_expected_scores_zero():
    assert compare_pronunciation("", "hello").score == 0


def test_empty_recognized_scores_zero_with_missed():
    r = compare_pronunciation("hello world", "")
    assert r.score == 0 and r.missed_words == ["hello", "world"]


def test_fuzzy_word_accepted():
    # нечёткое совпадение (ratio >= 0.8) — засчитывается как «хорошо»
    r = compare_pronunciation("hello", "helo")
    assert r.score >= 8 and "hello" in r.good_words


def test_wrong_word_is_problem():
    r = compare_pronunciation("cat", "dog")
    assert r.problem_words == [("cat", "dog")]


def test_missing_word_is_missed():
    r = compare_pronunciation("hello world", "hello")
    assert "world" in r.missed_words


def test_emoji_and_verdict_thresholds():
    assert PronunciationResult(9, "a", "a").emoji == "🏆"
    assert PronunciationResult(7, "a", "a").emoji == "🎉"
    assert PronunciationResult(5, "a", "a").emoji == "💪"
    assert PronunciationResult(3, "a", "a").emoji == "📚"
    assert "Отлично" in PronunciationResult(10, "a", "a").verdict
    assert "чётче" in PronunciationResult(1, "a", "a").verdict


def test_pick_phrase_unknown_level_falls_back():
    assert pick_phrase("ZZ") in PRONUNCIATION_PHRASES["A2"]


def test_pick_phrase_excludes_previous():
    phrase = pick_phrase("A1", exclude=pick_phrase("A1"))
    assert phrase  # всегда что-то возвращает даже при исключении


def test_all_phrases_have_translation():
    from src.application.services.pronunciation_service import (
        PRONUNCIATION_PHRASES,
        PRONUNCIATION_TRANSLATIONS,
        phrase_translation,
    )

    for phrases in PRONUNCIATION_PHRASES.values():
        for phrase in phrases:
            assert phrase in PRONUNCIATION_TRANSLATIONS, f"нет перевода: {phrase}"
            assert phrase_translation(phrase)  # helper находит перевод
    assert phrase_translation("  ") is None
    assert phrase_translation("неизвестная фраза xyz") is None


def test_phrase_translation_is_normalized():
    from src.application.services.pronunciation_service import phrase_translation

    base = "The weather is getting colder every day."
    expected = phrase_translation(base)
    assert expected  # перевод есть
    # регистр и лишние пробелы не мешают
    assert phrase_translation("  the WEATHER is getting   colder every day.  ") == expected
