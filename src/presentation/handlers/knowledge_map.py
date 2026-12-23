from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dishka.integrations.aiogram import FromDishka

from src.application.services import AdaptiveLearningService, AssessmentService
from src.application.services.lesson_selection import pick_lessons_for_user

router = Router(name="knowledge_map")

PAGE_SIZE = 8  # узлов на страницу: сообщение гарантированно < лимита Telegram (4096)


def _bar(value: int) -> str:
    filled = round(value / 10)
    return "█" * filled + "░" * (10 - filled)


def _skill_name(skill: str) -> str:
    return {
        "grammar": "Грамматика",
        "vocabulary": "Лексика",
        "listening": "Аудирование",
        "speaking": "Говорение",
        "general": "Общее",
    }.get(skill, skill.title())


def _render(points, summary, page: int = 0) -> str:
    total_pages = max(1, (len(points) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(page, 0), total_pages - 1)
    chunk = points[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]

    text = (
        "🧠 <b>Knowledge Map</b>\n\n"
        f"Среднее mastery: <b>{summary['average']}%</b>\n"
        f"🟢 Освоено: <b>{summary['mastered']}</b> · "
        f"🟡 В работе: <b>{summary['learning']}</b> · "
        f"🔴 Слабые: <b>{summary['weak']}</b>\n"
        f"🔄 К повторению: <b>{summary['due']}</b>\n\n"
    )
    if not points:
        return text + "🧭 Пока нет данных. Пройди урок, тест или добавь слова — карта начнёт заполняться!"
    if total_pages > 1:
        text += f"<i>Страница {page + 1}/{total_pages}</i>\n\n"
    for p in chunk:
        icon = "🟢" if p.mastery >= 80 else "🟡" if p.mastery >= 40 else "🔴"
        text += f"{icon} <b>{p.title}</b> — {p.level}\n"
        text += f"   {_skill_name(p.skill)} · {_bar(p.mastery)} {p.mastery}%"
        if p.due:
            text += " · 🔄"
        text += "\n"
    return text


def _keyboard(page: int, total_pages: int) -> InlineKeyboardMarkup:
    rows = []
    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"kmap:{page - 1}"))
        if page < total_pages - 1:
            nav.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"kmap:{page + 1}"))
        rows.append(nav)
    rows.append([InlineKeyboardButton(text="🎯 Что учить дальше", callback_data="knowledge:next")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(F.text == "🧠 Knowledge Map")
async def show_knowledge_map(message: Message, adaptive_service: FromDishka[AdaptiveLearningService]) -> None:
    points = await adaptive_service.get_map(message.from_user.id)
    summary = await adaptive_service.summary(message.from_user.id)
    total_pages = max(1, (len(points) + PAGE_SIZE - 1) // PAGE_SIZE)
    await message.answer(_render(points, summary, page=0), reply_markup=_keyboard(0, total_pages), parse_mode="HTML")


@router.callback_query(F.data.startswith("kmap:"))
async def knowledge_map_page(callback: CallbackQuery, adaptive_service: FromDishka[AdaptiveLearningService]) -> None:
    """Листание страниц карты знаний."""
    raw = callback.data.split(":")[1]
    if not raw.isdigit():
        await callback.answer()
        return
    points = await adaptive_service.get_map(callback.from_user.id)
    summary = await adaptive_service.summary(callback.from_user.id)
    total_pages = max(1, (len(points) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(int(raw), total_pages - 1)
    try:
        await callback.message.edit_text(
            _render(points, summary, page=page),
            reply_markup=_keyboard(page, total_pages),
            parse_mode="HTML",
        )
    except Exception:
        pass  # например, "message is not modified" — не критично
    await callback.answer()


@router.callback_query(F.data == "knowledge:next")
async def next_learning(
    callback: CallbackQuery,
    adaptive_service: FromDishka[AdaptiveLearningService],
    assessment_service: FromDishka[AssessmentService],
) -> None:
    _profile, _level, lessons = await pick_lessons_for_user(
        callback.from_user.id, assessment_service, adaptive_service, limit=3
    )
    if not lessons:
        await callback.answer("Пока нет доступных рекомендаций", show_alert=True)
        return
    text = "🎯 <b>Следующие шаги</b>\n\n" + "\n".join(
        f"• <b>{lesson.title}</b> — {lesson.level}" for lesson in lessons
    )
    await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()
