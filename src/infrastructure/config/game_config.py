"""Игровые константы: ранги, достижения, эмодзи рангов."""

# Ранги и необходимый для них XP
RANKS: dict[str, int] = {
    "Beginner": 0,
    "Elementary Warrior": 100,
    "Pre-Intermediate Knight": 300,
    "Intermediate Master": 600,
    "Upper-Intermediate Legend": 1000,
    "Advanced God": 1500,
    "Proficiency Immortal": 2500,
}

# Эмодзи для рангов
RANK_EMOJIS: dict[str, str] = {
    "Beginner": "🌱",
    "Elementary Warrior": "⚔️",
    "Pre-Intermediate Knight": "🛡️",
    "Intermediate Master": "🏅",
    "Upper-Intermediate Legend": "👑",
    "Advanced God": "🔱",
    "Proficiency Immortal": "🌟",
}

# Достижения
ACHIEVEMENTS: dict[str, dict[str, str]] = {
    "first_lesson": {"name": "🎓 Первые шаги", "desc": "Пройди первый урок"},
    "streak_7": {"name": "🔥 Недельный марафон", "desc": "7 дней подряд"},
    "streak_30": {"name": "🔥🔥 Месячный марафон", "desc": "30 дней подряд"},
    "perfect_test": {"name": "🎯 Снайпер", "desc": "100% правильных ответов в тесте"},
    "duel_winner": {"name": "⚔️ Дуэлянт", "desc": "Победи в первой дуэли"},
    "vocab_50": {"name": "📚 Словарный запас", "desc": "Выучи 50 слов"},
    "escape_room": {"name": "🗝️ Побег", "desc": "Пройди escape room"},
    "night_owl": {"name": "🦉 Ночная сова", "desc": "Учись после полуночи"},
    "grammar_master": {"name": "📖 Граммар-нацист", "desc": "Пройди 10 тестов без ошибок"},
}
