"""Upload validation and conversion of every accepted audio file to source.m4a.

Accepted input: .mp3, .wav, .m4a, .flac (SERVICE_SPEC.md). The file signature is checked
first (cheap filter); ffmpeg then decodes it fully and re-encodes it as AAC in an MP4
container, which also proves the file is real audio. Team decision 2026-12-02: the
transcriber always receives source.m4a.
"""

import asyncio
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = (".mp3", ".wav", ".m4a", ".flac")
OUTPUT_NAME = "source.m4a"
HEADER_BYTES = 16


class AudioConversionError(Exception):
    """ffmpeg could not decode or encode the file (not audio, corrupt, or no audio stream)."""


def valid_header(ext: str, header: bytes) -> bool:
    """Checks the magic bytes for the four accepted formats."""
    if ext == ".wav":
        return header.startswith(b"RIFF") and header[8:12] == b"WAVE"
    if ext == ".flac":
        return header.startswith(b"fLaC")
    if ext == ".m4a":
        return len(header) >= 12 and header[4:8] == b"ftyp"
    if ext == ".mp3":
        # ID3 tag, or an MPEG audio frame sync (11 set bits)
        return header.startswith(b"ID3") or (
            len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0
        )
    return False


def ffmpeg_command(binary: str, source: Path, target: Path, bitrate: str) -> list[str]:
    """Mono 16 kHz AAC: what Whisper uses anyway, and small enough for Groq's upload limit."""
    return [
        binary,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:a:0",  # first audio stream only; fails if there is none
        "-vn",
        "-sn",
        "-dn",
        "-map_metadata",
        "-1",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "aac",
        "-b:a",
        bitrate,
        "-movflags",
        "+faststart",
        "-f",
        "mp4",
        str(target),
    ]


async def convert_to_m4a(
    source: Path, directory: Path, *, binary: str, bitrate: str, timeout: float
) -> Path:
    """Converts source into directory/source.m4a atomically and returns the final path."""
    temporary = directory / ".source.m4a.part"
    final = directory / OUTPUT_NAME
    process = await asyncio.create_subprocess_exec(
        *ffmpeg_command(binary, source, temporary, bitrate),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except TimeoutError:
        process.kill()
        await process.wait()
        temporary.unlink(missing_ok=True)
        raise AudioConversionError("AUDIO_CONVERSION_TIMEOUT") from None

    if process.returncode != 0 or not temporary.is_file() or temporary.stat().st_size == 0:
        temporary.unlink(missing_ok=True)
        # ffmpeg's message may contain the path but never user data; keep it out of logs anyway.
        logger.info(
            "ffmpeg rejected an upload (exit %s, %d bytes stderr)",
            process.returncode,
            len(stderr or b""),
        )
        raise AudioConversionError("AUDIO_NOT_DECODABLE")

    os.chmod(temporary, 0o644)  # the transcriber runs as another user
    os.replace(temporary, final)
    return final
