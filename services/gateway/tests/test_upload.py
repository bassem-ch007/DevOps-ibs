"""POST /jobs and GET /jobs/{id} (GW-01, GW-02, GW-03, m4a conversion)."""

import shutil
import struct
import subprocess
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest

from app.api.routes.auth import get_current_user
from app.jobs import audio as audio_module
from app.jobs.models import Job
from app.main import app
from app.messaging.models import OutboxEvent

HEADERS = {"Origin": "https://app.lithoapp.online", "X-CSRF-Token": "test"}
HAS_FFMPEG = shutil.which("ffmpeg") is not None
needs_ffmpeg = pytest.mark.skipif(
    not HAS_FFMPEG, reason="ffmpeg not installed (runs in the Docker test image)"
)


def wav_bytes(total_size: int = 44 + 32000) -> bytes:
    """A silent 16 kHz mono 16-bit WAV of exactly total_size bytes."""
    data = total_size - 44
    header = b"RIFF" + struct.pack("<I", 36 + data) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16)
    header += b"data" + struct.pack("<I", data)
    return header + bytes(data)


@pytest.fixture(scope="session")
def samples(tmp_path_factory):
    """One second of tone in each accepted format, made with ffmpeg."""
    if not HAS_FFMPEG:
        return {}
    folder = tmp_path_factory.mktemp("samples")
    files = {}
    for ext, codec in (
        (".mp3", "libmp3lame"),
        (".wav", "pcm_s16le"),
        (".m4a", "aac"),
        (".flac", "flac"),
    ):
        path = folder / f"tone{ext}"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440:duration=1",
                "-c:a",
                codec,
                str(path),
            ],
            check=True,
        )
        files[ext] = path.read_bytes()
    return files


@pytest.fixture
def user():
    return SimpleNamespace(id=uuid4(), email="user@example.com", is_active=True)


@pytest.fixture
def client(api_client, user):
    app.dependency_overrides[get_current_user] = lambda: user
    yield api_client


@pytest.fixture
def db(client):
    """The mocked session used by the route (see conftest.api_client)."""
    from app.db.dependencies import get_db

    session = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.execute = AsyncMock()

    async def override():
        yield session

    app.dependency_overrides[get_db] = override
    return session


def workdir():
    return app.state.settings.gateway_work_dir


def post(client, content: bytes, filename="talk.wav", render_type="course", **data):
    return client.post(
        "/jobs",
        headers=HEADERS,
        files={"audio": (filename, content, "application/octet-stream")},
        data={"render_type": render_type, **data},
    )


@needs_ffmpeg
@pytest.mark.parametrize("ext", [".mp3", ".wav", ".m4a", ".flac"])
def test_each_accepted_format_is_converted_to_m4a_and_queued(client, db, samples, ext):
    response = post(client, samples[ext], filename=f"lecture{ext.upper()}")

    assert response.status_code == 202, response.text
    body = response.json()
    job_id = UUID(body["job_id"])
    assert body["status"] == "QUEUED"

    folder = workdir() / str(job_id)
    assert sorted(p.name for p in folder.iterdir()) == ["source.m4a"]
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_name,channels,sample_rate",
            "-of",
            "csv=p=0",
            str(folder / "source.m4a"),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert probe.stdout.strip() == "aac,16000,1"

    added = [call.args[0] for call in db.add.call_args_list]
    job = next(a for a in added if isinstance(a, Job))
    event = next(a for a in added if isinstance(a, OutboxEvent))
    assert (job.id, job.audio_filename, job.render_type) == (job_id, "source.m4a", "course")
    payload = event.payload
    assert payload["event_type"] == "audio.ready"
    assert payload["job_id"] == str(job_id)
    assert payload["audio_filename"] == "source.m4a"
    assert payload["file_path"] == f"gateway/{job_id}/source.m4a"
    assert (payload["schema_version"], payload["attempt"], payload["language"]) == (1, 1, "en")
    db.commit.assert_awaited_once()


@needs_ffmpeg
def test_exact_size_limit_is_accepted(client, db):
    response = post(client, wav_bytes(24_000_000))
    assert response.status_code == 202, response.text


def test_one_byte_over_the_limit_is_413(client, db):
    response = post(client, wav_bytes(24_000_001))
    assert response.status_code == 413
    assert list(workdir().iterdir()) == []
    db.commit.assert_not_called()


def test_huge_declared_body_is_refused_before_parsing(client, db):
    response = client.post(
        "/jobs",
        headers={
            **HEADERS,
            "Content-Length": str(30_000_000),
            "Content-Type": "multipart/form-data; boundary=x",
        },
        content=b"",
    )
    assert response.status_code == 413


@pytest.mark.parametrize("language", ["fr", "ar", "de"])
def test_only_english_is_accepted(client, db, language):
    response = post(client, wav_bytes(), language=language)
    assert response.status_code == 422
    assert "English" in response.json()["detail"]


def test_language_en_is_accepted_for_compatibility(client, db, monkeypatch):
    fake_convert(monkeypatch)
    assert post(client, wav_bytes(), language="en").status_code == 202


@pytest.mark.parametrize("filename", ["a.ogg", "a.webm", "a.mpeg", "a.txt", "noextension"])
def test_other_formats_are_refused(client, db, filename):
    assert post(client, wav_bytes(), filename=filename).status_code == 422


def test_unknown_render_type_is_refused(client, db):
    assert post(client, wav_bytes(), render_type="poem").status_code == 422


def test_empty_file_is_refused(client, db):
    response = post(client, b"")
    assert response.status_code == 422
    assert list(workdir().iterdir()) == []


def test_content_not_matching_the_extension_is_refused(client, db):
    response = post(client, b"this is not audio at all", filename="talk.mp3")
    assert response.status_code == 422
    assert list(workdir().iterdir()) == []


@needs_ffmpeg
def test_undecodable_audio_is_refused(client, db):
    # A valid WAV header followed by garbage that claims another format.
    broken = b"RIFF" + struct.pack("<I", 100) + b"WAVE" + b"junkjunkjunk" * 10
    response = post(client, broken)
    assert response.status_code == 422
    assert response.json()["detail"] == "Audio could not be decoded"
    assert list(workdir().iterdir()) == []


def fake_convert(monkeypatch):
    async def convert(source, directory, **_):
        final = directory / "source.m4a"
        final.write_bytes(b"\x00\x00\x00\x18ftypM4A ")
        return final

    monkeypatch.setattr("app.api.routes.jobs.convert_to_m4a", convert)


def test_database_failure_rolls_back_and_removes_the_files(client, db, monkeypatch):
    fake_convert(monkeypatch)
    db.commit.side_effect = RuntimeError("db down")

    with pytest.raises(RuntimeError):
        post(client, wav_bytes())

    db.rollback.assert_awaited()
    assert list(workdir().iterdir()) == []


def test_upload_requires_login(api_client):
    app.dependency_overrides.pop(get_current_user, None)
    response = post(api_client, wav_bytes())
    assert response.status_code == 401


def test_upload_requires_trusted_origin(client, db):
    response = client.post(
        "/jobs",
        headers={"Origin": "https://evil.example", "X-CSRF-Token": "x"},
        files={"audio": ("a.wav", wav_bytes(), "audio/wav")},
        data={"render_type": "course"},
    )
    assert response.status_code == 403


def test_get_job_returns_status_only(client, db, user):
    job = Job(
        id=uuid4(),
        user_id=user.id,
        render_type="discussion",
        audio_filename="source.m4a",
        status="PROCESSING",
        stage="RENDERING",
        email_status="PENDING",
        created_at=datetime(2026, 12, 2, 12, 0, tzinfo=UTC),
        updated_at=datetime(2026, 12, 2, 12, 1, tzinfo=UTC),
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = job
    db.execute.return_value = result

    response = client.get(f"/jobs/{job.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["job_id"] == str(job.id)
    assert (body["status"], body["stage"], body["email_status"]) == (
        "PROCESSING",
        "RENDERING",
        "PENDING",
    )
    assert "audio_filename" not in body
    assert set(body) == {
        "job_id",
        "render_type",
        "status",
        "stage",
        "error_code",
        "email_status",
        "email_error_code",
        "created_at",
        "updated_at",
        "completed_at",
        "email_sent_at",
    }


def test_other_users_job_is_404(client, db):
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    db.execute.return_value = result
    assert client.get(f"/jobs/{uuid4()}").status_code == 404


def test_ffmpeg_command_normalises_to_mono_16k_aac(tmp_path):
    command = audio_module.ffmpeg_command("ffmpeg", tmp_path / "in.wav", tmp_path / "out", "32k")
    joined = " ".join(command)
    for part in ("-ac 1", "-ar 16000", "-c:a aac", "-b:a 32k", "-map 0:a:0", "-f mp4", "-nostdin"):
        assert part in joined
