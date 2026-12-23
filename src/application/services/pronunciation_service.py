"""Проверка произношения: сравнение распознанной речи с эталоном.

Пословное выравнивание (difflib) + fuzzy-оценка похожести слов.
Возвращает оценку 0–10 и разбор проблемных слов.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field


def _normalize(text: str) -> list[str]:
    text = text.lower().replace("’", "'")
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    return [w for w in text.split() if w]


@dataclass
class PronunciationResult:
    score: int                      # 0–10
    expected: str
    recognized: str
    good_words: list[str] = field(default_factory=list)
    problem_words: list[tuple[str, str]] = field(default_factory=list)  # (ожидалось, услышано)
    missed_words: list[str] = field(default_factory=list)

    @property
    def emoji(self) -> str:
        if self.score >= 9:
            return "🏆"
        if self.score >= 7:
            return "🎉"
        if self.score >= 5:
            return "💪"
        return "📚"

    @property
    def verdict(self) -> str:
        if self.score >= 9:
            return "Отличное произношение!"
        if self.score >= 7:
            return "Очень хорошо! Почти идеально."
        if self.score >= 5:
            return "Неплохо! Потренируй проблемные слова."
        return "Попробуй ещё раз, говори чётче и медленнее."


def compare_pronunciation(expected: str, recognized: str) -> PronunciationResult:
    exp_words = _normalize(expected)
    rec_words = _normalize(recognized)
    if not exp_words:
        return PronunciationResult(score=0, expected=expected, recognized=recognized)
    if not rec_words:
        return PronunciationResult(score=0, expected=expected, recognized=recognized, missed_words=exp_words)

    good: list[str] = []
    problems: list[tuple[str, str]] = []
    missed: list[str] = []
    matcher = difflib.SequenceMatcher(None, exp_words, rec_words, autojunk=False)
    matched_points = 0.0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            good.extend(exp_words[i1:i2])
            matched_points += i2 - i1
        elif tag == "replace":
            for e, r in zip(exp_words[i1:i2], rec_words[j1:j2], strict=False):
                ratio = difflib.SequenceMatcher(None, e, r).ratio()
                if ratio >= 0.8:
                    good.append(e)
                    matched_points += 0.8
                else:
                    problems.append((e, r))
                    matched_points += ratio * 0.4
            # лишние/недостающие при неравной длине replace
            if i2 - i1 > j2 - j1:
                missed.extend(exp_words[i1 + (j2 - j1):i2])
        elif tag == "delete":
            missed.extend(exp_words[i1:i2])
        # insert — лишние слова: небольшой штраф через знаменатель ниже

    denom = max(len(exp_words), len(rec_words)) or 1
    raw = matched_points / denom
    score = max(0, min(10, round(raw * 10)))
    return PronunciationResult(
        score=score,
        expected=expected,
        recognized=recognized,
        good_words=good,
        problem_words=problems,
        missed_words=missed,
    )


# Фразы для тренировки по уровням (произношение типичных трудностей).
PRONUNCIATION_PHRASES: dict[str, list[str]] = {
    "A1": [
        "Hello, how are you today?",
        "My name is Anna and I am from Russia.",
        "I would like a cup of coffee, please.",
        "Where is the nearest bus stop?",
        "Thank you very much for your help.",
    ],
    "A2": [
        "I usually get up at seven o'clock in the morning.",
        "She bought three beautiful dresses yesterday.",
        "The weather is getting colder every day.",
        "Could you tell me the way to the station?",
        "We watched an interesting movie last night.",
    ],
    "B1": [
        "I have been learning English for three years.",
        "If I had more time, I would travel around the world.",
        "The meeting was postponed until next Thursday.",
        "She asked me whether I had finished the report.",
        "Although it was raining, we decided to go for a walk.",
    ],
    "B2": [
        "The thorough research thoroughly changed their theory.",
        "I thought the thought through before I spoke.",
        "Particularly peculiar patterns appear in pronunciation.",
        "The entrepreneur negotiated an unprecedented agreement.",
        "Sixth sense suggests specific statistical significance.",
    ],
}


def pick_phrase(level: str, exclude: str | None = None) -> str:
    import random

    pool = PRONUNCIATION_PHRASES.get(level) or PRONUNCIATION_PHRASES["A2"]
    candidates = [p for p in pool if p != exclude] or pool
    return random.choice(candidates)


# Русский перевод фраз-эталонов (показывается по кнопке «🌐 Перевести»).
PRONUNCIATION_TRANSLATIONS: dict[str, str] = {
    # A1
    "Hello, how are you today?": "Привет, как ты сегодня?",
    "My name is Anna and I am from Russia.": "Меня зовут Анна, и я из России.",
    "I would like a cup of coffee, please.": "Я бы хотел чашку кофе, пожалуйста.",
    "Where is the nearest bus stop?": "Где ближайшая автобусная остановка?",
    "Thank you very much for your help.": "Большое спасибо за твою помощь.",
    # A2
    "I usually get up at seven o'clock in the morning.": "Обычно я встаю в семь утра.",
    "She bought three beautiful dresses yesterday.": "Вчера она купила три красивых платья.",
    "The weather is getting colder every day.": "Погода с каждым днём становится холоднее.",
    "Could you tell me the way to the station?": "Не подскажете дорогу к вокзалу?",
    "We watched an interesting movie last night.": "Вчера вечером мы посмотрели интересный фильм.",
    # B1
    "I have been learning English for three years.": "Я учу английский уже три года.",
    "If I had more time, I would travel around the world.": "Если бы у меня было больше времени, я бы путешествовал по миру.",
    "The meeting was postponed until next Thursday.": "Встречу перенесли на следующий четверг.",
    "She asked me whether I had finished the report.": "Она спросила меня, закончил ли я отчёт.",
    "Although it was raining, we decided to go for a walk.": "Хотя шёл дождь, мы решили пойти погулять.",
    # B2
    "The thorough research thoroughly changed their theory.": "Тщательное исследование полностью изменило их теорию.",
    "I thought the thought through before I spoke.": "Я хорошо обдумал эту мысль, прежде чем сказал.",
    "Particularly peculiar patterns appear in pronunciation.": "В произношении встречаются особенно причудливые закономерности.",
    "The entrepreneur negotiated an unprecedented agreement.": "Предприниматель заключил беспрецедентное соглашение.",
    "Sixth sense suggests specific statistical significance.": "Шестое чувство указывает на конкретную статистическую значимость.",
    # Онбординг (демо-скороговорка)
    "I thought the thought through.": "Я хорошо обдумал эту мысль.",
}


def _norm_phrase(phrase: str) -> str:
    """Нормализация фразы: регистр и лишние пробелы не влияют на поиск перевода."""
    return " ".join(str(phrase).strip().casefold().split())


_PRONUNCIATION_TRANSLATIONS_NORM: dict[str, str] = {
    _norm_phrase(k): v for k, v in PRONUNCIATION_TRANSLATIONS.items()
}


def phrase_translation(phrase: str) -> str | None:
    """Русский перевод фразы-эталона (None, если перевода нет)."""
    if not phrase:
        return None
    return _PRONUNCIATION_TRANSLATIONS_NORM.get(_norm_phrase(phrase))
