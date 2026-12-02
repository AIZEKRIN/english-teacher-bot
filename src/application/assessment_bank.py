"""Небольшой встроенный банк для первичной диагностики.

Difficulty 1..6 соответствует A1..C2. Это не сертификационный экзамен: банк
нужен для быстрого выбора стартовой траектории, после чего уровень уточняется
по реальным ответам ученика.
"""

ASSESSMENT_QUESTIONS = [
    # A1
    {"id":"a1_1","difficulty":1,"skill":"grammar","question":"I ___ a photographer.","options":["am","is","are","be"],"correct":0},
    {"id":"a1_2","difficulty":1,"skill":"grammar","question":"She ___ coffee every morning.","options":["drink","drinks","drinking","drank"],"correct":1},
    {"id":"a1_3","difficulty":1,"skill":"vocabulary","question":"Choose the word that means «быстрый».","options":["slow","early","fast","late"],"correct":2},
    # A2
    {"id":"a2_1","difficulty":2,"skill":"grammar","question":"We ___ to London last year.","options":["go","have gone","went","are going"],"correct":2},
    {"id":"a2_2","difficulty":2,"skill":"grammar","question":"There ___ any milk in the fridge.","options":["isn't","aren't","don't","not are"],"correct":0},
    {"id":"a2_3","difficulty":2,"skill":"vocabulary","question":"If something is «cheap», it costs ___.","options":["a lot","little","nothing always","too much"],"correct":1},
    # B1
    {"id":"b1_1","difficulty":3,"skill":"grammar","question":"I ___ here since 2021.","options":["live","lived","have lived","am living"],"correct":2},
    {"id":"b1_2","difficulty":3,"skill":"grammar","question":"If I had more free time, I ___ another language.","options":["learn","will learn","would learn","learned"],"correct":2},
    {"id":"b1_3","difficulty":3,"skill":"vocabulary","question":"She was tired, ___ she finished the project.","options":["because","although","but","unless"],"correct":2},
    # B2
    {"id":"b2_1","difficulty":4,"skill":"grammar","question":"By the time we arrived, the film ___.","options":["started","had started","has started","was starting"],"correct":1},
    {"id":"b2_2","difficulty":4,"skill":"grammar","question":"The new bridge ___ by the end of next year.","options":["will complete","will have completed","will have been completed","is completing"],"correct":2},
    {"id":"b2_3","difficulty":4,"skill":"vocabulary","question":"His explanation was clear and ___.","options":["persuasive","persuasion","persuade","persuasively"],"correct":0},
    # C1
    {"id":"c1_1","difficulty":5,"skill":"grammar","question":"Hardly ___ the meeting begun when the fire alarm went off.","options":["had","has","did","was"],"correct":0},
    {"id":"c1_2","difficulty":5,"skill":"grammar","question":"I'd rather you ___ me before making that decision.","options":["consult","consulted","had consulted","will consult"],"correct":1},
    {"id":"c1_3","difficulty":5,"skill":"vocabulary","question":"The proposal was rejected as financially ___.","options":["unviable","unaware","unrelated","unusual"],"correct":0},
    # C2
    {"id":"c2_1","difficulty":6,"skill":"grammar","question":"Not until much later ___ the implications of his decision.","options":["he understood","did he understand","he had understood","understood he"],"correct":1},
    {"id":"c2_2","difficulty":6,"skill":"grammar","question":"Were it not for your help, we ___ the deadline.","options":["would miss","would have missed","will miss","missed"],"correct":1},
    {"id":"c2_3","difficulty":6,"skill":"vocabulary","question":"Her argument was convincing, but not entirely ___.","options":["infallible","inevitable","invisible","inflexible"],"correct":0},
]


def questions_for_difficulty(difficulty: int, used_ids: set[str]) -> list[dict]:
    exact = [q for q in ASSESSMENT_QUESTIONS if q["difficulty"] == difficulty and q["id"] not in used_ids]
    if exact:
        return exact
    for delta in (1, -1, 2, -2, 3, -3, 4, -4, 5, -5):
        level = difficulty + delta
        if 1 <= level <= 6:
            candidates = [q for q in ASSESSMENT_QUESTIONS if q["difficulty"] == level and q["id"] not in used_ids]
            if candidates:
                return candidates
    return []
