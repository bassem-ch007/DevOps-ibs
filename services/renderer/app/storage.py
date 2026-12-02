import os
import tempfile
from pathlib import Path
from uuid import UUID

DOCUMENT_FILE_MODE = 0o644  # owner read/write, everyone else read (the gateway reads it)
DOCUMENT_NAME = "result.md"
TRANSCRIPT_NAME = "transcript.txt"


class UnsafePathError(ValueError):
    """The path points outside the shared workspace."""


class TranscriptNotFoundError(FileNotFoundError):
    """The job's transcript does not exist."""


class EmptyTranscriptError(ValueError):
    """The transcript has no text (for example silent audio)."""


class TranscriptTooLongError(ValueError):
    """The transcript is longer than the configured limit."""


class Workspace:
    """Files shared with the other services, at the fixed per-job paths of the contract."""

    def __init__(
        self,
        root: str | Path,
        output_dir: str = "renderer",
        max_transcript_chars: int = 100_000,
        transcripts_dir: str = "transcriber",
    ) -> None:
        self.root = Path(root).resolve()
        self.output_dir = output_dir
        self.transcripts_dir = transcripts_dir
        self.max_transcript_chars = max_transcript_chars

    def resolve(self, relative_path: str) -> Path:
        """Absolute path inside the workspace; refuses anything outside it (also via symlinks)."""
        path = (self.root / relative_path).resolve()
        if not path.is_relative_to(self.root):
            raise UnsafePathError(f"{relative_path!r} is outside the workspace")
        return path

    def transcript_path(self, job_id: UUID) -> str:
        """Relative path of a job's transcript, written by the transcriber (fixed by the contract)."""
        return f"{self.transcripts_dir}/{job_id}/{TRANSCRIPT_NAME}"

    def read_transcript(self, job_id: UUID) -> str:
        relative = self.transcript_path(job_id)
        path = self.resolve(relative)
        if not path.is_file():
            raise TranscriptNotFoundError(f"transcript not found: {relative}")
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            raise EmptyTranscriptError(f"transcript is empty: {relative}")
        if len(text) > self.max_transcript_chars:
            raise TranscriptTooLongError(
                f"transcript has {len(text)} characters, over the {self.max_transcript_chars} limit"
            )
        return text

    def document_path(self, job_id: UUID) -> str:
        """Relative path of a job's Markdown (fixed by the contract; the gateway reads it)."""
        return f"{self.output_dir}/{job_id}/{DOCUMENT_NAME}"

    def document_exists(self, job_id: UUID) -> bool:
        return self.resolve(self.document_path(job_id)).is_file()

    def reusable_document(self, job_id: UUID) -> bool:
        """True only for a complete result.md from an earlier attempt: a regular file (not a
        symlink), valid UTF-8, starting with the "# " title our renderer always writes."""
        path = self.resolve(self.document_path(job_id))
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
                return False
            return path.read_text(encoding="utf-8").startswith("# ")
        except (OSError, UnicodeDecodeError):
            return False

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
