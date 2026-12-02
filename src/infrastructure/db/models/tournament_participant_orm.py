from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class TournamentParticipantORM(Base):
    __tablename__ = "tournament_participants"

    tournament_id: Mapped[int] = mapped_column(
        ForeignKey("tournaments.id"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id"), primary_key=True
    )
    score: Mapped[int] = mapped_column(default=0)

    def __repr__(self) -> str:
        return f"<TournamentParticipant(tournament_id={self.tournament_id}, user_id={self.user_id})>"
