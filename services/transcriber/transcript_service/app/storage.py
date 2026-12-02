import os
import tempfile
from pathlib import Path
from uuid import UUID

TRANSCRIPT_FILE_MODE = 0o644  # owner read/write, everyone else read (the renderer reads it)
TRANSCRIPT_NAME = "transcript.txt"


class UnsafePathError(ValueError):
    """The path points outside the shared workspace."""


class AudioNotFoundError(FileNotFoundError):
    """The audio file named in the message does not exist."""


class UnsupportedAudioError(ValueError):
    """The audio file is not one of the formats the gateway is allowed to send."""


# The gateway converts every upload to source.m4a; the four agreed formats stay accepted.
AUDIO_EXTENSIONS = (".m4a", ".mp3", ".wav", ".flac")


class Workspace:
    """Files shared with the other services, at the fixed per-job paths of the contract."""

    def __init__(self, root: str | Path, audio_dir: str = "gateway", transcripts_dir: str = "transcriber") -> None:
        self.root = Path(root).resolve()
        self.audio_dir = audio_dir
        self.transcripts_dir = transcripts_dir

    def resolve(self, relative_path: str) -> Path:
        """Absolute path inside the workspace; refuses anything outside it (also via symlinks)."""
        path = (self.root / relative_path).resolve()
        if not path.is_relative_to(self.root):
            raise UnsafePathError(f"{relative_path!r} is outside the workspace")
        return path

    def audio_file(self, job_id: UUID, audio_filename: str) -> Path:
        """/workspace/<audio_dir>/<job_id>/<audio_filename>, which the gateway staged."""
        if not audio_filename.lower().endswith(AUDIO_EXTENSIONS):
            raise UnsupportedAudioError(f"unsupported audio format: {audio_filename}")
        relative = f"{self.audio_dir}/{job_id}/{audio_filename}"
        path = self.resolve(relative)
        if not path.is_file():
            raise AudioNotFoundError(f"audio file not found: {relative}")
        return path

    def transcript_path(self, job_id: UUID) -> str:
        """Relative path of a job's transcript (fixed by the contract)."""
        return f"{self.transcripts_dir}/{job_id}/{TRANSCRIPT_NAME}"

    def transcript_exists(self, job_id: UUID) -> bool:
        return self.resolve(self.transcript_path(job_id)).is_file()

    def reusable_transcript(self, job_id: UUID) -> bool:
        """True only for a complete transcript from an earlier attempt: a regular file
        (not a symlink), non-empty and valid UTF-8. Anything else is transcribed again."""
        path = self.resolve(self.transcript_path(job_id))
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
                return False
            return bool(path.read_text(encoding="utf-8").strip())
        except (OSError, UnicodeDecodeError):
            return False

    def write_transcript(self, job_id: UUID, text: str) -> str:
        """Writes the transcript atomically and returns its relative path.

        Temporary file in the same folder, flushed to disk, then renamed over the
        final name, so the renderer never reads a partial file.
        """
        relative = self.transcript_path(job_id)
        target = self.resolve(relative)
        target.parent.mkdir(parents=True, exist_ok=True)

        fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".transcript.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp:
                tmp.write(text)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.chmod(tmp_name, TRANSCRIPT_FILE_MODE)  # mkstemp creates 0600 files
            os.replace(tmp_name, target)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        return relative
