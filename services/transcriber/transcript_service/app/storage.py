import os
import tempfile
from pathlib import Path
from uuid import UUID

TRANSCRIPT_FILE_MODE = 0o644  # owner read/write, everyone else read


class UnsafePathError(ValueError):
    """The path points outside the shared workspace."""


class AudioNotFoundError(FileNotFoundError):
    """The audio file named in the message does not exist."""


class Workspace:
    """Files shared with the other services, all under one root directory."""

    def __init__(self, root: str | Path, transcripts_dir: str = "transcripts") -> None:
        self.root = Path(root).resolve()
        self.transcripts_dir = transcripts_dir

    def resolve(self, relative_path: str) -> Path:
        """Absolute path for a message path; refuses anything outside the workspace (also via symlinks)."""
        path = (self.root / relative_path).resolve()
        if not path.is_relative_to(self.root):
            raise UnsafePathError(f"{relative_path!r} is outside the workspace")
        return path

    def audio_file(self, relative_path: str) -> Path:
        path = self.resolve(relative_path)
        if not path.is_file():
            raise AudioNotFoundError(f"audio file not found: {relative_path}")
        return path

    def transcript_path(self, job_id: UUID) -> str:
        """Relative path of a job's transcript, as sent to the renderer."""
        return f"{self.transcripts_dir}/{job_id}.txt"

    def transcript_exists(self, job_id: UUID) -> bool:
        return self.resolve(self.transcript_path(job_id)).is_file()

    def write_transcript(self, job_id: UUID, text: str) -> str:
        """Writes the transcript atomically and returns its relative path.

        The text goes to a temporary file in the same folder, is flushed to disk,
        then renamed over the final name, so a reader never sees a partial file.
        """
        relative = self.transcript_path(job_id)
        target = self.resolve(relative)
        target.parent.mkdir(parents=True, exist_ok=True)

        fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{job_id}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp:
                tmp.write(text)
                tmp.flush()
                os.fsync(tmp.fileno())
            # mkstemp creates 0600 files; other services (renderer, gateway) must be able to read it.
            os.chmod(tmp_name, TRANSCRIPT_FILE_MODE)
            os.replace(tmp_name, target)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        return relative
