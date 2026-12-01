import asyncio
from pathlib import Path
from typing import Protocol

from groq import AsyncGroq


class Transcriber(Protocol):
    async def transcribe(self, path: Path, language: str | None = None) -> str: ...


class FileTooLargeError(ValueError):
    pass


class GroqTranscriber:
    """Sends one audio file to Groq Whisper and returns its text."""

    def __init__(self, api_key: str, model: str, max_file_mb: float = 25) -> None:
        self._client = AsyncGroq(api_key=api_key)
        self._model = model
        self._max_bytes = int(max_file_mb * 1024 * 1024)

    async def transcribe(self, path: Path, language: str | None = None) -> str:
        size = path.stat().st_size
        if size > self._max_bytes:
            raise FileTooLargeError(
                f"{path.name} is {size / 1024 / 1024:.1f} MB, over the {self._max_bytes / 1024 / 1024:.0f} MB limit"
            )
        data = await asyncio.to_thread(path.read_bytes)
        options = {"language": language} if language else {}
        result = await self._client.audio.transcriptions.create(
            file=(path.name, data),
            model=self._model,
            response_format="json",
            **options,
        )
        return result.text.strip()
