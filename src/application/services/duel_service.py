"""Сервис для дуэлей между пользователями."""
import asyncio
import logging
from datetime import UTC, datetime

from src.application.unit_of_work import UnitOfWork
from src.infrastructure.db.models.duel_orm import DuelORM

logger = logging.getLogger(__name__)

QUESTIONS_PER_DUEL = 10

# Блокировки на дуэль: сериализуют конкурентные ответы, таймауты и сдачу,
# чтобы финиш дуэли (и начисление XP) происходил ровно один раз.
# Module-level, т.к. DuelService создаётся на каждый запрос (DI Scope.REQUEST).
_duel_locks: dict[int, asyncio.Lock] = {}


def _duel_lock(duel_id: int) -> asyncio.Lock:
    # Ограниченная чистка, чтобы словарь не рос бесконечно.
    if len(_duel_locks) > 5000:
        stale = [k for k, v in _duel_locks.items() if not v.locked()]
        for key in stale[: max(1, len(stale) // 2)]:
            _duel_locks.pop(key, None)
    return _duel_locks.setdefault(duel_id, asyncio.Lock())


class DuelService:
    """Логика дуэлей: создание, поиск, ответы, подсчёт очков."""

    def __init__(self, uow: UnitOfWork):
        self._uow = uow

    # ═══════════════════════════════════════════
    # Создание и поиск
    # ═══════════════════════════════════════════
    async def create_duel(self, user_id: int) -> dict:
        """Создать дуэль. Возвращает duel_id или error."""
        questions = await self._uow.duels.get_random_tests(QUESTIONS_PER_DUEL)
        logger.info("DUEL: найдено %d вопросов в базе", len(questions))

        if len(questions) < 3:
            return {"error": "В базе слишком мало вопросов для дуэли"}

        async with self._uow:
            duel = await self._uow.duels.create(user_id, questions)

        logger.info("DUEL: создана дуэль #%d игроком %d", duel.id, user_id)
        return {"duel_id": duel.id, "status": "waiting", "total": len(questions)}

    async def find_waiting_duel(self, user_id: int) -> dict | None:
        """Присоединиться к чужой дуэли в ожидании. None — если нет.

        Захват атомарный (условный UPDATE waiting→active): два игрока
        не могут одновременно присоединиться к одной дуэли.
        """
        for _ in range(3):  # если дуэль перехватили — пробуем следующую
            duel = await self._uow.duels.find_waiting(user_id)
            if not duel:
                logger.info("DUEL: игрок %d не нашёл ожидающих дуэлей", user_id)
                return None

            async with self._uow:
                claimed = await self._uow.duels.try_join(duel.id, user_id)
            if not claimed:
                logger.info("DUEL: дуэль #%d уже занята другим игроком", duel.id)
                continue

            logger.info(
                "DUEL: игрок %d присоединился к дуэли #%d (создатель %d)",
                user_id, duel.id, duel.player1_id,
            )
            return {
                "duel_id": duel.id,
                "opponent_id": duel.player1_id,
                "total": len(duel.questions),
            }
        return None

    # ═══════════════════════════════════════════
    # Игровой процесс
    # ═══════════════════════════════════════════
    async def set_question_deadline(self, duel_id: int, q_num: int, seconds: int = 15) -> None:
        async with self._uow:
            duel=await self._uow.duels.get_by_id(duel_id)
            if duel and duel.status == "active" and duel.current_question == q_num:
                duel.question_deadline_at=datetime.now(UTC)+__import__("datetime").timedelta(seconds=seconds)

    async def recover_expired(self) -> list[dict]:
        now=datetime.now(UTC); results=[]
        async with self._uow:
            duels=await self._uow.duels.get_active()
            for duel in duels:
                deadline=duel.question_deadline_at
                if deadline and deadline.tzinfo is None: deadline=deadline.replace(tzinfo=UTC)
                if deadline and deadline <= now:
                    # apply timeout inline, avoiding nested UoW
                    q=duel.current_question
                    if q < len(duel.questions):
                        if len(duel.p1_answers)<=q: duel.p1_answers=list(duel.p1_answers)+[-1]
                        if len(duel.p2_answers)<=q: duel.p2_answers=list(duel.p2_answers)+[-1]
                        duel.current_question=q+1
                        if duel.current_question>=len(duel.questions):
                            duel.status="finished"; duel.finished_at=now
                            duel.winner_id=duel.player1_id if duel.p1_score>duel.p2_score else duel.player2_id if duel.p2_score>duel.p1_score else None
                        else: duel.question_deadline_at=None
                        results.append({"duel_id":duel.id,"question":q,"next_question":duel.current_question if duel.status=="active" else None,"finished":duel.status=="finished","player1_id":duel.player1_id,"player2_id":duel.player2_id,"questions":duel.questions})
            return results

    async def get_duel(self, duel_id: int) -> dict | None:
        duel = await self._uow.duels.get_by_id(duel_id)
        return self._to_dict(duel) if duel else None

    async def get_duel_full(self, duel_id: int) -> dict | None:
        """Дуэль вместе со списком вопросов (для игрового процесса)."""
        duel = await self._uow.duels.get_by_id(duel_id)
        if not duel:
            return None
        data = self._to_dict(duel)
        data["questions"] = duel.questions
        data["p1_answers"] = duel.p1_answers
        data["p2_answers"] = duel.p2_answers
        return data

    async def submit_answer(
        self, duel_id: int, user_id: int, question_num: int, answer_idx: int
    ) -> dict:
        """Записать ответ. Возвращает статус раунда и дуэли.

        Весь цикл чтение-проверка-запись выполняется под блокировкой дуэли
        в одной транзакции: конкурентные ответы не дают двойного финиша/XP
        и не «теряют» переход к следующему вопросу.
        """
        async with _duel_lock(duel_id):
            async with self._uow:
                duel = await self._uow.duels.get_by_id(duel_id)
                if not duel:
                    return {"error": "Дуэль не найдена"}
                if duel.status != "active":
                    return {"error": "Дуэль уже завершена"}
                if user_id not in (duel.player1_id, duel.player2_id):
                    return {"error": "Ты не участник этой дуэли"}

                is_p1 = (user_id == duel.player1_id)
                my_answers = list(duel.p1_answers if is_p1 else duel.p2_answers)
                opp_answers = list(duel.p2_answers if is_p1 else duel.p1_answers)
                total = len(duel.questions)

                # Антидубль: принимаем только ответ на текущий вопрос
                if question_num != len(my_answers):
                    return {"error": "Этот вопрос уже пройден"}
                if not 0 <= question_num < total:
                    return {"error": "Некорректный номер вопроса"}

                correct = answer_idx == duel.questions[question_num]["correct"]
                my_score = duel.p1_score if is_p1 else duel.p2_score
                if correct:
                    my_score += 1

                if is_p1:
                    duel.p1_answers = my_answers + [answer_idx]
                    duel.p1_score = my_score
                else:
                    duel.p2_answers = my_answers + [answer_idx]
                    duel.p2_score = my_score

                my_done = len(my_answers) + 1 >= total
                opp_done = len(opp_answers) >= total

                result = {
                    "correct": correct,
                    "correct_answer": duel.questions[question_num]["options"][
                        duel.questions[question_num]["correct"]
                    ],
                    "explanation": duel.questions[question_num].get("explanation"),
                    "my_score": my_score,
                    "question_num": question_num,
                    "total": total,
                    "my_done": my_done,
                    "opponent_done": opp_done,
                    "both_answered_current": len(my_answers) + 1 == len(opp_answers),
                    "finished": my_done and opp_done,
                    "opponent_id": duel.player2_id if is_p1 else duel.player1_id,
                    "player1_id": duel.player1_id,
                    "player2_id": duel.player2_id,
                }

                logger.info(
                    "DUEL: ответ в дуэли #%d, вопрос %d/%d, игрок %d: %s",
                    duel_id, question_num + 1, total, user_id,
                    "верно" if correct else "неверно",
                )

                if result["finished"]:
                    p1 = duel.p1_score
                    p2 = duel.p2_score
                    if p1 > p2:
                        winner = duel.player1_id
                    elif p2 > p1:
                        winner = duel.player2_id
                    else:
                        winner = None

                    # Финиш в той же транзакции: второй конкурентный ответ
                    # увидит status='finished' и не начислит XP повторно.
                    duel.status = "finished"
                    duel.winner_id = winner
                    duel.finished_at = datetime.now(UTC)

                    result["winner_id"] = winner
                    result["p1_score"] = p1
                    result["p2_score"] = p2
                    logger.info("DUEL: дуэль #%d завершена, счёт %d:%d", duel_id, p1, p2)
                elif result["both_answered_current"]:
                    duel.current_question = question_num + 1
                    duel.question_deadline_at = None

                return result

    # ═══════════════════════════════════════════
    # Таймер (Шаг D)
    # ═══════════════════════════════════════════
    async def apply_timeouts(self, duel_id: int, q_num: int) -> dict:
        """Проставляет -1 (таймаут) игрокам, не ответившим на вопрос q_num.

        Вызывается фоновым таймером через 15 секунд после отправки вопроса.
        Блокировка та же, что у submit_answer: таймер не может завершить
        дуэль одновременно с ответом игрока.
        """
        async with _duel_lock(duel_id):
            async with self._uow:
                duel = await self._uow.duels.get_by_id(duel_id)
                if not duel or duel.status != "active":
                    return {"changed": False}
                if q_num >= len(duel.questions):
                    return {"changed": False}
                # Оба уже ответили — таймер устарел, ничего не делаем
                if len(duel.p1_answers) > q_num and len(duel.p2_answers) > q_num:
                    return {"changed": False}

                question = duel.questions[q_num]
                correct_answer = question["options"][question["correct"]]

                timed_out: list[int] = []
                if len(duel.p1_answers) <= q_num:
                    duel.p1_answers = list(duel.p1_answers) + [-1]
                    if duel.player1_id:
                        timed_out.append(duel.player1_id)
                if len(duel.p2_answers) <= q_num:
                    duel.p2_answers = list(duel.p2_answers) + [-1]
                    if duel.player2_id:
                        timed_out.append(duel.player2_id)

                total = len(duel.questions)
                finished = len(duel.p1_answers) >= total and len(duel.p2_answers) >= total

                result = {
                    "changed": True,
                    "timed_out": timed_out,
                    "correct_answer": correct_answer,
                    "finished": finished,
                    "player1_id": duel.player1_id,
                    "player2_id": duel.player2_id,
                    "p1_score": duel.p1_score,
                    "p2_score": duel.p2_score,
                    "winner_id": None,
                }

                if finished:
                    p1, p2 = duel.p1_score, duel.p2_score
                    if p1 > p2:
                        winner = duel.player1_id
                    elif p2 > p1:
                        winner = duel.player2_id
                    else:
                        winner = None
                    duel.status = "finished"
                    duel.winner_id = winner
                    duel.finished_at = datetime.now(UTC)
                    result["winner_id"] = winner
                    logger.info("DUEL: дуэль #%d завершена по таймеру", duel_id)

                return result

    # ═══════════════════════════════════════════
    # Сдача / завершение
    # ═══════════════════════════════════════════
    async def forfeit(self, duel_id: int, user_id: int) -> dict | None:
        """Сдаться: победа присуждается сопернику."""
        async with _duel_lock(duel_id):
            async with self._uow:
                duel = await self._uow.duels.get_by_id(duel_id)
                if not duel or duel.status != "active":
                    return None
                if user_id not in (duel.player1_id, duel.player2_id):
                    return None

                winner = duel.player2_id if user_id == duel.player1_id else duel.player1_id
                duel.status = "finished"
                duel.winner_id = winner
                duel.finished_at = datetime.now(UTC)

            logger.info("DUEL: игрок %d сдался в дуэли #%d", user_id, duel_id)
            return {
                "winner_id": winner,
                "loser_id": user_id,
                "opponent_id": winner,
                "player1_id": duel.player1_id,
                "player2_id": duel.player2_id,
                "p1_score": duel.p1_score,
                "p2_score": duel.p2_score,
            }

    async def end_duel(self, duel_id: int, user_id: int) -> dict:
        """Завершить дуэль из списка: отмена ожидания или сдача."""
        duel = await self._uow.duels.get_by_id(duel_id)
        if not duel:
            return {"error": "Дуэль не найдена"}
        if duel.status == "finished":
            return {"error": "Дуэль уже завершена"}

        if duel.status == "waiting":
            if duel.player1_id != user_id:
                return {"error": "Отменить может только создатель дуэли"}
            async with self._uow:
                duel.status = "finished"
                duel.finished_at = datetime.now(UTC)
            logger.info("DUEL: дуэль #%d отменена создателем %d", duel_id, user_id)
            return {"cancelled": True, "duel_id": duel_id}

        # active — обычная сдача
        ff = await self.forfeit(duel_id, user_id)
        if not ff:
            return {"error": "Не удалось завершить дуэль"}
        ff["forfeit"] = True
        return ff

    # ═══════════════════════════════════════════
    # Статистика
    # ═══════════════════════════════════════════
    async def get_user_duels(self, user_id: int) -> list[dict]:
        duels = await self._uow.duels.get_user_duels(user_id)
        return [self._to_dict(d) for d in duels]

    def _to_dict(self, duel: DuelORM) -> dict:
        return {
            "duel_id": duel.id,
            "status": duel.status,
            "player1_id": duel.player1_id,
            "player2_id": duel.player2_id,
            "p1_score": duel.p1_score,
            "p2_score": duel.p2_score,
            "winner_id": duel.winner_id,
            "total": len(duel.questions),
            "answered": len(duel.p1_answers) + len(duel.p2_answers),
        }