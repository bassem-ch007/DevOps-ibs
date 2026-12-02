import os
from unittest.mock import patch
from uuid import uuid4

import pytest

from app.storage import AudioNotFoundError, UnsafePathError, Workspace


@pytest.fixture
def workspace(tmp_path):
    return Workspace(tmp_path / "workspace")


def stage_audio(workspace, job_id, name="source.m4a"):
    audio = workspace.root / "gateway" / str(job_id) / name
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"audio")
    return audio


def test_audio_file_is_read_from_the_gateway_job_folder(workspace):
    job_id = uuid4()
    audio = stage_audio(workspace, job_id)
    assert workspace.audio_file(job_id, "source.m4a") == audio


def test_missing_audio_file_raises(workspace):
    job_id = uuid4()
    with pytest.raises(AudioNotFoundError, match=f"gateway/{job_id}/source.m4a"):
        workspace.audio_file(job_id, "source.m4a")


def test_a_folder_is_not_an_audio_file(workspace):
    job_id = uuid4()
    (workspace.root / "gateway" / str(job_id) / "source.m4a").mkdir(parents=True)
    with pytest.raises(AudioNotFoundError):
        workspace.audio_file(job_id, "source.m4a")


@pytest.mark.parametrize("path", ["../outside.mp3", "a/../../outside.mp3"])
def test_paths_escaping_the_workspace_are_refused(workspace, path):
    with pytest.raises(UnsafePathError):
        workspace.resolve(path)


def test_symlink_pointing_outside_the_workspace_is_refused(workspace, tmp_path):
    outside = tmp_path / "secret.mp3"
    outside.write_bytes(b"secret")
    job_id = uuid4()
    folder = workspace.root / "gateway" / str(job_id)
    folder.mkdir(parents=True)
    try:
        (folder / "source.m4a").symlink_to(outside)
    except OSError:
        pytest.skip("creating symlinks is not allowed on this machine")

    with pytest.raises(UnsafePathError):
        workspace.audio_file(job_id, "source.m4a")


def test_transcript_is_written_at_the_fixed_path(workspace):
    job_id = uuid4()

    relative = workspace.write_transcript(job_id, "hello everyone")

    assert relative == f"transcriber/{job_id}/transcript.txt"
    assert (workspace.root / relative).read_text(encoding="utf-8") == "hello everyone"
    assert workspace.transcript_exists(job_id)


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes only")
def test_transcript_is_readable_by_other_services(workspace):
    relative = workspace.write_transcript(uuid4(), "text")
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

    assert not workspace.transcript_exists(job_id)
    assert os.listdir(workspace.root / "transcriber" / str(job_id)) == []


def test_folders_are_configurable(tmp_path):
    workspace = Workspace(tmp_path, audio_dir="in", transcripts_dir="out")
    job_id = uuid4()
    assert workspace.write_transcript(job_id, "x") == f"out/{job_id}/transcript.txt"


@pytest.mark.parametrize("name", ["source.m4a", "source.mp3", "source.wav", "source.flac"])
def test_the_four_agreed_formats_are_accepted(workspace, name):
    job_id = uuid4()
    stage_audio(workspace, job_id, name)
    assert workspace.audio_file(job_id, name).name == name


@pytest.mark.parametrize("name", ["source.ogg", "source.webm", "source.txt"])
def test_other_formats_are_refused(workspace, name):
    from app.storage import UnsupportedAudioError

    with pytest.raises(UnsupportedAudioError):
        workspace.audio_file(uuid4(), name)


def test_only_a_complete_transcript_is_reusable(workspace):
    job_id = uuid4()
    assert not workspace.reusable_transcript(job_id)  # missing

    folder = workspace.root / "transcriber" / str(job_id)
    folder.mkdir(parents=True)
    path = folder / "transcript.txt"
    for broken in (b"", b"   \n", b"\xff\xfe\xfa"):
        path.write_bytes(broken)
        assert not workspace.reusable_transcript(job_id)

    workspace.write_transcript(job_id, "hello")
    assert workspace.reusable_transcript(job_id)
