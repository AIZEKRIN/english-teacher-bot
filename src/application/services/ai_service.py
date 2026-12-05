from typing import Dict, List, Optional

from src.application.services.ai_pricing_service import AIPricingService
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
        # Kill-switch: дневной бюджет ИИ (₽). Админов не ограничиваем.
        budget = getattr(self._settings, "ai_daily_budget_rub", 0.0)
        if budget > 0 and user_id not in self._settings.admin_ids:
            from datetime import UTC, datetime

            now = datetime.now(UTC)
            today_start = datetime(now.year, now.month, now.day, tzinfo=UTC)
            totals = await self._uow.ai_usage.totals_since(today_start)
            if totals["cost_rub"] >= budget:
                raise RuntimeError(
                    "Дневной лимит расходов на ИИ достигнут. Попробуй завтра 🙏"
                )
        async with self._uow:
            row = await self._uow.ai_usage.get_today(user_id)
            used = row.requests if row else 0
            limit = self._settings.ai_free_daily_requests
            if user_id in self._settings.admin_ids:
                limit = self._settings.ai_premium_daily_requests
            else:
                # Premium-РїРѕРґРїРёСЃРєР° (СЂСѓС‡РЅР°СЏ РІС‹РґР°С‡Р° РёР»Рё РѕРїР»Р°С‚Р° Stars) СЂР°СЃС€РёСЂСЏРµС‚ РєРІРѕС‚Сѓ.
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
                    f"Р”РЅРµРІРЅРѕР№ Р»РёРјРёС‚ AI РёСЃС‡РµСЂРїР°РЅ: {limit} Р·Р°РїСЂРѕСЃРѕРІ. РџРѕРїСЂРѕР±СѓР№ Р·Р°РІС‚СЂР°."
                )

    async def record_success(
        self,
        user_id: int,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        model: str | None = None,
    ) -> None:
        """РЎРїРёСЃР°РЅРёРµ РєРІРѕС‚С‹. Р’С‹Р·С‹РІР°РµС‚СЃСЏ РїРѕСЃР»Рµ РЈРЎРџР•РЁРќРћР™ РѕС‚РїСЂР°РІРєРё РѕС‚РІРµС‚Р° РїРѕР»СЊР·РѕРІР°С‚РµР»СЋ,
        С‡С‚РѕР±С‹ РЅРµ СЃРїРёСЃС‹РІР°С‚СЊ Р·Р°РїСЂРѕСЃ, РµСЃР»Рё РґРѕСЃС‚Р°РІРєР° СЃРѕРѕР±С‰РµРЅРёСЏ СѓРїР°Р»Р°."""
        await self._record_success(
            user_id, input_tokens=input_tokens, output_tokens=output_tokens, model=model
        )

    async def record_tts(self, user_id: int, chars: int) -> None:
        """РЈС‡С‘С‚ РѕР·РІСѓС‡РєРё (СЃРёРјРІРѕР»С‹ + СЃС‚РѕРёРјРѕСЃС‚СЊ). РќРµ СЃРїРёСЃС‹РІР°РµС‚ РєРІРѕС‚Сѓ Р·Р°РїСЂРѕСЃРѕРІ."""
        if self._uow is None or chars <= 0:
            return
        pricing = AIPricingService(self._uow)
        model = self._settings.routerai_tts_model if self._settings else "hexgrad/kokoro-82m"
        cost = await pricing.tts_cost(model, chars)
        async with self._uow:
            await self._uow.ai_usage.add_tts_usage(user_id, chars, cost_rub=cost)

    async def _record_success(
        self,
        user_id: int,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        model: str | None = None,
    ) -> None:
        if self._uow is None:
            return
        pricing = AIPricingService(self._uow)
        cost = await pricing.chat_cost(model, input_tokens, output_tokens)
        async with self._uow:
            await self._uow.ai_usage.increment(
                user_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                model=model,
                cost_rub=cost,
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
                "[РљРѕРЅС‚РµРєСЃС‚ СѓС‡РµРЅРёРєР° вЂ” Р°РґР°РїС‚РёСЂСѓР№ СЃР»РѕР¶РЅРѕСЃС‚СЊ]\n"
                f"{learner_context}\n\nР—Р°РїСЂРѕСЃ:\n{message}"
            )
        if user_id is not None:
            await self._check_quota(user_id)
        method = getattr(self._client, "free_chat_with_usage", None)
        if method is None:
            return await self._client.free_chat(message, history)
        result = await method(message, history)
        if user_id is not None:
            if usage is not None:
                # РћС‚Р»РѕР¶РµРЅРЅРѕРµ СЃРїРёСЃР°РЅРёРµ: С…РµРЅРґР»РµСЂ РІС‹Р·РѕРІРµС‚ record_success РїРѕСЃР»Рµ РѕС‚РїСЂР°РІРєРё.
                usage["input_tokens"] = result.get("input_tokens", 0)
                usage["output_tokens"] = result.get("output_tokens", 0)
                usage["model"] = result.get("model")
            else:
                await self._record_success(
                    user_id,
                    input_tokens=result.get("input_tokens", 0),
                    output_tokens=result.get("output_tokens", 0),
                    model=result.get("model"),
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
            text = f"[РљРѕРЅС‚РµРєСЃС‚ СѓС‡РµРЅРёРєР°: {learner_context}]\n\n{text}"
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
                usage["model"] = result.get("model")
            else:
                await self._record_success(
                    user_id,
                    input_tokens=result.get("input_tokens", 0),
                    output_tokens=result.get("output_tokens", 0),
                    model=result.get("model"),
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
            "в• Р—Р°РєР°Р· РІ РєР°С„Рµ": "РўС‹ вЂ” Р±Р°СЂРёСЃС‚Р°. РЇ С…РѕС‡Сѓ Р·Р°РєР°Р·Р°С‚СЊ РєРѕС„Рµ. РќР°С‡РЅРё РґРёР°Р»РѕРі.",
            "рџ’ј Р”РµР»РѕРІР°СЏ РІСЃС‚СЂРµС‡Р°": "РўС‹ вЂ” РґРµР»РѕРІРѕР№ РїР°СЂС‚РЅС‘СЂ. РњС‹ РІСЃС‚СЂРµС‡Р°РµРјСЃСЏ РѕР±СЃСѓРґРёС‚СЊ РїСЂРѕРµРєС‚. РќР°С‡РЅРё РґРёР°Р»РѕРі.",
            "рџЋ¤ РРЅС‚РµСЂРІСЊСЋ": "РўС‹ вЂ” HR-РјРµРЅРµРґР¶РµСЂ. РџСЂРѕРІРѕРґСЊ СЃРѕ РјРЅРѕР№ СЃРѕР±РµСЃРµРґРѕРІР°РЅРёРµ. РќР°С‡РЅРё СЃ РїРµСЂРІРѕРіРѕ РІРѕРїСЂРѕСЃР°.",
        }
        prompt = prompts.get(scene, "РўС‹ вЂ” СЃРѕР±РµСЃРµРґРЅРёРє. РќР°С‡РЅРё РґРёР°Р»РѕРі.")
        if learner_context:
            prompt += "\n\nРђРґР°РїС‚РёСЂСѓР№ СЃР»РѕР¶РЅРѕСЃС‚СЊ: " + learner_context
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
                usage["model"] = result.get("model")
            else:
                await self._record_success(
                    user_id,
                    input_tokens=result.get("input_tokens", 0),
                    output_tokens=result.get("output_tokens", 0),
                    model=result.get("model"),
                )
        return result["text"]
