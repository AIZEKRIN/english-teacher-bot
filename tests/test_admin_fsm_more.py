"""Тесты FSM админки: AI-ключ/модель/сброс/статистика + редактирование Лиги + расходы.

Дополняет test_admin_menus.py. AIManagementService — фейк; ChampionsLeagueService реальный.
"""
from unittest.mock import AsyncMock, MagicMock

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from src.application.services.admin_actions_service import AdminActionsService
from src.application.services.admin_service import AdminService
from src.infrastructure.config.settings import Settings
from src.presentation.handlers import admin as dp
from src.presentation.handlers.admin import AdminFSM

ADMIN_ID = 1


def _settings() -> Settings:
    return Settings(bot_token="123456:TEST", _env_file=None, ADMIN_IDS=str(ADMIN_ID))


def _service(uow) -> AdminService:
    return AdminService(uow, MagicMock(), _settings())


def _actions(uow, settings, session_factory) -> AdminActionsService:
    return AdminActionsService(uow, settings, session_factory)


def _message(text: str = "", user_id: int = ADMIN_ID) -> MagicMock:
    msg = MagicMock()
    msg.from_user = MagicMock(id=user_id)
    msg.text = text
    msg.answer = AsyncMock()
    msg.delete = AsyncMock()
    return msg


def _callback(data: str, user_id: int = ADMIN_ID) -> MagicMock:
    cb = MagicMock()
    cb.data = data
    cb.from_user = MagicMock(id=user_id)
    cb.answer = AsyncMock()
    cb.message = MagicMock()
    cb.message.answer = AsyncMock()
    cb.message.edit_text = AsyncMock()
    return cb


def _fsm() -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=ADMIN_ID, user_id=ADMIN_ID))


def _ai_mgmt(model: str = "openai/gpt-4o-mini") -> MagicMock:
    svc = MagicMock()
    svc.set_api_key = AsyncMock()
    svc.effective_model = AsyncMock(return_value=model)
    svc.set_model = AsyncMock()
    svc.reset_to_env = AsyncMock()
    svc.status = AsyncMock(return_value={
        "key_masked": "sk-…abcd", "key_source": "db", "key_configured": True,
        "provider": "routerai", "enabled": True, "model": model, "model_source": "db",
    })
    return svc


# ─── AI: ключ ───

async def test_ai_key_start(uow):
    state = _fsm()
    cb = _callback("adm:aikey")
    await dp.admin_ai_key_start(cb, state, _settings())
    assert await state.get_state() == AdminFSM.ai_key_edit.state
    cb.message.answer.assert_awaited()


async def test_ai_key_apply_saves_and_deletes_message(uow, session_factory):
    settings = _settings()
    state = _fsm()
    await state.set_state(AdminFSM.ai_key_edit)
    ai_mgmt = _ai_mgmt()
    actions = _actions(uow, settings, session_factory)
    msg = _message(text="sk-new-key")

    await dp.admin_ai_key_apply(msg, state, ai_mgmt, actions)

    ai_mgmt.set_api_key.assert_awaited()
    assert await state.get_state() is None
    msg.delete.assert_awaited()  # секрет удалён из чата


async def test_ai_key_apply_rejects_bad_key(uow, session_factory):
    settings = _settings()
    state = _fsm()
    await state.set_state(AdminFSM.ai_key_edit)
    ai_mgmt = _ai_mgmt()
    ai_mgmt.set_api_key = AsyncMock(side_effect=ValueError("плохой ключ"))
    msg = _message(text="bad")
    await dp.admin_ai_key_apply(msg, state, ai_mgmt, _actions(uow, settings, session_factory))
    assert "плохой ключ" in msg.answer.await_args.args[0]


async def test_ai_key_cancel():
    state = _fsm()
    await state.set_state(AdminFSM.ai_key_edit)
    msg = _message()
    await dp.admin_ai_key_cancel(msg, state)
    assert await state.get_state() is None


# ─── AI: модель ───

async def test_ai_model_menu_renders(uow):
    cb = _callback("adm:aimodel")
    await dp.admin_ai_model_menu(cb, _settings(), _ai_mgmt())
    assert "Выбор модели" in cb.message.edit_text.await_args.args[0]


async def test_ai_model_apply_unknown_index(uow, session_factory):
    settings = _settings()
    cb = _callback("adm:aisetmodel:999")
    await dp.admin_ai_model_apply(cb, settings, _ai_mgmt(), _actions(uow, settings, session_factory))
    assert cb.answer.await_args.kwargs.get("show_alert") is True


async def test_ai_model_apply_ok(uow, session_factory):
    settings = _settings()
    cb = _callback("adm:aisetmodel:0")
    ai_mgmt = _ai_mgmt()
    await dp.admin_ai_model_apply(cb, settings, ai_mgmt, _actions(uow, settings, session_factory))
    ai_mgmt.set_model.assert_awaited()


async def test_ai_reset(uow, session_factory):
    settings = _settings()
    cb = _callback("adm:aireset")
    ai_mgmt = _ai_mgmt()
    await dp.admin_ai_reset(cb, settings, ai_mgmt, _actions(uow, settings, session_factory))
    ai_mgmt.reset_to_env.assert_awaited()


async def test_ai_stats_renders(uow):
    cb = _callback("adm:aistats")
    await dp.admin_ai_stats(cb, _settings(), _service(uow))
    assert "Статистика ИИ" in cb.message.edit_text.await_args.args[0]


# ─── Лига: редактирование ───

async def test_league_edit_start_valid_field(uow):
    state = _fsm()
    cb = _callback("adm:lg:xp")
    await dp.admin_league_edit_start(cb, state, _settings())
    assert await state.get_state() == AdminFSM.league_edit.state
    assert (await state.get_data())["league_field"] == "xp"


async def test_league_edit_start_unknown_field():
    cb = _callback("adm:lg:nope")
    await dp.admin_league_edit_start(cb, _fsm(), _settings())
    assert cb.answer.await_args.kwargs.get("show_alert") is True


async def test_league_cancel():
    state = _fsm()
    await state.set_state(AdminFSM.league_edit)
    msg = _message()
    await dp.admin_league_cancel(msg, state)
    assert await state.get_state() is None


async def test_league_apply_numeric(uow, session_factory):
    settings = _settings()
    state = _fsm()
    await state.set_state(AdminFSM.league_edit)
    await state.update_data(league_field="xp")
    msg = _message(text="250")
    await dp.admin_league_apply(msg, state, uow, _actions(uow, settings, session_factory))

    assert any("обновлено" in c.args[0] for c in msg.answer.await_args_list)
    async with uow:
        assert await uow.app_settings.get("league_reward_xp") == "250"


async def test_league_apply_rejects_non_number(uow, session_factory):
    settings = _settings()
    state = _fsm()
    await state.set_state(AdminFSM.league_edit)
    await state.update_data(league_field="xp")
    msg = _message(text="abc")
    await dp.admin_league_apply(msg, state, uow, _actions(uow, settings, session_factory))
    assert "целое число" in msg.answer.await_args.args[0]


async def test_league_apply_text_field(uow, session_factory):
    settings = _settings()
    state = _fsm()
    await state.set_state(AdminFSM.league_edit)
    await state.update_data(league_field="name")
    msg = _message(text="Летняя лига")
    await dp.admin_league_apply(msg, state, uow, _actions(uow, settings, session_factory))
    assert any("обновлено" in c.args[0] for c in msg.answer.await_args_list)


# ─── Расходы / формат ───

def test_fmt_rub():
    assert dp._fmt_rub(0.5) == "0.50"
    assert dp._fmt_rub(0.005) == "0.0050"


async def test_render_costs(uow):
    text, kb = await dp._render_costs(_service(uow), uow)
    assert "Расходы на ИИ" in text
