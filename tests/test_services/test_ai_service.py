import pytest

from src.application.services.ai_service import AIService


class FakeAIClient:
    def __init__(self):
        self.messages = []

    async def free_chat(self, message, history=None):
        self.messages.append(("chat", message, history))
        return "ok"

    async def roleplay(self, prompt, user_message, history=None):
        self.messages.append(("roleplay", prompt, user_message, history))
        return "ok"

    async def check_essay(self, text):
        self.messages.append(("essay", text))
        return "ok"


@pytest.mark.asyncio
async def test_chat_includes_learner_context():
    client = FakeAIClient()
    service = AIService(client)
    await service.chat("Explain present perfect", learner_context="CEFR=B2; grammar=90%")
    assert "CEFR=B2" in client.messages[0][1]
    assert "Explain present perfect" in client.messages[0][1]


@pytest.mark.asyncio
async def test_roleplay_includes_learner_context():
    client = FakeAIClient()
    service = AIService(client)
    await service.roleplay("☕ Заказ в кафе", "I'd like a coffee", learner_context="CEFR=C1")
    _, scene_prompt, user_message, _history = client.messages[0]
    # Контекст — данные в user-сообщении, а не часть системного сценария.
    assert "CEFR=C1" in user_message
    assert "CEFR=C1" not in scene_prompt
