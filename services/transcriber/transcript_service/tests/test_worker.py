from pathlib import Path
from uuid import uuid4

import groq
import httpx
import pytest

from app.schemas import AudioReadyEvent, TranscriptReadyEvent
from app.storage import Workspace
from app.transcriber import FileTooLargeError
from app.worker import PermanentJobError, TranscriptionWorker


class FakeTranscriber:
    def __init__(self, text="hello world", error: Exception | None = None):
        self.text, self.error, self.calls = text, error, []

    async def transcribe(self, path: Path, language: str | None = None) -> str:
        self.calls.append((path, language))
        if self.error:
            raise self.error
        return self.text


class FakePublisher:
    def __init__(self, error: Exception | None = None):
        self.error, self.published = error, []

    async def publish(self, routing_key, event):
        if self.error:
            raise self.error
        self.published.append((routing_key, event))


def groq_error(cls, status):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/audio/transcriptions")
    return cls("boom", response=httpx.Response(status, request=request), body=None)


@pytest.fixture
def workspace(tmp_path):
    ws = Workspace(tmp_path)
    (tmp_path / "audio_staging").mkdir()
    (tmp_path / "audio_staging" / "job.mp3").write_bytes(b"audio")
    return ws


def audio_event(**changes) -> AudioReadyEvent:
    data = {
        "event_id": str(uuid4()),
        "event_type": "audio.ready",
        "job_id": str(uuid4()),
        "created_at": "2026-12-01T10:00:00Z",
        "file_path": "audio_staging/job.mp3",
        "language": "fr",
        "input_type": "meeting",
        "output_type": "summary",
    }
    data.update(changes)
    return AudioReadyEvent.model_validate(data)


async def test_success_writes_transcript_and_publishes_transcript_ready(workspace):
    transcriber, publisher = FakeTranscriber("bonjour"), FakePublisher()
    event = audio_event()

    result = await TranscriptionWorker(transcriber, workspace, publisher).handle(event)

    assert transcriber.calls == [(workspace.root / "audio_staging" / "job.mp3", "fr")]
    assert (workspace.root / result.transcript_path).read_text(encoding="utf-8") == "bonjour"
    [(routing_key, published)] = publisher.published
    assert routing_key == "transcript.ready"
    assert isinstance(published, TranscriptReadyEvent)
    assert published.job_id == event.job_id
    assert (published.language, published.input_type, published.output_type) == ("fr", "meeting", "summary")


async def test_duplicate_delivery_republishes_without_calling_groq_again(workspace):
    event = audio_event()
    workspace.write_transcript(event.job_id, "already done")
    transcriber, publisher = FakeTranscriber(), FakePublisher()

    result = await TranscriptionWorker(transcriber, workspace, publisher).handle(event)

    assert transcriber.calls == []
    assert result.transcript_path == f"transcripts/{event.job_id}.txt"
    assert len(publisher.published) == 1


@pytest.mark.parametrize(
    ("event_changes", "error", "code"),
    [
        ({"file_path": "audio_staging/missing.mp3"}, None, "audio_not_found"),
        ({}, FileTooLargeError("too big"), "file_too_large"),
        ({}, groq_error(groq.BadRequestError, 400), "groq_bad_request"),
        ({}, groq_error(groq.UnprocessableEntityError, 422), "groq_unprocessable"),
    ],
)
async def test_job_problems_fail_permanently(workspace, event_changes, error, code):
    publisher = FakePublisher()
    worker = TranscriptionWorker(FakeTranscriber(error=error), workspace, publisher)

    with pytest.raises(PermanentJobError) as info:
        await worker.handle(audio_event(**event_changes))

    assert info.value.code == code
    assert publisher.published == []


async def test_symlink_escape_fails_permanently(workspace, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "secret.mp3"
    outside.write_bytes(b"x")
    try:
        (workspace.root / "audio_staging" / "link.mp3").symlink_to(outside)
    except OSError:
        pytest.skip("creating symlinks is not allowed on this machine")

    with pytest.raises(PermanentJobError) as info:
        await TranscriptionWorker(FakeTranscriber(), workspace, FakePublisher()).handle(
            audio_event(file_path="audio_staging/link.mp3")
        )
    assert info.value.code == "unsafe_path"


@pytest.mark.parametrize(
    "error",
    [
        groq_error(groq.RateLimitError, 429),
        groq_error(groq.InternalServerError, 503),
        groq_error(groq.AuthenticationError, 401),
        groq.APIConnectionError(request=httpx.Request("POST", "https://api.groq.com")),
        RuntimeError("unexpected"),
    ],
)
async def test_temporary_problems_are_raised_for_a_retry(workspace, error):
    publisher = FakePublisher()
    worker = TranscriptionWorker(FakeTranscriber(error=error), workspace, publisher)

    with pytest.raises(type(error)):
        await worker.handle(audio_event())

    assert publisher.published == []


async def test_publish_failure_is_retried_and_keeps_the_transcript(workspace):
    event = audio_event()
    transcriber = FakeTranscriber("text")
    worker = TranscriptionWorker(transcriber, workspace, FakePublisher(error=ConnectionError("broker down")))

    with pytest.raises(ConnectionError):
        await worker.handle(event)

    # The transcript is kept, so the retry only republishes instead of calling Groq again.
    assert workspace.transcript_exists(event.job_id)
    retry_publisher = FakePublisher()
    await TranscriptionWorker(transcriber, workspace, retry_publisher).handle(event)
    assert len(transcriber.calls) == 1
    assert len(retry_publisher.published) == 1


async def test_logs_never_contain_the_transcript(workspace, caplog):
    caplog.set_level("INFO")
    await TranscriptionWorker(FakeTranscriber("very private words"), workspace, FakePublisher()).handle(audio_event())

    assert "very private words" not in caplog.text
