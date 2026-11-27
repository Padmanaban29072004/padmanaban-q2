from app.services.voice import build_system_prompt, new_session_id
from app.models.agent import Agent


def test_new_session_id_unique():
    a = new_session_id()
    b = new_session_id()
    assert a != b
    assert len(a) > 10


def test_build_system_prompt_includes_rag():
    agent = Agent(
        owner_id=1,
        name="Test",
        system_prompt="Base prompt.",
        personality="Friendly",
    )
    prompt = build_system_prompt(agent, ["Library closes at 9 PM"])
    assert "Base prompt." in prompt
    assert "Friendly" in prompt
    assert "Library closes at 9 PM" in prompt
    assert "voice" in prompt.lower()
