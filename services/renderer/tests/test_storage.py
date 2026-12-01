import os
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.storage import (
    EmptyTranscriptError,
    TranscriptNotFoundError,
    TranscriptTooLongError,
    UnsafePathError,
    Workspace,
)


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path / "workspace", max_transcript_chars=50)


def write(workspace, relative, text):
    path = workspace.root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_transcript_is_read_and_trimmed(workspace):
    write(workspace, "transcriber/job.txt", "  bonjour à tous \n")
    assert workspace.read_transcript("transcriber/job.txt") == "bonjour à tous"


def test_missing_transcript_raises(workspace):
    with pytest.raises(TranscriptNotFoundError, match="transcriber/nope.txt"):
        workspace.read_transcript("transcriber/nope.txt")


@pytest.mark.parametrize("text", ["", "   \n\t ", "."[:0]])
def test_empty_transcript_raises(workspace, text):
    write(workspace, "transcriber/job.txt", text)
    with pytest.raises(EmptyTranscriptError):
        workspace.read_transcript("transcriber/job.txt")


def test_too_long_transcript_raises(workspace):
    write(workspace, "transcriber/job.txt", "x" * 51)
    with pytest.raises(TranscriptTooLongError, match="51 characters"):
        workspace.read_transcript("transcriber/job.txt")


@pytest.mark.parametrize("path", ["../outside.txt", "a/../../outside.txt"])
def test_paths_escaping_the_workspace_are_refused(workspace, path):
    with pytest.raises(UnsafePathError):
        workspace.read_transcript(path)


def test_symlink_pointing_outside_the_workspace_is_refused(workspace, tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    workspace.root.mkdir(parents=True)
    (workspace.root / "link.txt").symlink_to(outside)

    with pytest.raises(UnsafePathError):
        workspace.read_transcript("link.txt")


def test_document_is_written_at_the_contract_path(workspace):
    job_id = uuid4()

    relative = workspace.write_document(job_id, "# Résumé\n")

    assert relative == f"renderer/{job_id}/result.md"
    assert (workspace.root / relative).read_text(encoding="utf-8") == "# Résumé\n"
    assert workspace.document_exists(job_id)


def test_document_is_readable_by_other_services(workspace):
    relative = workspace.write_document(uuid4(), "x")
    assert (workspace.root / relative).stat().st_mode & 0o777 == 0o644


def test_rewriting_a_document_replaces_it(workspace):
    job_id = uuid4()
    workspace.write_document(job_id, "first")
    workspace.write_document(job_id, "second")
    assert (workspace.root / workspace.document_path(job_id)).read_text(encoding="utf-8") == "second"


def test_failed_write_leaves_no_partial_or_temporary_file(workspace):
    job_id = uuid4()
    with patch("app.storage.os.replace", side_effect=OSError("disk full")):
        with pytest.raises(OSError, match="disk full"):
            workspace.write_document(job_id, "text")

    assert not workspace.document_exists(job_id)
    assert os.listdir(workspace.root / "renderer" / str(job_id)) == []


def test_output_folder_is_configurable(tmp_path):
    job_id = uuid4()
    assert Workspace(tmp_path, output_dir="out").write_document(job_id, "x") == f"out/{job_id}/result.md"
