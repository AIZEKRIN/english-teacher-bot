"""Безопасное заполнение минимального набора контента для первого запуска."""
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, AsyncSession

from src.infrastructure.db.models import LessonORM, TestORM
from seed_tests import DEMO_TESTS


DEFAULT_LESSONS = [
    ('Greetings & introductions', 'Natural ways to greet, introduce yourself and ask names.', 'A1', 'vocabulary', 'greetings', 1),
    ('To be: questions and negatives', 'Build questions and negatives with am/is/are.', 'A1', 'grammar', 'to be', 1),
    ('There is / there are', 'Describe places and objects with there is and there are.', 'A1', 'grammar', 'there is', 2),
    ('Present Simple routines', 'Talk about habits, routines and frequency.', 'A1', 'grammar', 'present simple', 2),
    ('Food and ordering', 'Useful vocabulary and phrases for cafés and restaurants.', 'A2', 'vocabulary', 'food', 3),
    ('Past Simple stories', 'Describe completed events and weekend activities.', 'A2', 'grammar', 'past simple', 3),
    ('Comparatives', 'Compare people, places and things naturally.', 'A2', 'grammar', 'comparatives', 3),
    ('Future plans', 'Use going to and will for plans and predictions.', 'A2', 'grammar', 'future', 4),
    ('Travel English', 'Airport, hotel and transport vocabulary.', 'A2', 'vocabulary', 'travel', 4),
    ('Present Perfect basics', 'Talk about experience and recent events.', 'B1', 'grammar', 'present perfect', 5),
    ('Work and careers', 'Professional vocabulary for jobs and career goals.', 'B1', 'vocabulary', 'work', 5),
    ('Conditionals zero and first', 'Talk about facts, rules and real future conditions.', 'B1', 'grammar', 'conditionals', 5),
    ('Listening for gist', 'Strategies for understanding the main idea in spoken English.', 'B1', 'listening', 'gist', 5),
    ('Reported speech', 'Report what people said using common transformations.', 'B2', 'grammar', 'reported speech', 6),
    ('Passive voice', 'Focus attention on processes and results.', 'B2', 'grammar', 'passive voice', 6),
    ('Phrasal verbs at work', 'High-frequency phrasal verbs for professional contexts.', 'B2', 'vocabulary', 'phrasal verbs', 6),
    ('Argumentation and opinion', 'Build nuanced opinions and support them with reasons.', 'B2', 'speaking', 'argumentation', 7),
    ('Listening for detail', 'Catch specific facts, numbers and implied meaning.', 'B2', 'listening', 'detail', 7),
    ('Inversion for emphasis', 'Use negative inversion for formal emphasis.', 'C1', 'grammar', 'inversion', 8),
    ('Collocations and precision', 'Choose natural word combinations and precise vocabulary.', 'C1', 'vocabulary', 'collocations', 8),
    ('Negotiation language', 'Use diplomatic language to negotiate and compromise.', 'C1', 'speaking', 'negotiation', 8),
    ('Academic argument', 'Structure sophisticated claims, evidence and counterarguments.', 'C1', 'writing', 'academic writing', 8),
    ('Register and style', 'Choose formal, neutral and informal language appropriately.', 'C2', 'vocabulary', 'register', 9),
    ('Nuance and implication', 'Express subtle distinctions, implication and stance.', 'C2', 'speaking', 'nuance', 9),
]


async def ensure_seed_content(engine: AsyncEngine) -> dict[str, int]:
    """Гарантирует, что новая база пригодна для уроков и дуэлей."""
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        existing_lessons = list((await session.execute(select(LessonORM))).scalars().all())
        existing_levels = {lesson.level for lesson in existing_lessons}
        existing_titles = {lesson.title for lesson in existing_lessons}
        missing = [item for item in DEFAULT_LESSONS if item[0] not in existing_titles]
        if missing:
            session.add_all([
                LessonORM(title=t, content=c, level=l, category=sk, skill=sk, topic=topic, difficulty=d, order_num=i+1)
                for i, (t, c, l, sk, topic, d) in enumerate(missing)
            ])
            await session.flush()
        lesson_count = await session.scalar(select(func.count(LessonORM.id))) or 0

        test_count = await session.scalar(select(func.count(TestORM.id))) or 0
        if test_count == 0:
            lessons = list((await session.execute(select(LessonORM).order_by(LessonORM.order_num))).scalars().all())
            if lessons:
                for i, (question, options, correct, explanation) in enumerate(DEMO_TESTS):
                    session.add(TestORM(
                        lesson_id=lessons[i % len(lessons)].id,
                        question=question,
                        options=options,
                        correct=correct,
                        explanation=explanation,
                    ))
                test_count = len(DEMO_TESTS)

        await session.commit()
        return {"lessons": int(lesson_count), "tests": int(test_count)}
