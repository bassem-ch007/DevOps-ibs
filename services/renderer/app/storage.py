import os
import tempfile
from pathlib import Path
from uuid import UUID

DOCUMENT_FILE_MODE = 0o644  # owner read/write, everyone else read (the gateway reads it)
DOCUMENT_NAME = "result.md"


class UnsafePathError(ValueError):
    """The path points outside the shared workspace."""


class TranscriptNotFoundError(FileNotFoundError):
    """The transcript named in the message does not exist."""


class EmptyTranscriptError(ValueError):
    """The transcript has no text (for example silent audio)."""


class TranscriptTooLongError(ValueError):
    """The transcript is longer than the configured limit."""


class Workspace:
    """Files shared with the other services, all under one root directory."""

    def __init__(self, root: str | Path, output_dir: str = "renderer", max_transcript_chars: int = 100_000) -> None:
        self.root = Path(root).resolve()
        self.output_dir = output_dir
        self.max_transcript_chars = max_transcript_chars

    def resolve(self, relative_path: str) -> Path:
        """Absolute path for a message path; refuses anything outside the workspace (also via symlinks)."""
        path = (self.root / relative_path).resolve()
        if not path.is_relative_to(self.root):
            raise UnsafePathError(f"{relative_path!r} is outside the workspace")
        return path

    def read_transcript(self, relative_path: str) -> str:
        path = self.resolve(relative_path)
        if not path.is_file():
            raise TranscriptNotFoundError(f"transcript not found: {relative_path}")
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            raise EmptyTranscriptError(f"transcript is empty: {relative_path}")
        if len(text) > self.max_transcript_chars:
            raise TranscriptTooLongError(
                f"transcript has {len(text)} characters, over the {self.max_transcript_chars} limit"
            )
        return text

    def document_path(self, job_id: UUID) -> str:
        """Relative path of a job's Markdown, as sent in document.ready."""
        return f"{self.output_dir}/{job_id}/{DOCUMENT_NAME}"

    def document_exists(self, job_id: UUID) -> bool:
        return self.resolve(self.document_path(job_id)).is_file()

    def write_document(self, job_id: UUID, markdown: str) -> str:
        """Writes the Markdown atomically and returns its relative path.

        Temporary file in the same folder, flushed to disk, then renamed over the
        final name, so the gateway never reads a partial document.
        """
        relative = self.document_path(job_id)
        target = self.resolve(relative)
        target.parent.mkdir(parents=True, exist_ok=True)

        fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".result.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp:
                tmp.write(markdown)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.chmod(tmp_name, DOCUMENT_FILE_MODE)  # mkstemp creates 0600 files
            os.replace(tmp_name, target)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        return relative
