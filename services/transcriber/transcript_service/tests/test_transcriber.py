from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.transcriber import FileTooLargeError, GroqTranscriber


def make_transcriber(create_mock: AsyncMock, max_file_bytes: int = 24_000_000) -> GroqTranscriber:
    transcriber = GroqTranscriber(api_key="test-key", model="whisper-large-v3", max_file_bytes=max_file_bytes)
    transcriber._client.audio.transcriptions.create = create_mock
    return transcriber


def audio_file(tmp_path, name="job.mp3", size=10):
    path = tmp_path / name
    path.write_bytes(b"x" * size)
    return path


async def test_sends_file_to_groq_and_returns_clean_text(tmp_path):
    path = audio_file(tmp_path)
    create = AsyncMock(return_value=SimpleNamespace(text="  hello world \n"))

    text = await make_transcriber(create).transcribe(path)

    assert text == "hello world"
    kwargs = create.call_args.kwargs
    assert kwargs["file"] == ("job.mp3", b"x" * 10)
    assert kwargs["model"] == "whisper-large-v3"
    assert kwargs["response_format"] == "json"
    assert "language" not in kwargs


async def test_audio_language_is_passed_to_groq_when_known(tmp_path):
    create = AsyncMock(return_value=SimpleNamespace(text="bonjour"))

    await make_transcriber(create).transcribe(audio_file(tmp_path), language="fr")

    assert create.call_args.kwargs["language"] == "fr"


async def test_groq_errors_are_not_swallowed(tmp_path):
    create = AsyncMock(side_effect=RuntimeError("groq down"))

    with pytest.raises(RuntimeError, match="groq down"):
        await make_transcriber(create).transcribe(audio_file(tmp_path))


async def test_file_over_the_limit_is_rejected_before_calling_groq(tmp_path):
    create = AsyncMock()
    path = audio_file(tmp_path, size=2048)  # 2 KB

    with pytest.raises(FileTooLargeError, match="over the"):
        await make_transcriber(create, max_file_bytes=1000).transcribe(path)  # 1 KB limit
    create.assert_not_called()


async def test_file_under_the_limit_is_sent(tmp_path):
    create = AsyncMock(return_value=SimpleNamespace(text="ok"))
    path = audio_file(tmp_path, size=512)

    assert await make_transcriber(create, max_file_bytes=1000).transcribe(path) == "ok"


async def test_limit_is_24_million_bytes_exactly(tmp_path):
    create = AsyncMock(return_value=SimpleNamespace(text="ok"))
    exact = audio_file(tmp_path, name="exact.m4a", size=24_000_000)
    over = audio_file(tmp_path, name="over.m4a", size=24_000_001)

    assert await make_transcriber(create).transcribe(exact) == "ok"
    with pytest.raises(FileTooLargeError):
        await make_transcriber(create).transcribe(over)
