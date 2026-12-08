"""Транзакции Telegram Stars (XTR): защита от двойных списаний."""
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column

from src.infrastructure.db.base import Base


class PaymentORM(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int]
    # Уникальный id платежа от Telegram — главный ключ идемпотентности.
    telegram_charge_id: Mapped[str] = mapped_column(unique=True)
    invoice_payload: Mapped[str] = mapped_column(unique=True)
    amount_stars: Mapped[int]
    days: Mapped[int]
    status: Mapped[str] = mapped_column(default="paid")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    def __repr__(self) -> str:
        return f"<Payment(user={self.user_id}, stars={self.amount_stars}, charge='{self.telegram_charge_id}')>"
