import asyncio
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

from src.application.services.ai_service import AIService
from src.application.services.roleplay_scenes import scene_labels
from src.application.services.user_service import UserService
from src.application.services.vocabulary_service import VocabularyService
from src.infrastructure.voice.stt_service import STTService
from src.infrastructure.voice.tts_service import TTSService
from src.infrastructure.voice.utils import to_wav_16k
from src.presentation.keyboards import ai_menu, back_to_ai_menu_kb, main_menu, roleplay_menu

logger = logging.getLogger(__name__)
router = Router(name="ai_chat")

# Защита от зависания: максимум 3 минуты на ответ ИИ.
AI_TIMEOUT = 180

# Ограничение длины входящего текста: защита от prompt-flood и раздувания контекста.
MAX_CHAT_INPUT = 2000
MAX_ESSAY_INPUT = 4000


class AIChatFSM(StatesGroup):
    free_chat = State()
    roleplay = State()
    essay_check = State()
    save_word = State()


def _clean_markdown(text: str) -> str:
    """Убираем markdown-разметку и экранируем HTML-спецсимволы (<, >, &),
    т.к. в боте HTML parse_mode, а текст приходит от AI (недоверенный)."""
    cleaned = (
        text.replace("**", "")
        .replace("__", "")
        .replace("## ", "")
        .replace("### ", "")
    )
    return html_escape(cleaned, quote=False)


def _make_temp(suffix: str) -> str:
    fd, path = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    return path


def _safe_unlink(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


async def _call_ai(coro, message: Message) -> str | None:
    """Вызвать ИИ с таймаутом. None — если не дождались."""
    try:
        return await asyncio.wait_for(coro, timeout=AI_TIMEOUT)
    except TimeoutError:
        await message.answer(
            "⏳ <b>ИИ думает слишком долго</b> (>3 мин).\n\n"
            "Попробуй ещё раз или переформулируй вопрос покороче.",
            parse_mode="HTML",
        )
        return None
    except Exception as e:
        await message.answer(
            f"⚠️ <b>Ошибка ИИ:</b> {html_escape(str(e)[:200], quote=False)}",
            parse_mode="HTML",
        )
        return None


async def _transcribe_voice(message: Message, stt_service: STTService) -> str | None:
    """Скачивает голосовое из Telegram → WAV 16kHz → STT."""
    if not message.voice:
        return None
    await message.bot.send_chat_action(message.chat.id, "typing")

    tg_file = await message.bot.get_file(message.voice.file_id)
    ogg_path = _make_temp(".ogg")
    wav_path = _make_temp(".wav")
    try:
        await message.bot.download_file(tg_file.file_path, ogg_path)
        ok = await to_wav_16k(ogg_path, wav_path)
        if not ok:
            await message.answer(
                "⚠️ Не удалось конвертировать аудио. Попробуй ещё раз.",
                parse_mode="HTML",
            )
            return None
        text, source = await stt_service.transcribe(wav_path)
        if not text:
            await message.answer(
                "🤷 <b>Не удалось распознать речь.</b>\n\n"
                "💡 Говори чётче и не спеши.",
                parse_mode="HTML",
            )
            return None
        await message.answer(
            f"🎙 <i>Распознано ({html_escape(source, quote=False)}):</i>\n{html_escape(text, quote=False)}",
            parse_mode="HTML",
        )
        return text
    finally:
        _safe_unlink(ogg_path)
        _safe_unlink(wav_path)


async def _send_voice_reply(
    message: Message, text: str, tts_service: TTSService, ai_service: AIService | None = None
) -> None:
    """Синтезирует и отправляет голосовой ответ (если TTS доступен)."""
    ogg_path = await tts_service.synthesize(text)
    if not ogg_path:
        return
    try:
        await message.answer_voice(FSInputFile(ogg_path))
        # Учёт расходов на озвучку (символы, стоимость) — после успешной отправки.
        if ai_service is not None and message.from_user is not None:
            try:
                import re as _re
                chars = len(_re.sub(r"<[^>]+>", "", text)[:600])
                await ai_service.record_tts(message.from_user.id, chars)
            except Exception:
                logger.exception("TTS usage accounting failed")
    except Exception as exc:
        logger.error("voice reply failed: %s", exc)
    finally:
        _safe_unlink(ogg_path)


async def _record_usage(ai_service: AIService, user_id: int, usage: dict) -> None:
    """Списать квоту после успешной отправки. Ошибка учёта не должна ломать ответ."""
    try:
        await ai_service.record_success(
            user_id,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            model=usage.get("model"),
        )
    except Exception:
        logger.exception("AI usage accounting failed for user %s", user_id)


def _ai_answer_kb() -> InlineKeyboardMarkup:
    """Кнопки под ответом ИИ: озвучить, ещё вариант, в словарь."""
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🔊 Озвучить", callback_data="ai:tts"),
        InlineKeyboardButton(text="🔁 Ещё", callback_data="ai:more"),
        InlineKeyboardButton(text="📥 В словарь", callback_data="ai:save"),
    ]])


@router.message(F.text == "🤖 AI-чат")
async def ai_main(message: Message, state: FSMContext, ai_service: FromDishka[AIService]):
    await state.clear()
    try:
        q = await ai_service.quota_status(message.from_user.id)
        quota_line = f"\n\n🔋 Запросов сегодня: <b>{q['remaining']}</b> из {q['limit']}"
    except Exception:
        quota_line = ""
    await message.answer(
        "🤖 <b>AI-чат</b>\n\n"
        "Выбери режим:\n"
        "• <b>Свободный чат</b> — общайся с ИИ на любую тему (можно голосом!)\n"
        "• <b>Ролевая игра</b> — тренируй диалоги в сценках (можно голосом!)\n"
        "• <b>Проверка эссе</b> — отправь текст, получи разбор ошибок"
        f"{quota_line}",
        reply_markup=ai_menu(),
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════
# Свободный чат
# ═══════════════════════════════════════════════
@router.message(F.text == "💬 Свободный чат")
async def free_chat_start(message: Message, state: FSMContext):
    await state.set_state(AIChatFSM.free_chat)
    await state.update_data(history=[])
    await message.answer(
        "💬 <b>Свободный чат</b>\n\n"
        "Пиши текстом или отправляй <b>голосовые</b> — я отвечу!\n"
        "Для выхода нажми <b>🔙 Назад</b>.",
        reply_markup=back_to_ai_menu_kb(),
        parse_mode="HTML",
    )


@router.message(AIChatFSM.free_chat, F.text == "🔙 Назад")
async def free_chat_back(message: Message, state: FSMContext, ai_service: FromDishka[AIService]):
    await state.clear()
    await ai_main(message, state, ai_service)


@router.message(AIChatFSM.free_chat, F.text)
async def free_chat_handler(
    message: Message,
    state: FSMContext,
    ai_service: FromDishka[AIService],
    user_service: FromDishka[UserService],
):
    if len(message.text) > MAX_CHAT_INPUT:
        await message.answer(
            f"⚠️ <b>Слишком длинное сообщение</b> (макс. {MAX_CHAT_INPUT} символов).\n\n"
            "Сократи текст и попробуй ещё раз.",
            parse_mode="HTML",
        )
        return

    data = await state.get_data()
    history = data.get("history", [])

    await message.bot.send_chat_action(message.chat.id, "typing")
    learner_context = await user_service.get_learning_context(message.from_user.id)
    usage: dict = {}
    response = await _call_ai(
        ai_service.chat(message.text, history, learner_context, message.from_user.id, usage=usage),
        message,
    )
    if response is None:
        return

    await message.answer(
        f"🤖 <b>AI:</b>\n\n{_clean_markdown(response)}",
        reply_markup=_ai_answer_kb(),
        parse_mode="HTML",
    )
    # Квота списывается только после успешной отправки ответа.
    await _record_usage(ai_service, message.from_user.id, usage)

    history.append({"role": "user", "content": message.text})
    history.append({"role": "assistant", "content": response})
    history = history[-20:]
    await state.update_data(history=history, last_user=message.text, last_answer=response)


@router.message(AIChatFSM.free_chat, F.voice)
async def free_chat_voice(
    message: Message,
    state: FSMContext,
    stt_service: FromDishka[STTService],
    tts_service: FromDishka[TTSService],
    ai_service: FromDishka[AIService],
    user_service: FromDishka[UserService],
):
    text = await _transcribe_voice(message, stt_service)
    if text is None:
        return

    data = await state.get_data()
    history = data.get("history", [])

    await message.bot.send_chat_action(message.chat.id, "typing")
    learner_context = await user_service.get_learning_context(message.from_user.id)
    usage: dict = {}
    response = await _call_ai(
        ai_service.chat(text, history, learner_context, message.from_user.id, usage=usage),
        message,
    )
    if response is None:
        return

    await message.answer(
        f"🤖 <b>AI:</b>\n\n{_clean_markdown(response)}",
        reply_markup=_ai_answer_kb(),
        parse_mode="HTML",
    )
    await _record_usage(ai_service, message.from_user.id, usage)

    history.append({"role": "user", "content": text})
    history.append({"role": "assistant", "content": response})
    history = history[-20:]
    await state.update_data(history=history, last_user=text, last_answer=response)
    # Дублируем ответ голосом
    await _send_voice_reply(message, response, tts_service, ai_service)


# ═══════════════════════════════════════════════
# Ролевая игра
# ═══════════════════════════════════════════════
@router.message(F.text == "🎭 Ролевая игра")
async def roleplay_start(message: Message, state: FSMContext):
    await message.answer(
        "🎭 <b>Ролевая игра</b>\n\n"
        "Выбери сценарий:",
        reply_markup=roleplay_menu(),
        parse_mode="HTML",
    )


@router.message(F.text.in_(scene_labels()))
async def roleplay_scene(message: Message, state: FSMContext):
    await state.set_state(AIChatFSM.roleplay)
    await state.update_data(scene=message.text, history=[])
    await message.answer(
        f"🎭 <b>Сценарий:</b> {message.text}\n\n"
        "AI начинает диалог... Пиши текстом или отправляй <b>голосовые</b>.\n"
        "Для выхода нажми <b>🔙 Назад</b>.",
        reply_markup=back_to_ai_menu_kb(),
        parse_mode="HTML",
    )


@router.message(AIChatFSM.roleplay, F.text == "🔙 Назад")
async def roleplay_back(message: Message, state: FSMContext, ai_service: FromDishka[AIService]):
    await state.clear()
    await ai_main(message, state, ai_service)


@router.message(AIChatFSM.roleplay, F.text)
async def roleplay_handler(
    message: Message,
    state: FSMContext,
    ai_service: FromDishka[AIService],
    user_service: FromDishka[UserService],
):
    if len(message.text) > MAX_CHAT_INPUT:
        await message.answer(
            f"⚠️ <b>Слишком длинная реплика</b> (макс. {MAX_CHAT_INPUT} символов).\n\n"
            "Сократи её и продолжи диалог.",
            parse_mode="HTML",
        )
        return

    data = await state.get_data()
    scene = data.get("scene", "☕ Заказ в кафе")
    history = data.get("history", [])
    assert message.text is not None
    user_text = message.text

    await message.bot.send_chat_action(message.chat.id, "typing")
    learner_context = await user_service.get_learning_context(message.from_user.id)
    usage: dict = {}
    response = await _call_ai(
        ai_service.roleplay(
            scene, user_text, history, learner_context, message.from_user.id, usage=usage
        ),
        message,
    )
    if response is None:
        return

    await message.answer(
        f"🎭 <b>Персонаж:</b>\n\n{_clean_markdown(response)}",
        reply_markup=_ai_answer_kb(),
        parse_mode="HTML",
    )
    await _record_usage(ai_service, message.from_user.id, usage)

    history.append({"role": "user", "content": user_text})
    history.append({"role": "assistant", "content": response})
    history = history[-20:]
    await state.update_data(history=history, last_user=user_text, last_answer=response)


@router.message(AIChatFSM.roleplay, F.voice)
async def roleplay_voice(
    message: Message,
    state: FSMContext,
    stt_service: FromDishka[STTService],
    tts_service: FromDishka[TTSService],
    ai_service: FromDishka[AIService],
    user_service: FromDishka[UserService],
):
    text = await _transcribe_voice(message, stt_service)
    if text is None:
        return

    data = await state.get_data()
    scene = data.get("scene", "☕ Заказ в кафе")
    history = data.get("history", [])

    await message.bot.send_chat_action(message.chat.id, "typing")
    learner_context = await user_service.get_learning_context(message.from_user.id)
    usage: dict = {}
    response = await _call_ai(
        ai_service.roleplay(
            scene, text, history, learner_context, message.from_user.id, usage=usage
        ),
        message,
    )
    if response is None:
        return

    await message.answer(
        f"🎭 <b>Персонаж:</b>\n\n{_clean_markdown(response)}",
        reply_markup=_ai_answer_kb(),
        parse_mode="HTML",
    )
    await _record_usage(ai_service, message.from_user.id, usage)

    history.append({"role": "user", "content": text})
    history.append({"role": "assistant", "content": response})
    history = history[-20:]
    await state.update_data(history=history, last_user=text, last_answer=response)
    await _send_voice_reply(message, response, tts_service, ai_service)


# ═══════════════════════════════════════════════
# Проверка эссе (только текст — голосовые не имеет смысла)
# ═══════════════════════════════════════════════
@router.message(F.text == "✍️ Проверка эссе")
async def essay_start(message: Message, state: FSMContext):
    await state.set_state(AIChatFSM.essay_check)
    await message.answer(
        "✍️ <b>Проверка эссе</b>\n\n"
        "Отправь текст на английском — я разберу ошибки, оценю грамматику и предложу улучшения.\n\n"
        "Для отмены нажми <b>🔙 Назад</b>.",
        reply_markup=back_to_ai_menu_kb(),
        parse_mode="HTML",
    )


@router.message(AIChatFSM.essay_check, F.text == "🔙 Назад")
async def essay_back(message: Message, state: FSMContext, ai_service: FromDishka[AIService]):
    await state.clear()
    await ai_main(message, state, ai_service)


@router.message(AIChatFSM.essay_check, F.text)
async def essay_handler(
    message: Message,
    state: FSMContext,
    ai_service: FromDishka[AIService],
    user_service: FromDishka[UserService],
):
    text = message.text
    if len(text) < 20:
        await message.answer(
            "⚠️ Текст слишком короткий. Напиши хотя бы 20 символов.",
            parse_mode="HTML",
        )
        return
    if len(text) > MAX_ESSAY_INPUT:
        await message.answer(
            f"⚠️ <b>Эссе слишком длинное</b> (макс. {MAX_ESSAY_INPUT} символов).\n\n"
            "Сократи текст и отправь снова.",
            parse_mode="HTML",
        )
        return

    await message.bot.send_chat_action(message.chat.id, "typing")
    learner_context = await user_service.get_learning_context(message.from_user.id)
    usage: dict = {}
    result = await _call_ai(
        ai_service.check_essay(text, learner_context, message.from_user.id, usage=usage),
        message,
    )
    if result is None:
        return

    await message.answer(
        f"✍️ <b>Результат проверки:</b>\n\n{_clean_markdown(result)}\n\n"
        f"Чтобы проверить ещё один текст, нажми <b>✍️ Проверка эссе</b>.",
        reply_markup=ai_menu(),
        parse_mode="HTML",
    )
    await _record_usage(ai_service, message.from_user.id, usage)

    await state.clear()


@router.message(AIChatFSM.essay_check, F.voice)
async def essay_voice(message: Message):
    await message.answer(
        "🎙 <b>Для эссе нужен текст.</b>\n\n"
        "Отправь эссе текстом — голосовые не принимаются.",
        parse_mode="HTML",
    )


# ═══════════════════════════════════════════════
# Кнопки под ответом ИИ: 🔊 Озвучить · 🔁 Ещё · 📥 В словарь
# ═══════════════════════════════════════════════
@router.callback_query(F.data == "ai:tts")
async def ai_tts(
    callback: CallbackQuery,
    state: FSMContext,
    tts_service: FromDishka[TTSService],
    ai_service: FromDishka[AIService],
) -> None:
    data = await state.get_data()
    answer = data.get("last_answer")
    if not answer:
        await callback.answer("Нечего озвучить", show_alert=True)
        return
    await callback.answer()
    await _send_voice_reply(callback.message, answer, tts_service, ai_service)


@router.callback_query(F.data == "ai:more")
async def ai_more(
    callback: CallbackQuery,
    state: FSMContext,
    ai_service: FromDishka[AIService],
    user_service: FromDishka[UserService],
) -> None:
    data = await state.get_data()
    last_user = data.get("last_user")
    history = data.get("history", [])
    if not last_user:
        await callback.answer("Нет вопроса для повтора", show_alert=True)
        return
    await callback.answer()
    await callback.message.bot.send_chat_action(callback.message.chat.id, "typing")
    learner_context = await user_service.get_learning_context(callback.from_user.id)
    usage: dict = {}
    response = await _call_ai(
        ai_service.chat(
            "Дай ещё один вариант ответа или дополни примерами.",
            history,
            learner_context,
            callback.from_user.id,
            usage=usage,
        ),
        callback.message,
    )
    if response is None:
        return
    await callback.message.answer(
        f"🤖 <b>AI:</b>\n\n{_clean_markdown(response)}",
        reply_markup=_ai_answer_kb(),
        parse_mode="HTML",
    )
    await _record_usage(ai_service, callback.from_user.id, usage)
    history.append({"role": "assistant", "content": response})
    history = history[-20:]
    await state.update_data(history=history, last_answer=response)


@router.callback_query(F.data == "ai:save")
async def ai_save(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.set_state(AIChatFSM.save_word)
    await callback.message.answer(
        "📥 <b>В словарь</b>\n\n"
        "Отправь слово и перевод в формате:\n"
        "<code>слово — перевод</code>\n\n"
        "Например: <code>ubiquitous — повсеместный</code>",
        reply_markup=back_to_ai_menu_kb(),
        parse_mode="HTML",
    )


@router.message(AIChatFSM.save_word, F.text.not_in(["🔙 Назад"]))
async def ai_save_word(
    message: Message,
    state: FSMContext,
    vocab_service: FromDishka[VocabularyService],
    user_service: FromDishka[UserService],
) -> None:
    import re

    parts = re.split(r"\s*[—–:]\s*|\s+-\s+|\s+=\s+", message.text, maxsplit=1)
    if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
        await message.answer(
            "⚠️ Нужен формат: <code>слово — перевод</code>. Попробуй ещё раз.",
            parse_mode="HTML",
        )
        return
    word, translation = parts[0].strip()[:200], parts[1].strip()[:200]
    await vocab_service.add_word(message.from_user.id, word, translation)
    await user_service.award_xp(message.from_user.id, 5)
    await state.clear()
    await message.answer(
        f"✅ Добавлено: <b>{html_escape(word, quote=False)}</b> — {html_escape(translation, quote=False)}",
        reply_markup=ai_menu(),
        parse_mode="HTML",
    )


@router.message(F.text == "🔙 Назад")
async def back_handler(message: Message, state: FSMContext, ai_service: FromDishka[AIService]):
    current = await state.get_state()
    if current is not None:
        await state.clear()
        await ai_main(message, state, ai_service)
    else:
        await message.answer(
            "👋 Главное меню.",
            reply_markup=main_menu(),
            parse_mode="HTML",
        )
