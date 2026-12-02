from typing import Dict, List, Optional

from src.application.unit_of_work import UnitOfWork
from src.infrastructure.ai.ai_client import AIClient
from src.infrastructure.config.settings import Settings


class AIService:
    """AI functions with per-user daily quota and successful-request tracking."""

    def __init__(
        self,
        ai_client: AIClient,
        uow: UnitOfWork | None = None,
        settings: Settings | None = None,
    ):
        self._client = ai_client
        self._uow = uow
        self._settings = settings

    async def _check_quota(self, user_id: int) -> None:
        if self._uow is None or self._settings is None:
            return
        async with self._uow:
            row = await self._uow.ai_usage.get_today(user_id)
            used = row.requests if row else 0
            limit = self._settings.ai_free_daily_requests
            if user_id in self._settings.admin_ids:
                limit = self._settings.ai_premium_daily_requests
            else:
                # Premium-подписка (ручная выдача или оплата Stars) расширяет квоту.
                user = await self._uow.users.get_by_telegram_id(user_id)
                if user is not None and user.is_premium:
                    until = user.premium_until
                    if until is None:
                        limit = self._settings.ai_premium_daily_requests
                    else:
                        from datetime import UTC, datetime

                        if until.tzinfo is None:
                            until = until.replace(tzinfo=UTC)
                        if until > datetime.now(UTC):
                            limit = self._settings.ai_premium_daily_requests
            if used >= limit:
                raise RuntimeError(
                    f"Дневной лимит AI исчерпан: {limit} запросов. Попробуй завтра."
                )

    async def record_success(
        self,
        user_id: int,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        """Списание квоты. Вызывается после УСПЕШНОЙ отправки ответа пользователю,
        чтобы не списывать запрос, если доставка сообщения упала."""
        await self._record_success(
            user_id, input_tokens=input_tokens, output_tokens=output_tokens
        )

    async def _record_success(
        self,
        user_id: int,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        if self._uow is None:
            return
        async with self._uow:
            await self._uow.ai_usage.increment(
                user_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

    async def chat(
        self,
        message: str,
        history: Optional[List[Dict]] = None,
        learner_context: str | None = None,
        user_id: int | None = None,
        usage: dict | None = None,
    ) -> str:
        if learner_context:
            message = (
                "[Контекст ученика — адаптируй сложность]\n"
                f"{learner_context}\n\nЗапрос:\n{message}"
            )
        if user_id is not None:
            await self._check_quota(user_id)
        method = getattr(self._client, "free_chat_with_usage", None)
        if method is None:
            return await self._client.free_chat(message, history)
        result = await method(message, history)
        if user_id is not None:
            if usage is not None:
                # Отложенное списание: хендлер вызовет record_success после отправки.
                usage["input_tokens"] = result.get("input_tokens", 0)
                usage["output_tokens"] = result.get("output_tokens", 0)
            else:
                await self._record_success(
                    user_id,
                    input_tokens=result.get("input_tokens", 0),
                    output_tokens=result.get("output_tokens", 0),
                )
        return result["text"]

    async def check_essay(
        self,
        text: str,
        learner_context: str | None = None,
        user_id: int | None = None,
        usage: dict | None = None,
    ) -> str:
        if learner_context:
            text = f"[Контекст ученика: {learner_context}]\n\n{text}"
        if user_id is not None:
            await self._check_quota(user_id)
        method = getattr(self._client, "check_essay_with_usage", None)
        if method is None:
            return await self._client.check_essay(text)
        result = await method(text)
        if user_id is not None:
            if usage is not None:
                usage["input_tokens"] = result.get("input_tokens", 0)
                usage["output_tokens"] = result.get("output_tokens", 0)
            else:
                await self._record_success(
                    user_id,
                    input_tokens=result.get("input_tokens", 0),
                    output_tokens=result.get("output_tokens", 0),
                )
        return result["text"]

    async def roleplay(
        self,
        scene: str,
        user_message: str,
        history: Optional[List[Dict]] = None,
        learner_context: str | None = None,
        user_id: int | None = None,
        usage: dict | None = None,
    ) -> str:
        prompts = {
            "☕ Заказ в кафе": "Ты — бариста. Я хочу заказать кофе. Начни диалог.",
            "💼 Деловая встреча": "Ты — деловой партнёр. Мы встречаемся обсудить проект. Начни диалог.",
            "🎤 Интервью": "Ты — HR-менеджер. Проводь со мной собеседование. Начни с первого вопроса.",
        }
        prompt = prompts.get(scene, "Ты — собеседник. Начни диалог.")
        if learner_context:
            prompt += "\n\nАдаптируй сложность: " + learner_context
        if user_id is not None:
            await self._check_quota(user_id)
        method = getattr(self._client, "roleplay_with_usage", None)
        if method is None:
            return await self._client.roleplay(prompt, user_message, history)
        result = await method(prompt, user_message, history)
        if user_id is not None:
            if usage is not None:
                usage["input_tokens"] = result.get("input_tokens", 0)
                usage["output_tokens"] = result.get("output_tokens", 0)
            else:
                await self._record_success(
                    user_id,
                    input_tokens=result.get("input_tokens", 0),
                    output_tokens=result.get("output_tokens", 0),
                )
        return result["text"]
