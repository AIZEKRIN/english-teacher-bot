"""🎙 Проверка произношения: эталон голосом → юзер читает → оценка + XP."""
from __future__ import annotations

import logging
import os
import tempfile
from html import escape as html_escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services.assessment_service import AssessmentService
from src.application.services.pronunciation_service import (
    compare_pronunciation,
    phrase_translation,
    pick_phrase,
)
from src.application.services.user_service import UserService
from src.infrastructure.voice.stt_service import STTService
from src.infrastructure.voice.tts_service import TTSService
from src.infrastructure.voice.utils import to_wav_16k
from src.presentation.keyboards import main_menu

logger = logging.getLogger(__name__)
router = Router(name="pronunciation")


class PronunciationFSM(StatesGroup):
    waiting_voice = State()


NAV_BUTTONS = {
    "🔙 Назад", "❌ Отмена", "📚 Уроки", "🧠 Словарь", "🤖 AI-чат", "🎯 Дуэли",
    "🗝️ Escape Room", "🧩 Грамматика-квиз", "🎵 Песни", "👤 Профиль",
    "🏆 Турниры", "🏆 Топ", "🧭 Мой уровень", "🧠 Knowledge Map", "📊 Прогресс",
    "⭐ Купить Premium", "🎙 Произношение", "🔗 Пригласить друга",
}


def _safe_unlink(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


async def _send_phrase(message: Message, state: FSMContext, tts: TTSService, level: str) -> None:
    data = await state.get_data()
    phrase = pick_phrase(level, exclude=data.get("phrase"))
    await state.set_state(PronunciationFSM.waiting_voice)
    await state.update_data(phrase=phrase, attempts=0)
    await message.answer(
        "🎙 <b>Проверка произношения</b>\n\nПрочитай фразу вслух:\n\n"
        f"<b>{html_escape(phrase)}</b>\n\n"
        "Сначала послушай эталон 👇, затем отправь голосовое сообщение.",
        parse_mode="HTML",
    )
    ogg = await tts.synthesize(phrase)
    if ogg:
        try:
            await message.answer_voice(FSInputFile(ogg))
        except Exception as exc:
            logger.warning("PRON: эталон не отправлен: %s", exc)
        finally:
            _safe_unlink(ogg)


@router.message(F.text == "🎙 Произношение")
async def pronunciation_start(
    message: Message,
    state: FSMContext,
    tts_service: FromDishka[TTSService],
    assessment_service: FromDishka[AssessmentService],
) -> None:
    profile = await assessment_service.get_profile(message.from_user.id)
    level = profile.cefr_level if profile else "A2"
    if level in ("C1", "C2"):
        level = "B2"
    await _send_phrase(message, state, tts_service, level)


@router.message(PronunciationFSM.waiting_voice, F.text == "🔙 Назад")
async def pronunciation_back(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("👋 Главное меню.", reply_markup=main_menu())
@router.message(PronunciationFSM.waiting_voice, F.voice)
async def pronunciation_check(
    message: Message,
    state: FSMContext,
    stt_service: FromDishka[STTService],
    user_service: FromDishka[UserService],
) -> None:
    data = await state.get_data()
    phrase = data.get("phrase")
    if not phrase:
        await state.clear()
        await message.answer("Начни заново: 🎙 Произношение", reply_markup=main_menu())
        return

    tg_file = await message.bot.get_file(message.voice.file_id)
    fd, ogg_path = tempfile.mkstemp(suffix=".ogg"); os.close(fd)
    fd, wav_path = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    try:
        await message.bot.download_file(tg_file.file_path, ogg_path)
        if not await to_wav_16k(ogg_path, wav_path):
            await message.answer("⚠️ Не удалось обработать аудио. Попробуй ещё раз.")
            return
        recognized, _source = await stt_service.transcribe(wav_path)
    finally:
        _safe_unlink(ogg_path)
        _safe_unlink(wav_path)

    if not recognized:
        await message.answer("🤷 Не расслышал. Говори чётче и попробуй ещё раз (или 🔙 Назад).")
        return

    result = compare_pronunciation(phrase, recognized)
    lines = [
        f"{result.emoji} <b>Оценка: {result.score}/10</b> — {result.verdict}",
        "",
        f"📖 Эталон: <i>{html_escape(result.expected)}</i>",
        f"🎙 Услышал: <i>{html_escape(result.recognized)}</i>",
    ]
    if result.problem_words:
        pairs = ", ".join(f"<b>{html_escape(e)}</b> → «{html_escape(r)}»" for e, r in result.problem_words[:4])
        lines.append(f"\n🔍 Проблемные слова: {pairs}")
    if result.missed_words:
        lines.append("⏭ Пропущено: " + ", ".join(html_escape(w) for w in result.missed_words[:5]))

    xp = max(0, result.score)  # 0–10 XP честно по качеству
    if xp > 0:
        await user_service.award_xp(message.from_user.id, xp)
        lines.append(f"\n⭐ +{xp} XP")
    # Speaking-mastery в Knowledge Map: оценка >=7 считается успешной попыткой.
    try:
        from src.application.services.adaptive_learning_service import AdaptiveLearningService
        await AdaptiveLearningService(user_service._uow).record_skill_answer(
            message.from_user.id, "speaking", result.score >= 7
        )
    except Exception:
        pass
    # Квест дня «потренируй произношение».
    try:
        from src.application.services.engagement_service import EngagementService
        finished = await EngagementService(user_service._uow).record_quest_progress(message.from_user.id, "pronunciation")
        for f in finished:
            lines.append(f"🎯 Квест выполнен! {f['description']} — +{f['reward_xp']} XP")
    except Exception:
        pass
    lines.append("\nПовтори голосом эту же фразу или выбери следующую 👇")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➡️ Следующая фраза", callback_data="pron:next")],
        [InlineKeyboardButton(text="🔊 Повторить эталон", callback_data="pron:repeat")],
        [InlineKeyboardButton(text="🌐 Перевести", callback_data="pron:translate")],
    ])
    await message.answer("\n".join(lines), reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "pron:next")
async def pronunciation_next(
    callback,
    state: FSMContext,
    tts_service: FromDishka[TTSService],
    assessment_service: FromDishka[AssessmentService],
) -> None:
    await callback.answer()
    profile = await assessment_service.get_profile(callback.from_user.id)
    level = profile.cefr_level if profile else "A2"
    if level in ("C1", "C2"):
        level = "B2"
    await _send_phrase(callback.message, state, tts_service, level)


@router.callback_query(F.data == "pron:start")
async def pronunciation_start_cb(
    callback,
    state: FSMContext,
    tts_service: FromDishka[TTSService],
    assessment_service: FromDishka[AssessmentService],
) -> None:
    """Старт тренажёра произношения из кнопки (план дня/напоминание)."""
    await callback.answer()
    profile = await assessment_service.get_profile(callback.from_user.id)
    level = profile.cefr_level if profile else "A2"
    if level in ("C1", "C2"):
        level = "B2"
    await _send_phrase(callback.message, state, tts_service, level)


@router.callback_query(F.data == "pron:repeat")
async def pronunciation_repeat(callback, state: FSMContext, tts_service: FromDishka[TTSService]) -> None:
    await callback.answer()
    data = await state.get_data()
    phrase = data.get("phrase")
    if not phrase:
        return
    ogg = await tts_service.synthesize(phrase)
    if ogg:
        try:
            await callback.message.answer_voice(FSInputFile(ogg))
        finally:
            _safe_unlink(ogg)


@router.callback_query(F.data == "pron:translate")
async def pronunciation_translate(callback, state: FSMContext) -> None:
    """Показывает русский перевод фразы-эталона, дописывая его в сообщение."""
    data = await state.get_data()
    phrase = data.get("phrase")
    translation = phrase_translation(phrase) if phrase else None
    if not translation:
        await callback.answer("🤷 Перевод для этой фразы недоступен", show_alert=True)
        return
    text = callback.message.text or ""
    if "🇷🇺 Перевод" in text:
        await callback.answer()  # перевод уже показан — не дублируем
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➡️ Следующая фраза", callback_data="pron:next")],
        [InlineKeyboardButton(text="🔊 Повторить эталон", callback_data="pron:repeat")],
    ])
    await callback.message.edit_text(
        f"{text}\n\n🇷🇺 <b>Перевод:</b> <i>{html_escape(translation)}</i>",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(PronunciationFSM.waiting_voice, ~F.text.in_(NAV_BUTTONS))
async def pronunciation_non_voice(message: Message) -> None:
    await message.answer("🎙 Отправь <b>голосовое сообщение</b> с фразой (или 🔙 Назад).", parse_mode="HTML")
