from src.application.services.assessment_service import AssessmentService


def test_assessment_estimate_low_level():
    answers = [
        {"difficulty": 2, "skill": "grammar", "correct": False},
        {"difficulty": 1, "skill": "grammar", "correct": True},
        {"difficulty": 1, "skill": "vocabulary", "correct": True},
        {"difficulty": 1, "skill": "grammar", "correct": False},
    ]
    result = AssessmentService.estimate_result(answers)
    assert result.level in {"A1", "A2"}
    assert result.score == 2
    assert result.skill_scores["grammar"] == 33


def test_assessment_estimate_high_level():
    answers = [
        {"difficulty": 5, "skill": "grammar", "correct": True},
        {"difficulty": 6, "skill": "grammar", "correct": True},
        {"difficulty": 5, "skill": "vocabulary", "correct": True},
        {"difficulty": 6, "skill": "grammar", "correct": True},
    ]
    result = AssessmentService.estimate_result(answers)
    assert result.level in {"C1", "C2"}
    assert result.score == 4
    assert result.skill_scores["grammar"] == 100


def test_assessment_is_not_empty():
    from src.application.assessment_bank import ASSESSMENT_QUESTIONS
    assert len(ASSESSMENT_QUESTIONS) >= 18
    assert {q["difficulty"] for q in ASSESSMENT_QUESTIONS} == {1, 2, 3, 4, 5, 6}
