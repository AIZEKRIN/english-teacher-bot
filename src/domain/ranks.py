"""Доменная логика рангов (чистые функции, без БД и Telegram)."""

from src.infrastructure.config.game_config import RANKS, RANK_EMOJIS


def get_rank_by_xp(xp: int) -> str:
    """Возвращает ранг, соответствующий количеству XP."""
    current_rank = "Beginner"
    for rank, req_xp in sorted(RANKS.items(), key=lambda x: x[1]):
        if xp >= req_xp:
            current_rank = rank
    return current_rank


def get_rank_emoji(rank: str) -> str:
    """Возвращает эмодзи ранга."""
    return RANK_EMOJIS.get(rank, "🌱")


def get_next_rank(xp: int) -> tuple[str, int] | None:
    """Возвращает (название, требуемый XP) следующего ранга или None, если ранг максимальный."""
    for rank, req_xp in sorted(RANKS.items(), key=lambda x: x[1]):
        if req_xp > xp:
            return rank, req_xp
    return None
