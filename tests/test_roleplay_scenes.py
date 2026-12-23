"""Тесты ролевых сцен: единый источник правды для меню, фильтра и AI."""


def test_scene_labels_have_prompts():
    from src.application.services.roleplay_scenes import ROLEPLAY_SCENES, scene_labels

    assert len(scene_labels()) >= 6
    for label, prompt in ROLEPLAY_SCENES.items():
        assert label.strip() and prompt.strip()


def test_roleplay_menu_lists_all_scenes():
    from src.application.services.roleplay_scenes import scene_labels
    from src.presentation.keyboards import roleplay_menu

    kb = roleplay_menu()
    labels = {b.text for row in kb.keyboard for b in row}
    for scene in scene_labels():
        assert scene in labels
    assert "🔙 Назад" in labels


async def test_roleplay_uses_scene_prompt():
    from src.application.services.ai_service import AIService
    from src.application.services.roleplay_scenes import ROLEPLAY_SCENES

    captured: dict = {}

    class Client:
        async def roleplay_with_usage(self, scene_prompt, user_message, history=None, *, safety_reminder=False):
            captured["scene"] = scene_prompt
            return {"text": "ok", "input_tokens": 0, "output_tokens": 0, "model": "m"}

    scene = "🏥 У врача"
    await AIService(Client()).roleplay(scene, "hello")
    assert captured["scene"] == ROLEPLAY_SCENES[scene]
