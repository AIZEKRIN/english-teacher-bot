"""Совместимый реэкспорт доменных констант.

Источник правды — src/domain/rank_config.py; инфраструктура может зависеть
от домена, но не наоборот.
"""

from src.domain.rank_config import ACHIEVEMENTS, RANK_EMOJIS, RANKS

__all__ = ["ACHIEVEMENTS", "RANK_EMOJIS", "RANKS"]
