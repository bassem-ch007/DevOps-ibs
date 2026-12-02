from pathlib import Path
from uuid import uuid4

import groq
import httpx
import pytest

from app.schemas import AudioReadyEvent, JobStatusEvent, TranscriptReadyEvent
from app.storage import Workspace
from app.transcriber import FileTooLargeError
from app.worker import PermanentJobError, TranscriptionWorker, error_code


class FakeTranscriber:
    def __init__(self, text="hello world", error: Exception | None = None):
        self.text, self.error, self.calls = text, error, []

    async def transcribe(self, path: Path, language: str | None = None) -> str:
        self.calls.append((path, language))
        if self.error:
            raise self.error
        return self.text


class FakePublisher:
    """Records published events; fail_on makes publishing to that routing key fail."""

    def __init__(self, fail_on: str | None = None, error: Exception | None = None):
        self.fail_on, self.error, self.published = fail_on, error or ConnectionError("broker down"), []

    async def publish(self, routing_key, event):
        if routing_key == self.fail_on:
            raise self.error
        self.published.append((routing_key, event))

    def by_key(self, routing_key):
        return [event for key, event in self.published if key == routing_key]

    def statuses(self):
        return [event.status for event in self.by_key("job.status")]


def groq_error(cls, status):
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/audio/transcriptions")
    return cls("boom", response=httpx.Response(status, request=request), body=None)


def audio_event(**changes) -> AudioReadyEvent:
    data = {
        "event_id": str(uuid4()),
        "event_type": "audio.ready",
        "job_id": str(uuid4()),
        "created_at": "2026-12-01T10:00:00Z",
        "render_type": "course",
        "audio_filename": "source.m4a",
    }
    data.update(changes)
    return AudioReadyEvent.model_validate(data)


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path)


@pytest.fixture
def event(workspace):
    event = audio_event()
    folder = workspace.root / "gateway" / str(event.job_id)
    folder.mkdir(parents=True)
    (folder / "source.m4a").write_bytes(b"audio")
    return event


async def test_success_writes_transcript_and_publishes_events(workspace, event):
    transcriber, publisher = FakeTranscriber("good morning"), FakePublisher()

    result = await TranscriptionWorker(transcriber, workspace, publisher).handle(event)

    assert transcriber.calls == [(workspace.root / "gateway" / str(event.job_id) / "source.m4a", "en")]
    transcript = workspace.root / "transcriber" / str(event.job_id) / "transcript.txt"
    assert transcript.read_text(encoding="utf-8") == "good morning"
    [published] = publisher.by_key("transcript.ready")
    assert published is result
    assert isinstance(published, TranscriptReadyEvent)
    assert (published.job_id, published.render_type) == (event.job_id, "course")
    assert publisher.statuses() == ["STARTED", "SUCCEEDED"]
    assert all(isinstance(s, JobStatusEvent) and s.stage == "TRANSCRIBING" for s in publisher.by_key("job.status"))


async def test_transcript_ready_is_published_before_succeeded(workspace, event):
    publisher = FakePublisher()
    await TranscriptionWorker(FakeTranscriber(), workspace, publisher).handle(event)
    assert [key for key, _ in publisher.published] == ["job.status", "transcript.ready", "job.status"]


async def test_configured_language_is_sent_to_groq(workspace, event):
    transcriber = FakeTranscriber()
    await TranscriptionWorker(transcriber, workspace, FakePublisher(), language="fr").handle(event)
    assert transcriber.calls[0][1] == "fr"


async def test_duplicate_delivery_republishes_without_calling_groq_again(workspace, event):
    workspace.write_transcript(event.job_id, "already done")
    transcriber, publisher = FakeTranscriber(), FakePublisher()

    await TranscriptionWorker(transcriber, workspace, publisher).handle(event)

    assert transcriber.calls == []
    assert len(publisher.by_key("transcript.ready")) == 1
    assert publisher.statuses() == ["STARTED", "SUCCEEDED"]


@pytest.mark.parametrize(
    ("event_changes", "error", "code"),
    [
        ({"audio_filename": "missing.m4a"}, None, "AUDIO_NOT_FOUND"),
        ({}, FileTooLargeError("too big"), "FILE_TOO_LARGE"),
        ({}, groq_error(groq.BadRequestError, 400), "AUDIO_REJECTED"),
        ({}, groq_error(groq.UnprocessableEntityError, 422), "AUDIO_REJECTED"),
    ],
)
async def test_job_problems_fail_permanently(workspace, event, event_changes, error, code):
    publisher = FakePublisher()
    worker = TranscriptionWorker(FakeTranscriber(error=error), workspace, publisher)

    with pytest.raises(PermanentJobError) as info:
        await worker.handle(event.model_copy(update=event_changes))

    assert info.value.code == code
    assert error_code(info.value) == code
    assert publisher.by_key("transcript.ready") == []
    assert publisher.statuses() == ["STARTED"]  # FAILED is published by the consumer


async def test_symlink_escape_fails_permanently(workspace, event, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "secret.mp3"
    outside.write_bytes(b"x")
    try:
        (workspace.root / "gateway" / str(event.job_id) / "link.m4a").symlink_to(outside)
    except OSError:
        pytest.skip("creating symlinks is not allowed on this machine")

    with pytest.raises(PermanentJobError) as info:
        await TranscriptionWorker(FakeTranscriber(), workspace, FakePublisher()).handle(
            event.model_copy(update={"audio_filename": "link.m4a"})
        )
    assert info.value.code == "UNSAFE_PATH"


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (groq_error(groq.RateLimitError, 429), "GROQ_RATE_LIMIT"),
        (groq_error(groq.InternalServerError, 503), "GROQ_UNAVAILABLE"),
        (groq_error(groq.AuthenticationError, 401), "GROQ_AUTH"),
        (groq.APIConnectionError(request=httpx.Request("POST", "https://api.groq.com")), "GROQ_UNAVAILABLE"),
        (groq.APITimeoutError(request=httpx.Request("POST", "https://api.groq.com")), "GROQ_TIMEOUT"),
        (TimeoutError(), "GROQ_TIMEOUT"),
        (PermissionError("denied"), "STORAGE_ERROR"),
        (RuntimeError("unexpected"), "INTERNAL_ERROR"),
    ],
)
async def test_temporary_problems_are_raised_for_a_retry(workspace, event, error, code):
    publisher = FakePublisher()
    worker = TranscriptionWorker(FakeTranscriber(error=error), workspace, publisher)

    with pytest.raises(type(error)) as info:
        await worker.handle(event)

    assert error_code(info.value) == code
    assert publisher.by_key("transcript.ready") == []


def test_broker_errors_have_their_own_code():
    assert error_code(ConnectionError("down")) == "BROKER_ERROR"


async def test_publish_failure_is_retried_and_keeps_the_transcript(workspace, event):
    transcriber = FakeTranscriber("text")
    worker = TranscriptionWorker(transcriber, workspace, FakePublisher(fail_on="transcript.ready"))

    with pytest.raises(ConnectionError):
        await worker.handle(event)

    # The transcript is kept, so the retry only republishes instead of calling Groq again.
    assert workspace.transcript_exists(event.job_id)
    retry_publisher = FakePublisher()
    await TranscriptionWorker(transcriber, workspace, retry_publisher).handle(event)
    assert len(transcriber.calls) == 1
    assert len(retry_publisher.by_key("transcript.ready")) == 1


async def test_publish_status_carries_attempt_and_code(workspace, event):
    publisher = FakePublisher()
    await TranscriptionWorker(FakeTranscriber(), workspace, publisher).publish_status(
        event.model_copy(update={"attempt": 3}), "FAILED", "GROQ_TIMEOUT"
    )
    [status] = publisher.by_key("job.status")
    assert (status.job_id, status.status) == (event.job_id, "FAILED")
    assert (status.attempt, status.error_code) == (3, "GROQ_TIMEOUT")


async def test_logs_never_contain_the_transcript(workspace, event, caplog):
    caplog.set_level("INFO")
    await TranscriptionWorker(FakeTranscriber("very private words"), workspace, FakePublisher()).handle(event)
    assert "very private words" not in caplog.text


async def test_empty_or_corrupt_transcript_is_transcribed_again(workspace, event):
    folder = workspace.root / "transcriber" / str(event.job_id)
    folder.mkdir(parents=True)
    (folder / "transcript.txt").write_bytes(b"")
    transcriber = FakeTranscriber("fresh text")

    await TranscriptionWorker(transcriber, workspace, FakePublisher()).handle(event)

    assert len(transcriber.calls) == 1
    assert (folder / "transcript.txt").read_text(encoding="utf-8") == "fresh text"


async def test_unsupported_audio_fails_permanently(workspace, event):
    with pytest.raises(PermanentJobError) as info:
        await TranscriptionWorker(FakeTranscriber(), workspace, FakePublisher()).handle(
            event.model_copy(update={"audio_filename": "source.ogg"})
        )
    assert info.value.code == "UNSUPPORTED_AUDIO"
