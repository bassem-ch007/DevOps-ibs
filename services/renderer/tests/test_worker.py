from uuid import uuid4

import pytest

from app.agent import AgentFailedError, AgentResult
from app.document import Document
from app.schemas import DocumentReadyEvent, JobStatusEvent, TranscriptReadyEvent
from app.storage import Workspace
from app.worker import PermanentJobError, RenderWorker, error_code


class FakeAgent:
    def __init__(self, error: Exception | None = None):
        self.error, self.calls = error, []

    async def render(self, transcript, policy, input_type, language):
        self.calls.append((transcript, policy.name, input_type, language))
        if self.error:
            raise self.error
        document = Document(title="Title", summary="Summary")
        return AgentResult(document, "# Title\n", detected_type="lecture", note=None, save_attempts=1)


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


@pytest.fixture
def workspace(tmp_path):
    ws = Workspace(tmp_path, max_transcript_chars=1000)
    (tmp_path / "transcriber").mkdir()
    (tmp_path / "transcriber" / "job.txt").write_text("Plants turn light into sugar.", encoding="utf-8")
    return ws


def transcript_event(**changes) -> TranscriptReadyEvent:
    data = {
        "event_id": str(uuid4()),
        "event_type": "transcript.ready",
        "job_id": str(uuid4()),
        "attempt": 2,
        "created_at": "2026-12-01T10:00:00Z",
        "transcript_path": "transcriber/job.txt",
        "language": "fr",
        "input_type": "lecture",
        "output_type": "revision_questions",
    }
    data.update(changes)
    return TranscriptReadyEvent.model_validate(data)


async def test_success_writes_the_document_and_publishes_in_order(workspace):
    agent, publisher = FakeAgent(), FakePublisher()
    event = transcript_event()

    result = await RenderWorker(agent, workspace, publisher).handle(event)

    assert agent.calls == [("Plants turn light into sugar.", "revision_questions", "lecture", "fr")]
    assert (workspace.root / result.document_path).read_text(encoding="utf-8") == "# Title\n"
    assert [k for k, _ in publisher.published] == ["job.status", "document.ready", "job.status"]
    assert publisher.statuses() == ["STARTED", "SUCCEEDED"]

    [document] = publisher.documents()
    assert isinstance(document, DocumentReadyEvent)
    assert document.job_id == event.job_id
    assert document.document_path == f"renderer/{event.job_id}/result.md"
    assert (document.language, document.input_type, document.output_type) == ("fr", "lecture", "revision_questions")

    status = publisher.published[0][1]
    assert isinstance(status, JobStatusEvent)
    assert (status.job_id, status.stage, status.attempt) == (event.job_id, "RENDERING", 2)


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
        ({"output_type": "poem"}, "unknown_output_type"),
        ({"transcript_path": "transcriber/missing.txt"}, "transcript_not_found"),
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
    [("   \n", "empty_transcript"), ("x" * 1001, "transcript_too_long")],
)
async def test_unusable_transcripts_fail_permanently(workspace, content, code):
    (workspace.root / "transcriber" / "job.txt").write_text(content, encoding="utf-8")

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

    await RenderWorker(FakeAgent(), workspace, publisher).publish_status(event, "FAILED", "empty_transcript")

    [(key, status)] = publisher.published
    assert key == "job.status"
    assert (status.status, status.error_code, status.attempt) == ("FAILED", "empty_transcript", 2)


def test_error_codes_are_short_and_never_contain_the_message():
    assert error_code(PermanentJobError("empty_transcript", "details")) == "empty_transcript"
    assert error_code(TimeoutError("secret details")) == "TimeoutError"
    assert len(error_code(type("X" * 100, (Exception,), {})())) == 64


async def test_logs_never_contain_the_transcript(workspace, caplog):
    caplog.set_level("INFO")
    await RenderWorker(FakeAgent(), workspace, FakePublisher()).handle(transcript_event())
    assert "Plants turn light into sugar." not in caplog.text
