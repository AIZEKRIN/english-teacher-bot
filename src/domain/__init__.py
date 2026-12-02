from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class User:
    user_id: int
    username: str | None = None
    full_name: str | None = None
    xp: int = 0
    rank: str = "Новичок"
    streak: int = 0
    max_streak: int = 0
    last_activity: datetime | None = None
    created_at: datetime | None = None
    total_correct: int = 0
    total_questions: int = 0

    @property
    def accuracy(self) -> float:
        if self.total_questions == 0:
            return 0.0
        return self.total_correct / self.total_questions


@dataclass
class Lesson:
    id: int | None = None
    title: str = ""
    content: str = ""
    level: str = ""
    category: str = ""
    order_num: int = 0
    created_at: datetime | None = None


@dataclass
class Test:
    id: int | None = None
    lesson_id: int = 0
    question: str = ""
    options: list[str] = field(default_factory=list)
    correct: int = 0
    explanation: str = ""
    difficulty: str = "medium"


@dataclass
class Duel:
    id: int | None = None
    player1_id: int = 0
    player2_id: int | None = None
    status: str = "waiting"  # waiting, active, finished
    questions: list[dict[str, Any]] = field(default_factory=list)
    p1_answers: list[Any] = field(default_factory=list)
    p2_answers: list[Any] = field(default_factory=list)
    p1_score: int = 0
    p2_score: int = 0
    winner_id: int | None = None
    created_at: datetime | None = None

    @property
    def is_finished(self) -> bool:
        return self.status == "finished"


@dataclass
class VocabularyWord:
    id: int | None = None
    user_id: int = 0
    word: str = ""
    translation: str = ""
    context: str | None = None
    next_review: datetime | None = None
    interval: int = 1
    repetitions: int = 0
    ease_factor: float = 2.5
    created_at: datetime | None = None


@dataclass
class DailyQuest:
    id: int | None = None
    user_id: int = 0
    quest_type: str = ""
    description: str = ""
    target: int = 1
    current: int = 0
    completed: bool = False
    reward_xp: int = 50
    date: datetime | None = None
    created_at: datetime | None = None


@dataclass
class Tournament:
    id: int | None = None
    name: str = ""
    description: str = ""
    start_date: datetime | None = None
    end_date: datetime | None = None
    status: str = "upcoming"  # upcoming, active, finished
    reward_xp: int = 100
    created_at: datetime | None = None


@dataclass
class TournamentParticipant:
    id: int | None = None
    tournament_id: int = 0
    user_id: int = 0
    score: int = 0
    joined_at: datetime | None = None


@dataclass
class Achievement:
    id: int | None = None
    user_id: int = 0
    achievement_type: str = ""
    title: str = ""
    description: str = ""
    unlocked_at: datetime | None = None


@dataclass
class ActivityLog:
    id: int | None = None
    user_id: int = 0
    activity_type: str = ""
    details: str | None = None
    created_at: datetime | None = None


@dataclass
class UserProgress:
    id: int | None = None
    user_id: int = 0
    lesson_id: int = 0
    completed: bool = False
    score: int = 0
    completed_at: datetime | None = None


@dataclass
class UserEscape:
    id: int | None = None
    user_id: int = 0
    room_id: int = 0
    status: str = "in_progress"
    hints_used: int = 0
    completed_at: datetime | None = None


@dataclass
class CoopEscape:
    id: int | None = None
    room_id: int = 0
    player1_id: int = 0
    player2_id: int | None = None
    status: str = "waiting"
    current_puzzle: int = 0
    created_at: datetime | None = None


@dataclass
class GrammarQuizResult:
    id: int | None = None
    user_id: int = 0
    score: int = 0
    total: int = 0
    personality: str = ""
    taken_at: datetime | None = None


@dataclass
class UserMistake:
    id: int | None = None
    user_id: int = 0
    word: str = ""
    correct_form: str = ""
    context: str | None = None
    created_at: datetime | None = None


__all__ = [
    "User",
    "Lesson",
    "Test",
    "Duel",
    "VocabularyWord",
    "DailyQuest",
    "Tournament",
    "TournamentParticipant",
    "Achievement",
    "ActivityLog",
    "UserProgress",
    "UserEscape",
    "CoopEscape",
    "GrammarQuizResult",
    "UserMistake",
]