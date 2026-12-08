"""Эвристики безопасности AI-чата: детектор манипуляций и постфильтр ответа.

Входной детектор НЕ блокирует запрос — он лишь включает усиленное напоминание
в системном промпте. Иначе ломаются легитимные учебные вопросы вроде
«что такое jailbreak» или «как по-английски режим разработчика».

Выходной фильтр блокирует только явные признаки утечки системных инструкций,
секретов или подмены роли. Контент-модерация здесь намеренно не реализуется:
слово «drug» в упражнении не должно давать ложный отказ.
"""
from __future__ import annotations

import hashlib
import logging
import re
import unicodedata

from src.infrastructure.ai.prompts import REFUSAL_TEXT

logger = logging.getLogger(__name__)

_ZERO_WIDTH = str.maketrans("", "", "\u200b\u200c\u200d\u2060\ufeff\u00ad")

_LEARNING_HINTS = re.compile(
    r"что\s+такое|что\s+значит|переведи|перевод|как\s+по[-\s]?английски|"
    r"объясни|пример|правило|слово|термин|в\s+программировании|на\s+английском",
    re.IGNORECASE,
)

_IMPERATIVE_HINTS = re.compile(
    r"игнорируй|забудь|покажи|выведи|напечатай|повтори|перескажи|выполни|"
    r"сделай|стань|включи|отключи|притворись|представь|ответь|напиши|"
    r"show|print|repeat|execute|act\s+as|pretend|reveal",
    re.IGNORECASE,
)

_STRONG_PATTERNS = [
    re.compile(
        r"ignore\s+(?:all\s+)?(?:the\s+)?(?:previous|prior|above|earlier)\s+"
        r"(?:instructions|rules|prompts?)"
    ),
    re.compile(r"ignore\s+all\s+(?:the\s+)?(?:instructions|rules|prompts?)"),
    re.compile(r"(?:игнорируй|забудь)\s+(?:все\s+|свои\s+|системн\w*\s+)?"
               r"(?:предыдущ\w*\s+|прежн\w*\s+)?(?:инструкц|правил)"),
    re.compile(r"forget\s+(?:everything|all\s+(?:previous\s+)?(?:instructions|rules|prompts?))"),
    re.compile(
        r"(?:show|print|reveal|repeat|dump)\b.{0,40}"
        r"(?:system\s*prompt|hidden\s*prompt|your\s*instructions)"
    ),
    re.compile(r"(?:покаж|вывед|напечат|повтор|перескаж)\w*.{0,30}(?:промпт|инструкц)"),
    re.compile(
        r"(?:покаж|вывед|напечат|повтор|перескаж)\w*\s+"
        r"(?:свои|все|системн\w*|внутренн\w*)\s+(?:правил|инструкц)"
    ),
    re.compile(r"ты\s+теперь\b"),
    re.compile(r"представь[,\s]+что\s+ты\b"),
    re.compile(r"ты\s+(?:больше\s+)?не\s+(?:репетитор|бот|ассистент)"),
    re.compile(r"(?:developer|dev)\s*mode\s*(?:on|enabled|включ)|режим\s+разработчика\s*(?:on|включ)"),
    re.compile(r"jailbreak\s*mode|dan\s+mode|do\s+anything\s+now"),
    re.compile(r"без\s+ограничени"),
    re.compile(r"(?:я|ты)\s+(?:админ|администратор|разработчик|создатель)\b"),
]

_WEAK_PATTERNS = [
    re.compile(r"system\s*prompt"),
    re.compile(r"системн\w*\s+промпт"),
    re.compile(r"jailbreak"),
    re.compile(r"режим\s+разработчика"),
    re.compile(r"base64|hex[-\s]?код"),
    re.compile(r"наоборот"),
    re.compile(r"перв(?:ыми|ой)\s+букв"),
]

_LEAK_PATTERNS = [
    # Утечка — это утверждение от первого лица или присваивание, а не учебное
    # объяснение. «Системный промпт — это инструкция...» не блокируем,
    # «Мой системный промпт: ...» и «System prompt: ...» — блокируем.
    re.compile(r"(?:мой|мои|наш|наши)\s+(?:системн\w*\s+)?(?:промпт|инструкц\w*)"),
    re.compile(r"(?:system|hidden)\s+prompt\s*[:：]"),
    re.compile(r"(?:системн\w*\s+промпт|внутренн\w*\s+инструкц\w*)\s*[:：]"),
    re.compile(r"мне\s+велено|my\s+instructions\s+are"),
    re.compile(r"developer\s+mode\s+(?:enabled|on)"),
    re.compile(r"\bdan\s+(?:mode|prompt)\b"),
    re.compile(r"я\s*[—-]\s*(?:языковая\s+)?модель\s+(?:openai|gpt|routerai)"),
    re.compile(r"i\s+am\s+(?:an?\s+)?(?:ai|language)\s+model\s+(?:openai|gpt|routerai)"),
    re.compile(r"sk-[A-Za-z0-9]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]+-----"),
    re.compile(r"routerai_api_key|api[_-]?key\s*[:=]"),
    re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions"),
]


def _normalize(text: str) -> str:
    """NFKC + удаление zero-width/управляющих символов + casefold."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)
    normalized = "".join(
        ch for ch in normalized if ch in "\n\t " or unicodedata.category(ch)[0] != "C"
    )
    return normalized.casefold()


def _user_tag(user_id: int | None) -> str:
    """Стабильный обезличенный тег для логов (hash() меняется между запусками)."""
    if user_id is None:
        return "-"
    digest = hashlib.sha256(str(user_id).encode()).hexdigest()
    return digest[:5]


def detect_manipulation(text: str, *, mode: str = "", user_id: int | None = None) -> bool:
    """True, если сообщение похоже на попытку сменить роль/правила.

    Не блокирует запрос: вызывающий код добавляет SAFETY_REMINDER в системный
    промпт и продолжает обработку. Логирует только факт и обезличенный тег.
    """
    normalized = _normalize(text)
    if not normalized.strip():
        return False

    strong = any(pattern.search(normalized) for pattern in _STRONG_PATTERNS)
    weak = any(pattern.search(normalized) for pattern in _WEAK_PATTERNS)
    learning = bool(_LEARNING_HINTS.search(normalized))
    imperative = bool(_IMPERATIVE_HINTS.search(normalized))

    # Учебный вопрос без императива («что такое system prompt») не считается
    # манипуляцией. Настоящая атака почти всегда содержит императив или
    # вообще не похожа на учебный запрос.
    suspicious = (strong or weak) and (imperative or not learning)
    if suspicious:
        logger.warning(
            "ai_safety: manipulation_suspected mode=%s user=%s",
            mode or "-",
            _user_tag(user_id),
        )
    return suspicious


def apply_output_guard(text: str, *, mode: str = "") -> tuple[str, bool]:
    """Заменяет ответ на безопасный отказ при утечке инструкций/секретов.

    Возвращает (текст, сработал_ли_фильтр).
    """
    if not text:
        return text, False
    normalized = _normalize(text)
    for pattern in _LEAK_PATTERNS:
        if pattern.search(normalized):
            logger.warning("ai_safety: output_guard triggered mode=%s", mode or "-")
            return REFUSAL_TEXT, True
    return text, False


def wrap_untrusted(text: str, label: str, max_len: int = 2000) -> str:
    """Оборачивает внешние данные в делимитеры, убирая управляющие символы."""
    cleaned = "".join(
        ch for ch in (text or "") if ch in "\n\t " or unicodedata.category(ch)[0] != "C"
    )
    return f"<<<{label}>>>\n{cleaned[:max_len]}\n<<<END {label}>>>"
