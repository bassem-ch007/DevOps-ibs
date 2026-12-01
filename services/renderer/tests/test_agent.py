"""Agent tests with a scripted fake model: no Groq call, no network."""

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage

from app.agent import AgentFailedError, RenderAgent, groq_model
from app.policies import get_policy


class ScriptedModel(GenericFakeChatModel):
    """Answers with the given messages in order and records what it was sent."""

    seen: list = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(list(messages))
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


def scripted(*replies) -> ScriptedModel:
    return ScriptedModel(messages=iter(replies), seen=[])


def call(name, args, call_id):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


QUESTIONS = [{"question": f"Q{i}?", "answer": f"A{i}"} for i in range(5)]
SECTIONS = [
    {"heading": "Light", "points": ["Leaves absorb light"]},
    {"heading": "Sugar", "points": ["Glucose is made"]},
]
CLASSIFY_COURSE = call("classify_content", {"content_type": "course", "matches_expected": True}, "c1")


def save(call_id="s1", **overrides):
    fields = {"title": "Photosynthesis", "summary": "How plants make sugar.", "sections": SECTIONS, **overrides}
    return call("save_document", fields, call_id)


async def render(model, render_type="course", max_steps=12):
    agent = RenderAgent(model, max_steps=max_steps)
    return await agent.render("Plants turn light into sugar.", get_policy(render_type))


async def test_agent_classifies_then_saves_a_valid_document():
    model = scripted(CLASSIFY_COURSE, save(questions=QUESTIONS), AIMessage(content="DONE"))

    result = await render(model)

    assert result.document.title == "Photosynthesis"
    assert len(result.document.questions) == 5
    assert result.detected_type == "course"
    assert result.note is None
    assert result.save_attempts == 1
    assert result.markdown.startswith("# Photosynthesis\n")
    assert "## Revision questions" in result.markdown


async def test_incomplete_document_is_sent_back_and_the_agent_fixes_it():
    model = scripted(
        CLASSIFY_COURSE,
        save("s1", questions=QUESTIONS[:2]),  # only 2 of the 5 required questions
        save("s2", questions=QUESTIONS),
        AIMessage(content="DONE"),
    )

    result = await render(model)

    assert result.save_attempts == 2
    assert len(result.document.questions) == 5
    tool_replies = [m for m in model.seen[2] if isinstance(m, ToolMessage)]
    assert "needs at least 5 item(s), got 2" in tool_replies[-1].content


async def test_invalid_arguments_are_sent_back_and_the_agent_fixes_them():
    model = scripted(
        CLASSIFY_COURSE,
        save("s1", title="", questions=QUESTIONS),  # empty title breaks the schema
        save("s2", questions=QUESTIONS),
        AIMessage(content="DONE"),
    )

    result = await render(model)

    assert result.document.title == "Photosynthesis"
    tool_replies = [m for m in model.seen[2] if isinstance(m, ToolMessage)]
    assert "title" in tool_replies[-1].content


async def test_mismatch_note_is_added_to_the_markdown():
    classify = call(
        "classify_content",
        {"content_type": "discussion", "matches_expected": False, "note": "This looks like a discussion."},
        "c1",
    )
    model = scripted(classify, save(questions=QUESTIONS), AIMessage(content="DONE"))

    result = await render(model)

    assert result.detected_type == "discussion"
    assert result.note == "This looks like a discussion."
    assert "> **Note:** This looks like a discussion." in result.markdown


async def test_agent_that_never_saves_fails():
    model = scripted(CLASSIFY_COURSE, AIMessage(content="I am done."))

    with pytest.raises(AgentFailedError, match="without saving"):
        await render(model)


async def test_agent_stuck_in_a_loop_is_stopped_by_the_step_limit():
    endless = [save(f"s{i}", questions=QUESTIONS[:1]) for i in range(50)]  # always incomplete
    model = scripted(*endless)

    with pytest.raises(AgentFailedError, match="step limit"):
        await render(model, max_steps=8)


async def test_the_system_prompt_comes_from_the_policy():
    model = scripted(CLASSIFY_COURSE, save(questions=QUESTIONS), AIMessage(content="DONE"))

    await render(model)

    system, user = model.seen[0][0], model.seen[0][1]
    assert "a course or lecture" in system.content and "in English" in system.content
    assert "<transcript>\nPlants turn light into sugar.\n</transcript>" in user.content


def test_groq_model_is_configured_from_settings():
    model = groq_model("test-key", "openai/gpt-oss-120b", 120)
    assert model.model_name == "openai/gpt-oss-120b"
    assert model.temperature == 0.2
    assert model.request_timeout == 120
    assert model.max_retries == 2


async def test_discussion_policy_needs_key_points():
    classify = call("classify_content", {"content_type": "discussion", "matches_expected": True}, "c1")
    model = scripted(
        classify,
        call("save_document", {"title": "Sync", "summary": "Weekly sync.", "key_points": ["a", "b", "c"]}, "s1"),
        AIMessage(content="DONE"),
    )

    result = await render(model, render_type="discussion")

    assert result.document.key_points == ["a", "b", "c"]
    assert "## Key points" in result.markdown
