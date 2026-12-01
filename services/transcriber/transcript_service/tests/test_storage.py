import os
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.storage import AudioNotFoundError, UnsafePathError, Workspace


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path / "workspace")


def test_audio_file_resolves_inside_the_workspace(workspace):
    audio = workspace.root / "audio_staging" / "job.mp3"
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"audio")

    assert workspace.audio_file("audio_staging/job.mp3") == audio


def test_missing_audio_file_raises(workspace):
    with pytest.raises(AudioNotFoundError, match="audio_staging/nope.mp3"):
        workspace.audio_file("audio_staging/nope.mp3")


def test_a_folder_is_not_an_audio_file(workspace):
    (workspace.root / "audio_staging").mkdir(parents=True)
    with pytest.raises(AudioNotFoundError):
        workspace.audio_file("audio_staging")


@pytest.mark.parametrize("path", ["../outside.mp3", "a/../../outside.mp3"])
def test_paths_escaping_the_workspace_are_refused(workspace, path):
    with pytest.raises(UnsafePathError):
        workspace.resolve(path)


def test_symlink_pointing_outside_the_workspace_is_refused(workspace, tmp_path):
    outside = tmp_path / "secret.mp3"
    outside.write_bytes(b"secret")
    workspace.root.mkdir(parents=True)
    link = workspace.root / "link.mp3"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("creating symlinks is not allowed on this machine")

    with pytest.raises(UnsafePathError):
        workspace.audio_file("link.mp3")


def test_transcript_is_written_and_its_relative_path_returned(workspace):
    job_id = uuid4()

    relative = workspace.write_transcript(job_id, "bonjour à tous")

    assert relative == f"transcripts/{job_id}.txt"
    assert (workspace.root / relative).read_text(encoding="utf-8") == "bonjour à tous"
    assert workspace.transcript_exists(job_id)


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes only")
def test_transcript_is_readable_by_other_services(workspace):
    job_id = uuid4()
    relative = workspace.write_transcript(job_id, "text")
    assert (workspace.root / relative).stat().st_mode & 0o777 == 0o644


def test_rewriting_a_transcript_replaces_it(workspace):
    job_id = uuid4()
    workspace.write_transcript(job_id, "first")
    workspace.write_transcript(job_id, "second")

    assert (workspace.root / workspace.transcript_path(job_id)).read_text(encoding="utf-8") == "second"


def test_failed_write_leaves_no_partial_or_temporary_file(workspace):
    job_id = uuid4()
    with patch("app.storage.os.replace", side_effect=OSError("disk full")):
        with pytest.raises(OSError, match="disk full"):
            workspace.write_transcript(job_id, "text")

    folder = workspace.root / "transcripts"
    assert not workspace.transcript_exists(job_id)
    assert os.listdir(folder) == []


def test_transcripts_folder_is_configurable(tmp_path):
    workspace = Workspace(tmp_path, transcripts_dir="transcripts_data")
    job_id = uuid4()
    assert workspace.write_transcript(job_id, "x") == f"transcripts_data/{job_id}.txt"
