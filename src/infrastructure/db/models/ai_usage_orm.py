from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class AIUsageORM(Base):
    __tablename__ = "ai_usage"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    day: Mapped[datetime] = mapped_column(DateTime, index=True)
    requests: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    # Учёт расходов: модель чата, символы TTS и стоимость в рублях.
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    tts_chars: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cost_rub: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
