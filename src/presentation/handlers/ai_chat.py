import asyncio
import logging
import os
import tempfile
from html import escape as html_escape

from aiogram import Router, F
from aiogram.types import Message, FSInputFile
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from dishka.integrations.aiogram import FromDishka

from src.application.services.ai_service import AIService
from src.application.services.user_service import UserService
from src.infrastructure.voice.stt_service import STTService
from src.infrastructure.voice.tts_service import TTSService
from src.infrastructure.voice.utils import to_wav_16k
from src.presentation.keyboards import main_menu, ai_menu, roleplay_menu, back_to_ai_menu_kb

logger = logging.getLogger(__name__)
router = Router(name="ai_chat")

# Р—Р°С‰РёС‚Р° РѕС‚ Р·Р°РІРёСЃР°РЅРёСЏ: РјР°РєСЃРёРјСѓРј 3 РјРёРЅСѓС‚С‹ РЅР° РѕС‚РІРµС‚ РР.
AI_TIMEOUT = 180


class AIChatFSM(StatesGroup):
    free_chat = State()
    roleplay = State()
    essay_check = State()


def _clean_markdown(text: str) -> str:
    """РЈР±РёСЂР°РµРј markdown-СЂР°Р·РјРµС‚РєСѓ Рё СЌРєСЂР°РЅРёСЂСѓРµРј HTML-СЃРїРµС†СЃРёРјРІРѕР»С‹ (<, >, &),
    С‚.Рє. РІ Р±РѕС‚Рµ HTML parse_mode, Р° С‚РµРєСЃС‚ РїСЂРёС…РѕРґРёС‚ РѕС‚ AI (РЅРµРґРѕРІРµСЂРµРЅРЅС‹Р№)."""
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
    """Р’С‹Р·РІР°С‚СЊ РР СЃ С‚Р°Р№РјР°СѓС‚РѕРј. None вЂ” РµСЃР»Рё РЅРµ РґРѕР¶РґР°Р»РёСЃСЊ."""
    try:
        return await asyncio.wait_for(coro, timeout=AI_TIMEOUT)
    except asyncio.TimeoutError:
        await message.answer(
            "вЏі <b>РР РґСѓРјР°РµС‚ СЃР»РёС€РєРѕРј РґРѕР»РіРѕ</b> (>3 РјРёРЅ).\n\n"
            "РџРѕРїСЂРѕР±СѓР№ РµС‰С‘ СЂР°Р· РёР»Рё РїРµСЂРµС„РѕСЂРјСѓР»РёСЂСѓР№ РІРѕРїСЂРѕСЃ РїРѕРєРѕСЂРѕС‡Рµ.",
            parse_mode="HTML",
        )
        return None
    except Exception as e:
        await message.answer(
            f"вљ пёЏ <b>РћС€РёР±РєР° РР:</b> {html_escape(str(e)[:200], quote=False)}",
            parse_mode="HTML",
        )
        return None


async def _transcribe_voice(message: Message, stt_service: STTService) -> str | None:
    """РЎРєР°С‡РёРІР°РµС‚ РіРѕР»РѕСЃРѕРІРѕРµ РёР· Telegram в†’ WAV 16kHz в†’ STT."""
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
                "вљ пёЏ РќРµ СѓРґР°Р»РѕСЃСЊ РєРѕРЅРІРµСЂС‚РёСЂРѕРІР°С‚СЊ Р°СѓРґРёРѕ. РџРѕРїСЂРѕР±СѓР№ РµС‰С‘ СЂР°Р·.",
                parse_mode="HTML",
            )
            return None
        text, source = await stt_service.transcribe(wav_path)
        if not text:
            await message.answer(
                "рџ¤· <b>РќРµ СѓРґР°Р»РѕСЃСЊ СЂР°СЃРїРѕР·РЅР°С‚СЊ СЂРµС‡СЊ.</b>\n\n"
                "рџ’Ў Р“РѕРІРѕСЂРё С‡С‘С‚С‡Рµ Рё РЅРµ СЃРїРµС€Рё.",
                parse_mode="HTML",
            )
            return None
        await message.answer(
            f"рџЋ™ <i>Р Р°СЃРїРѕР·РЅР°РЅРѕ ({html_escape(source, quote=False)}):</i>\n{html_escape(text, quote=False)}",
            parse_mode="HTML",
        )
        return text
    finally:
        _safe_unlink(ogg_path)
        _safe_unlink(wav_path)


async def _send_voice_reply(
    message: Message, text: str, tts_service: TTSService, ai_service: AIService | None = None
) -> None:
    """РЎРёРЅС‚РµР·РёСЂСѓРµС‚ Рё РѕС‚РїСЂР°РІР»СЏРµС‚ РіРѕР»РѕСЃРѕРІРѕР№ РѕС‚РІРµС‚ (РµСЃР»Рё TTS РґРѕСЃС‚СѓРїРµРЅ)."""
    ogg_path = await tts_service.synthesize(text)
    if not ogg_path:
        return
    try:
        await message.answer_voice(FSInputFile(ogg_path))
        # РЈС‡С‘С‚ СЂР°СЃС…РѕРґРѕРІ РЅР° РѕР·РІСѓС‡РєСѓ (СЃРёРјРІРѕР»С‹, СЃС‚РѕРёРјРѕСЃС‚СЊ) вЂ” РїРѕСЃР»Рµ СѓСЃРїРµС€РЅРѕР№ РѕС‚РїСЂР°РІРєРё.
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
    """РЎРїРёСЃР°С‚СЊ РєРІРѕС‚Сѓ РїРѕСЃР»Рµ СѓСЃРїРµС€РЅРѕР№ РѕС‚РїСЂР°РІРєРё. РћС€РёР±РєР° СѓС‡С‘С‚Р° РЅРµ РґРѕР»Р¶РЅР° Р»РѕРјР°С‚СЊ РѕС‚РІРµС‚."""
    try:
        await ai_service.record_success(
            user_id,
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            model=usage.get("model"),
        )
    except Exception:
        logger.exception("AI usage accounting failed for user %s", user_id)


@router.message(F.text == "рџ¤– AI-С‡Р°С‚")
async def ai_main(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "рџ¤– <b>AI-С‡Р°С‚</b>\n\n"
        "Р’С‹Р±РµСЂРё СЂРµР¶РёРј:\n"
        "вЂў <b>РЎРІРѕР±РѕРґРЅС‹Р№ С‡Р°С‚</b> вЂ” РѕР±С‰Р°Р№СЃСЏ СЃ РР РЅР° Р»СЋР±СѓСЋ С‚РµРјСѓ (РјРѕР¶РЅРѕ РіРѕР»РѕСЃРѕРј!)\n"
        "вЂў <b>Р РѕР»РµРІР°СЏ РёРіСЂР°</b> вЂ” С‚СЂРµРЅРёСЂСѓР№ РґРёР°Р»РѕРіРё РІ СЃС†РµРЅРєР°С… (РјРѕР¶РЅРѕ РіРѕР»РѕСЃРѕРј!)\n"
        "вЂў <b>РџСЂРѕРІРµСЂРєР° СЌСЃСЃРµ</b> вЂ” РѕС‚РїСЂР°РІСЊ С‚РµРєСЃС‚, РїРѕР»СѓС‡Рё СЂР°Р·Р±РѕСЂ РѕС€РёР±РѕРє",
        reply_markup=ai_menu(),
        parse_mode="HTML",
    )


# в•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђ
# РЎРІРѕР±РѕРґРЅС‹Р№ С‡Р°С‚
# в•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђ
@router.message(F.text == "рџ’¬ РЎРІРѕР±РѕРґРЅС‹Р№ С‡Р°С‚")
async def free_chat_start(message: Message, state: FSMContext):
    await state.set_state(AIChatFSM.free_chat)
    await state.update_data(history=[])
    await message.answer(
        "рџ’¬ <b>РЎРІРѕР±РѕРґРЅС‹Р№ С‡Р°С‚</b>\n\n"
        "РџРёС€Рё С‚РµРєСЃС‚РѕРј РёР»Рё РѕС‚РїСЂР°РІР»СЏР№ <b>РіРѕР»РѕСЃРѕРІС‹Рµ</b> вЂ” СЏ РѕС‚РІРµС‡Сѓ!\n"
        "Р”Р»СЏ РІС‹С…РѕРґР° РЅР°Р¶РјРё <b>рџ”™ РќР°Р·Р°Рґ</b>.",
        reply_markup=back_to_ai_menu_kb(),
        parse_mode="HTML",
    )


@router.message(AIChatFSM.free_chat, F.text == "рџ”™ РќР°Р·Р°Рґ")
async def free_chat_back(message: Message, state: FSMContext):
    await state.clear()
    await ai_main(message, state)


@router.message(AIChatFSM.free_chat, F.text)
async def free_chat_handler(
    message: Message,
    state: FSMContext,
    ai_service: FromDishka[AIService],
    user_service: FromDishka[UserService],
):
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
        f"рџ¤– <b>AI:</b>\n\n{_clean_markdown(response)}",
        parse_mode="HTML",
    )
    # РљРІРѕС‚Р° СЃРїРёСЃС‹РІР°РµС‚СЃСЏ С‚РѕР»СЊРєРѕ РїРѕСЃР»Рµ СѓСЃРїРµС€РЅРѕР№ РѕС‚РїСЂР°РІРєРё РѕС‚РІРµС‚Р°.
    await _record_usage(ai_service, message.from_user.id, usage)

    history.append({"role": "user", "content": message.text})
    history.append({"role": "assistant", "content": response})
    history = history[-20:]
    await state.update_data(history=history)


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
        f"рџ¤– <b>AI:</b>\n\n{_clean_markdown(response)}",
        parse_mode="HTML",
    )
    await _record_usage(ai_service, message.from_user.id, usage)

    history.append({"role": "user", "content": text})
    history.append({"role": "assistant", "content": response})
    history = history[-20:]
    await state.update_data(history=history)
    # Р”СѓР±Р»РёСЂСѓРµРј РѕС‚РІРµС‚ РіРѕР»РѕСЃРѕРј
    await _send_voice_reply(message, response, tts_service, ai_service)


# в•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђ
# Р РѕР»РµРІР°СЏ РёРіСЂР°
# в•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђ
@router.message(F.text == "рџЋ­ Р РѕР»РµРІР°СЏ РёРіСЂР°")
async def roleplay_start(message: Message, state: FSMContext):
    await message.answer(
        "рџЋ­ <b>Р РѕР»РµРІР°СЏ РёРіСЂР°</b>\n\n"
        "Р’С‹Р±РµСЂРё СЃС†РµРЅР°СЂРёР№:",
        reply_markup=roleplay_menu(),
        parse_mode="HTML",
    )


@router.message(F.text.in_(["в• Р—Р°РєР°Р· РІ РєР°С„Рµ", "рџ’ј Р”РµР»РѕРІР°СЏ РІСЃС‚СЂРµС‡Р°", "рџЋ¤ РРЅС‚РµСЂРІСЊСЋ"]))
async def roleplay_scene(message: Message, state: FSMContext):
    await state.set_state(AIChatFSM.roleplay)
    await state.update_data(scene=message.text, history=[])
    await message.answer(
        f"рџЋ­ <b>РЎС†РµРЅР°СЂРёР№:</b> {message.text}\n\n"
        "AI РЅР°С‡РёРЅР°РµС‚ РґРёР°Р»РѕРі... РџРёС€Рё С‚РµРєСЃС‚РѕРј РёР»Рё РѕС‚РїСЂР°РІР»СЏР№ <b>РіРѕР»РѕСЃРѕРІС‹Рµ</b>.\n"
        "Р”Р»СЏ РІС‹С…РѕРґР° РЅР°Р¶РјРё <b>рџ”™ РќР°Р·Р°Рґ</b>.",
        reply_markup=back_to_ai_menu_kb(),
        parse_mode="HTML",
    )


@router.message(AIChatFSM.roleplay, F.text == "рџ”™ РќР°Р·Р°Рґ")
async def roleplay_back(message: Message, state: FSMContext):
    await state.clear()
    await ai_main(message, state)


@router.message(AIChatFSM.roleplay, F.text)
async def roleplay_handler(
    message: Message,
    state: FSMContext,
    ai_service: FromDishka[AIService],
    user_service: FromDishka[UserService],
):
    data = await state.get_data()
    scene = data.get("scene", "в• Р—Р°РєР°Р· РІ РєР°С„Рµ")
    history = data.get("history", [])

    await message.bot.send_chat_action(message.chat.id, "typing")
    learner_context = await user_service.get_learning_context(message.from_user.id)
    usage: dict = {}
    response = await _call_ai(
        ai_service.roleplay(scene, message.text, history, learner_context, message.from_user.id, usage=usage),
        message,
    )
    if response is None:
        return

    await message.answer(
        f"рџЋ­ <b>РџРµСЂСЃРѕРЅР°Р¶:</b>\n\n{_clean_markdown(response)}",
        parse_mode="HTML",
    )
    await _record_usage(ai_service, message.from_user.id, usage)

    history.append({"role": "user", "content": message.text})
    history.append({"role": "assistant", "content": response})
    history = history[-20:]
    await state.update_data(history=history)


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
    scene = data.get("scene", "в• Р—Р°РєР°Р· РІ РєР°С„Рµ")
    history = data.get("history", [])

    await message.bot.send_chat_action(message.chat.id, "typing")
    learner_context = await user_service.get_learning_context(message.from_user.id)
    usage: dict = {}
    response = await _call_ai(
        ai_service.roleplay(scene, text, history, learner_context, message.from_user.id, usage=usage),
        message,
    )
    if response is None:
        return

    await message.answer(
        f"рџЋ­ <b>РџРµСЂСЃРѕРЅР°Р¶:</b>\n\n{_clean_markdown(response)}",
        parse_mode="HTML",
    )
    await _record_usage(ai_service, message.from_user.id, usage)

    history.append({"role": "user", "content": text})
    history.append({"role": "assistant", "content": response})
    history = history[-20:]
    await state.update_data(history=history)
    await _send_voice_reply(message, response, tts_service, ai_service)


# в•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђ
# РџСЂРѕРІРµСЂРєР° СЌСЃСЃРµ (С‚РѕР»СЊРєРѕ С‚РµРєСЃС‚ вЂ” РіРѕР»РѕСЃРѕРІС‹Рµ РЅРµ РёРјРµРµС‚ СЃРјС‹СЃР»Р°)
# в•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђв•ђ
@router.message(F.text == "вњЌпёЏ РџСЂРѕРІРµСЂРєР° СЌСЃСЃРµ")
async def essay_start(message: Message, state: FSMContext):
    await state.set_state(AIChatFSM.essay_check)
    await message.answer(
        "вњЌпёЏ <b>РџСЂРѕРІРµСЂРєР° СЌСЃСЃРµ</b>\n\n"
        "РћС‚РїСЂР°РІСЊ С‚РµРєСЃС‚ РЅР° Р°РЅРіР»РёР№СЃРєРѕРј вЂ” СЏ СЂР°Р·Р±РµСЂСѓ РѕС€РёР±РєРё, РѕС†РµРЅСЋ РіСЂР°РјРјР°С‚РёРєСѓ Рё РїСЂРµРґР»РѕР¶Сѓ СѓР»СѓС‡С€РµРЅРёСЏ.\n\n"
        "Р”Р»СЏ РѕС‚РјРµРЅС‹ РЅР°Р¶РјРё <b>рџ”™ РќР°Р·Р°Рґ</b>.",
        reply_markup=back_to_ai_menu_kb(),
        parse_mode="HTML",
    )


@router.message(AIChatFSM.essay_check, F.text == "рџ”™ РќР°Р·Р°Рґ")
async def essay_back(message: Message, state: FSMContext):
    await state.clear()
    await ai_main(message, state)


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
            "вљ пёЏ РўРµРєСЃС‚ СЃР»РёС€РєРѕРј РєРѕСЂРѕС‚РєРёР№. РќР°РїРёС€Рё С…РѕС‚СЏ Р±С‹ 20 СЃРёРјРІРѕР»РѕРІ.",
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
        f"вњЌпёЏ <b>Р РµР·СѓР»СЊС‚Р°С‚ РїСЂРѕРІРµСЂРєРё:</b>\n\n{_clean_markdown(result)}\n\n"
        f"Р§С‚РѕР±С‹ РїСЂРѕРІРµСЂРёС‚СЊ РµС‰С‘ РѕРґРёРЅ С‚РµРєСЃС‚, РЅР°Р¶РјРё <b>вњЌпёЏ РџСЂРѕРІРµСЂРєР° СЌСЃСЃРµ</b>.",
        reply_markup=ai_menu(),
        parse_mode="HTML",
    )
    await _record_usage(ai_service, message.from_user.id, usage)

    await state.clear()


@router.message(AIChatFSM.essay_check, F.voice)
async def essay_voice(message: Message):
    await message.answer(
        "рџЋ™ <b>Р”Р»СЏ СЌСЃСЃРµ РЅСѓР¶РµРЅ С‚РµРєСЃС‚.</b>\n\n"
        "РћС‚РїСЂР°РІСЊ СЌСЃСЃРµ С‚РµРєСЃС‚РѕРј вЂ” РіРѕР»РѕСЃРѕРІС‹Рµ РЅРµ РїСЂРёРЅРёРјР°СЋС‚СЃСЏ.",
        parse_mode="HTML",
    )


@router.message(F.text == "рџ”™ РќР°Р·Р°Рґ")
async def back_handler(message: Message, state: FSMContext):
    current = await state.get_state()
    if current is not None:
        await state.clear()
        await ai_main(message, state)
    else:
        await message.answer(
            "рџ‘‹ Р“Р»Р°РІРЅРѕРµ РјРµРЅСЋ.",
            reply_markup=main_menu(),
            parse_mode="HTML",
        )