"""🚀 Онбординг: первый вау за 60 секунд + раскрытие всех возможностей."""
from __future__ import annotations

import logging
import os
import tempfile
from html import escape as html_escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from dishka.integrations.aiogram import FromDishka

from src.application.services import onboarding_service as ob
from src.application.services.pronunciation_service import compare_pronunciation, phrase_translation
from src.application.services.user_service import UserService
from src.infrastructure.voice.stt_service import STTService
from src.infrastructure.voice.tts_service import TTSService
from src.infrastructure.voice.utils import to_wav_16k
from src.presentation.keyboards import main_menu

logger = logging.getLogger(__name__)
router = Router(name="onboarding")

DEMO_PHRASE = "I thought the thought through."


class OnboardingFSM(StatesGroup):
    demo_voice = State()


def _safe_unlink(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


@router.callback_query(F.data == "ob:demo")
async def ob_demo(callback: CallbackQuery, state: FSMContext, tts_service: FromDishka[TTSService]) -> None:
    await callback.answer()
    await state.set_state(OnboardingFSM.demo_voice)
    await callback.message.answer(
        "🎙 <b>Твой первый челлендж!</b>\n\n"
        "Эта скороговорка ломает даже носителей 😄\n\n"
        f"<b>{DEMO_PHRASE}</b>\n\n"
        "1️⃣ Послушай эталон 👇\n2️⃣ Запиши голосовое — я оценю произношение!",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🌐 Перевести", callback_data="ob:translate")]]),
        parse_mode="HTML",
    )
    ogg = await tts_service.synthesize(DEMO_PHRASE)
    if ogg:
        try:
            await callback.message.answer_voice(FSInputFile(ogg))
        finally:
            _safe_unlink(ogg)


@router.callback_query(F.data == "ob:translate")
async def ob_demo_translate(callback: CallbackQuery) -> None:
    """Показывает перевод фразы-скороговорки в демо-челлендже."""
    translation = phrase_translation(DEMO_PHRASE)
    if not translation:
        await callback.answer("🤷 Перевод недоступен", show_alert=True)
        return
    text = callback.message.text or ""
    if "🇷🇺 Перевод" in text:
        await callback.answer()
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Перевести", callback_data="ob:translate")],
    ])
    await callback.message.edit_text(
        f"{text}\n\n🇷🇺 <b>Перевод:</b> <i>{html_escape(translation)}</i>",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(OnboardingFSM.demo_voice, F.voice)
async def ob_demo_check(
    message: Message,
    state: FSMContext,
    stt_service: FromDishka[STTService],
    user_service: FromDishka[UserService],
) -> None:
    tg_file = await message.bot.get_file(message.voice.file_id)
    fd, ogg_path = tempfile.mkstemp(suffix=".ogg"); os.close(fd)
    fd, wav_path = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    try:
        await message.bot.download_file(tg_file.file_path, ogg_path)
        if not await to_wav_16k(ogg_path, wav_path):
            await message.answer("⚠️ Не удалось обработать аудио. Попробуй ещё раз!")
            return
        recognized, _ = await stt_service.transcribe(wav_path)
    finally:
        _safe_unlink(ogg_path)
        _safe_unlink(wav_path)
    if not recognized:
        await message.answer("🤷 Не расслышал — запиши ещё раз, говори чётче!")
        return

    result = compare_pronunciation(DEMO_PHRASE, recognized)
    await state.clear()
    uow = user_service._uow
    await ob.set_stage(uow, message.from_user.id, ob.STAGE_DEMO)
    await user_service.award_xp(message.from_user.id, 10)

    lines = [
        f"{result.emoji} <b>{result.score}/10 — вот это да!</b>",
        f"🎙 Услышал: <i>{html_escape(result.recognized)}</i>",
    ]
    if result.problem_words:
        pairs = ", ".join(f"{html_escape(e)}→«{html_escape(r)}»" for e, r in result.problem_words[:3])
        lines.append(f"🔍 Трудные слова: {pairs}")
    lines += [
        "",
        "⭐ +10 XP за смелость!",
        "",
        "🔥 <b>Так я работаю каждый день:</b> тренирую произношение, "
        "объясняю ошибки на русском, веду по урокам под твой уровень.",
        "",
        "Чтобы задания были точно по силам — быстрая диагностика (2 мин):",
    ]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧭 Определить мой уровень", callback_data="assessment:start")],
        [InlineKeyboardButton(text="Позже, сразу к урокам →", callback_data="ob:skip_test")],
    ])
    await message.answer("\n".join(lines), reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "ob:skip_test")
async def ob_skip_test(callback: CallbackQuery, user_service: FromDishka[UserService]) -> None:
    await callback.answer()
    uow = user_service._uow
    await ob.set_stage(uow, callback.from_user.id, ob.STAGE_TESTED)
    await callback.message.answer(
        "Окей! Начнём с уровня A2 и подстроимся по ответам.\n\n"
        "📚 Твой первый шаг — урок. Нажми «📚 Уроки»!",
        reply_markup=main_menu(ob.STAGE_TESTED),
    )


@router.callback_query(F.data == "ob:full")
async def ob_full_menu(callback: CallbackQuery, user_service: FromDishka[UserService]) -> None:
    await callback.answer()
    uow = user_service._uow
    await ob.set_stage(uow, callback.from_user.id, ob.STAGE_GRADUATE)
    await callback.message.answer(
        "✨ <b>Все возможности открыты!</b>\n\n"
        "🎯 Дуэли — PvP-баттлы знаний\n"
        "🏆 Турниры — недельные призы\n"
        "👑 Лига Чемпионов — элита недели\n"
        "🧠 Knowledge Map — карта твоих знаний\n"
        "🗝 Escape Room, 🎵 Песни, 🧩 Квиз — игры с XP",
        reply_markup=main_menu(ob.STAGE_GRADUATE),
        parse_mode="HTML",
    )


@router.message(F.text == "✨ Все возможности")
async def ob_full_menu_text(message: Message, user_service: FromDishka[UserService]) -> None:
    uow = user_service._uow
    await ob.set_stage(uow, message.from_user.id, ob.STAGE_GRADUATE)
    await message.answer(
        "✨ <b>Все возможности открыты!</b> Пользуйся всем меню 👇",
        reply_markup=main_menu(ob.STAGE_GRADUATE),
        parse_mode="HTML",
    )
