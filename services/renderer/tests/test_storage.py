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


def write_transcript(workspace, job_id, text):
    path = workspace.root / "transcriber" / str(job_id) / "transcript.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_transcript_is_read_from_the_fixed_path_and_trimmed(workspace):
    job_id = uuid4()
    write_transcript(workspace, job_id, "  hello everyone \n")
    assert workspace.transcript_path(job_id) == f"transcriber/{job_id}/transcript.txt"
    assert workspace.read_transcript(job_id) == "hello everyone"


def test_missing_transcript_raises(workspace):
    job_id = uuid4()
    with pytest.raises(TranscriptNotFoundError, match=f"transcriber/{job_id}/transcript.txt"):
        workspace.read_transcript(job_id)


@pytest.mark.parametrize("text", ["", "   \n\t "])
def test_empty_transcript_raises(workspace, text):
    job_id = uuid4()
    write_transcript(workspace, job_id, text)
    with pytest.raises(EmptyTranscriptError):
        workspace.read_transcript(job_id)


def test_too_long_transcript_raises(workspace):
    job_id = uuid4()
    write_transcript(workspace, job_id, "x" * 51)
    with pytest.raises(TranscriptTooLongError, match="51 characters"):
        workspace.read_transcript(job_id)


@pytest.mark.parametrize("path", ["../outside.txt", "a/../../outside.txt"])
def test_paths_escaping_the_workspace_are_refused(workspace, path):
    with pytest.raises(UnsafePathError):
        workspace.resolve(path)


def test_symlink_pointing_outside_the_workspace_is_refused(workspace, tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    job_id = uuid4()
    folder = workspace.root / "transcriber" / str(job_id)
    folder.mkdir(parents=True)
    try:
        (folder / "transcript.txt").symlink_to(outside)
    except OSError:
        pytest.skip("creating symlinks is not allowed on this machine")

    with pytest.raises(UnsafePathError):
        workspace.read_transcript(job_id)


def test_transcripts_folder_is_configurable(tmp_path):
    workspace = Workspace(tmp_path, transcripts_dir="in")
    job_id = uuid4()
    path = tmp_path / "in" / str(job_id) / "transcript.txt"
    path.parent.mkdir(parents=True)
    path.write_text("text", encoding="utf-8")
    assert workspace.read_transcript(job_id) == "text"


def test_document_is_written_at_the_contract_path(workspace):
    job_id = uuid4()

    relative = workspace.write_document(job_id, "# Summary\n")

    assert relative == f"renderer/{job_id}/result.md"
    assert (workspace.root / relative).read_text(encoding="utf-8") == "# Summary\n"
    assert workspace.document_exists(job_id)


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes only")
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


def test_only_a_complete_document_is_reusable(workspace):
    job_id = uuid4()
    assert not workspace.reusable_document(job_id)  # missing

    folder = workspace.root / "renderer" / str(job_id)
    folder.mkdir(parents=True)
    path = folder / "result.md"
    for broken in (b"", b"partial text without title", b"\xff\xfe\xfa"):
        path.write_bytes(broken)
        assert not workspace.reusable_document(job_id)

    workspace.write_document(job_id, "# Title\n\nBody\n")
    assert workspace.reusable_document(job_id)
