from uuid import uuid4

import groq
import httpx
import pytest

from app.agent import AgentFailedError, AgentResult
from app.document import Document
from app.schemas import DocumentReadyEvent, JobStatusEvent, TranscriptReadyEvent
from app.storage import Workspace
from app.worker import PermanentJobError, RenderWorker, error_code

JOB_ID = uuid4()


class FakeAgent:
    def __init__(self, error: Exception | None = None):
        self.error, self.calls = error, []

    async def render(self, transcript, policy):
        self.calls.append((transcript, policy.name))
        if self.error:
            raise self.error
        document = Document(title="Title", summary="Summary")
        return AgentResult(document, "# Title\n", detected_type="course", note=None, save_attempts=1)


class FakePublisher:
    def __init__(self, fail_on: str | None = None):
        self.fail_on, self.published = fail_on, []

    async def publish(self, routing_key, event):
        if routing_key == self.fail_on:
            raise ConnectionError("broker down")
        self.published.append((routing_key, event))

    def statuses(self):
        return [e.status for k, e in self.published if k == "job.status"]

    def documents(self):
        return [e for k, e in self.published if k == "document.ready"]


def write_transcript(workspace, text, job_id=JOB_ID):
    path = workspace.root / "transcriber" / str(job_id) / "transcript.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def workspace(tmp_path):
    ws = Workspace(tmp_path, max_transcript_chars=1000)
    write_transcript(ws, "Plants turn light into sugar.")
    return ws


def transcript_event(**changes) -> TranscriptReadyEvent:
    data = {
        "event_id": str(uuid4()),
        "event_type": "transcript.ready",
        "job_id": str(JOB_ID),
        "attempt": 2,
        "created_at": "2026-12-01T10:00:00Z",
        "render_type": "course",
    }
    data.update(changes)
    return TranscriptReadyEvent.model_validate(data)


def document_file(workspace, job_id=JOB_ID):
    return workspace.root / "renderer" / str(job_id) / "result.md"


async def test_success_writes_the_document_and_publishes_in_order(workspace):
    agent, publisher = FakeAgent(), FakePublisher()
    event = transcript_event()

    result = await RenderWorker(agent, workspace, publisher).handle(event)

    assert agent.calls == [("Plants turn light into sugar.", "course")]
    assert document_file(workspace).read_text(encoding="utf-8") == "# Title\n"
    assert [k for k, _ in publisher.published] == ["job.status", "document.ready", "job.status"]
    assert publisher.statuses() == ["STARTED", "SUCCEEDED"]

    [document] = publisher.documents()
    assert document is result
    assert isinstance(document, DocumentReadyEvent)
    assert document.job_id == event.job_id

    status = publisher.published[0][1]
    assert isinstance(status, JobStatusEvent)
    assert (status.job_id, status.stage, status.attempt) == (event.job_id, "RENDERING", 2)


async def test_discussion_uses_the_discussion_policy(workspace):
    agent = FakeAgent()
    await RenderWorker(agent, workspace, FakePublisher()).handle(transcript_event(render_type="discussion"))
    assert agent.calls[0][1] == "discussion"


async def test_duplicate_delivery_republishes_without_calling_the_agent(workspace):
    event = transcript_event()
    workspace.write_document(event.job_id, "# Already done\n")
    agent, publisher = FakeAgent(), FakePublisher()

    await RenderWorker(agent, workspace, publisher).handle(event)

    assert agent.calls == []
    assert len(publisher.documents()) == 1
    assert publisher.statuses() == ["STARTED", "SUCCEEDED"]


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"render_type": "poem"}, "UNKNOWN_RENDER_TYPE"),
        ({"job_id": str(uuid4())}, "TRANSCRIPT_NOT_FOUND"),
    ],
)
async def test_job_problems_fail_permanently(workspace, changes, code):
    agent, publisher = FakeAgent(), FakePublisher()

    with pytest.raises(PermanentJobError) as info:
        await RenderWorker(agent, workspace, publisher).handle(transcript_event(**changes))

    assert info.value.code == code
    assert agent.calls == []
    assert publisher.documents() == []
    assert publisher.statuses() == ["STARTED"]  # FAILED is published by the consumer


@pytest.mark.parametrize(
    ("content", "code"),
    [("   \n", "EMPTY_TRANSCRIPT"), ("x" * 1001, "TRANSCRIPT_TOO_LONG")],
)
async def test_unusable_transcripts_fail_permanently(workspace, content, code):
    write_transcript(workspace, content)

    with pytest.raises(PermanentJobError) as info:
        await RenderWorker(FakeAgent(), workspace, FakePublisher()).handle(transcript_event())

    assert info.value.code == code


@pytest.mark.parametrize("error", [AgentFailedError("no document"), TimeoutError("groq slow"), RuntimeError("bug")])
async def test_temporary_problems_are_raised_for_a_retry(workspace, error):
    publisher = FakePublisher()
    event = transcript_event()

    with pytest.raises(type(error)):
        await RenderWorker(FakeAgent(error=error), workspace, publisher).handle(event)

    assert publisher.documents() == []
    assert not workspace.document_exists(event.job_id)


async def test_publish_failure_keeps_the_document_so_the_retry_skips_the_agent(workspace):
    event = transcript_event()
    agent = FakeAgent()

    with pytest.raises(ConnectionError):
        await RenderWorker(agent, workspace, FakePublisher(fail_on="document.ready")).handle(event)

    assert workspace.document_exists(event.job_id)
    retry_publisher = FakePublisher()
    await RenderWorker(agent, workspace, retry_publisher).handle(event)
    assert len(agent.calls) == 1
    assert len(retry_publisher.documents()) == 1


async def test_publish_status_for_the_consumer(workspace):
    publisher = FakePublisher()
    event = transcript_event()

    await RenderWorker(FakeAgent(), workspace, publisher).publish_status(event, "FAILED", "EMPTY_TRANSCRIPT")

    [(key, status)] = publisher.published
    assert key == "job.status"
    assert (status.status, status.error_code, status.attempt) == ("FAILED", "EMPTY_TRANSCRIPT", 2)


def groq_error(cls, status):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return cls("boom", response=httpx.Response(status, request=request), body=None)


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (PermanentJobError("EMPTY_TRANSCRIPT", "details"), "EMPTY_TRANSCRIPT"),
        (AgentFailedError("no document"), "AGENT_FAILED"),
        (TimeoutError("secret details"), "LLM_TIMEOUT"),
        (groq.APITimeoutError(request=httpx.Request("POST", "https://api.groq.com")), "LLM_TIMEOUT"),
        (groq_error(groq.RateLimitError, 429), "LLM_RATE_LIMIT"),
        (groq_error(groq.AuthenticationError, 401), "LLM_AUTH"),
        (groq_error(groq.InternalServerError, 503), "LLM_UNAVAILABLE"),
        (groq.APIConnectionError(request=httpx.Request("POST", "https://api.groq.com")), "LLM_UNAVAILABLE"),
        (groq_error(groq.BadRequestError, 400), "LLM_ERROR"),
        (ConnectionError("broker down"), "BROKER_ERROR"),
        (PermissionError("denied"), "STORAGE_ERROR"),
        (RuntimeError("secret details"), "INTERNAL_ERROR"),
    ],
)
def test_error_codes_are_short_upper_case_and_never_contain_the_message(error, code):
    assert error_code(error) == code


async def test_logs_never_contain_the_transcript(workspace, caplog):
    caplog.set_level("INFO")
    await RenderWorker(FakeAgent(), workspace, FakePublisher()).handle(transcript_event())
    assert "Plants turn light into sugar." not in caplog.text


async def test_truncated_document_is_rendered_again(workspace):
    event = transcript_event()
    folder = workspace.root / "renderer" / str(event.job_id)
    folder.mkdir(parents=True)
    (folder / "result.md").write_text("half a docu", encoding="utf-8")
    agent = FakeAgent()

    await RenderWorker(agent, workspace, FakePublisher()).handle(event)

    assert len(agent.calls) == 1
    assert document_file(workspace).read_text(encoding="utf-8") == "# Title\n"
