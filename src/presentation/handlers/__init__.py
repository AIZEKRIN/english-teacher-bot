from aiogram import Router

from src.presentation.filters import IsAdmin
from src.presentation.handlers.admin import router as admin_router
from src.presentation.handlers.ai_chat import router as ai_router
from src.presentation.handlers.assessment import router as assessment_router
from src.presentation.handlers.base import router as base_router
from src.presentation.handlers.champions import router as champions_router
from src.presentation.handlers.daily_plan import router as daily_plan_router
from src.presentation.handlers.duels import router as duel_router
from src.presentation.handlers.escape import router as escape_router
from src.presentation.handlers.knowledge_map import router as knowledge_map_router
from src.presentation.handlers.lessons import router as lessons_router
from src.presentation.handlers.onboarding import router as onboarding_router
from src.presentation.handlers.premium import router as premium_router
from src.presentation.handlers.profile import router as profile_router
from src.presentation.handlers.progress import router as progress_router
from src.presentation.handlers.pronunciation import router as pronunciation_router
from src.presentation.handlers.quiz import router as quiz_router
from src.presentation.handlers.songs import router as songs_router
from src.presentation.handlers.tournaments import router as tournaments_router
from src.presentation.handlers.vocabulary import router as vocab_router

# Безопасность: весь админ-роутер (команды, callback-кнопки и будущие
# FSM-состояния) доступен только администраторам.
admin_router.message.filter(IsAdmin())
admin_router.callback_query.filter(IsAdmin())


def get_routers() -> list[Router]:
    """Собирает все роутеры проекта."""
    return [
        assessment_router,
        knowledge_map_router,
        progress_router,
        admin_router,
        premium_router,
        pronunciation_router,
        daily_plan_router,
        onboarding_router,
        champions_router,
        base_router,
        profile_router,
        lessons_router,
        vocab_router,
        ai_router,
        duel_router,
        escape_router,
        songs_router,
        quiz_router,
        tournaments_router,
    ]
