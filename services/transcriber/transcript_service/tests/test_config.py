import pytest

from app.config import transcripts_dir


def test_default_folder_is_transcripts():
    assert transcripts_dir("/workspace", "", "") == "transcripts"


def test_compose_work_dir_becomes_a_relative_folder():
    assert transcripts_dir("/workspace", "", "/workspace/transcriber") == "transcriber"
    assert transcripts_dir("/workspace/", "", "/workspace/transcriber/") == "transcriber"
    assert transcripts_dir("/workspace", "", "/workspace/stages/transcriber") == "stages/transcriber"


def test_explicit_transcripts_dir_wins():
    assert transcripts_dir("/workspace", "my_transcripts", "/workspace/transcriber") == "my_transcripts"


@pytest.mark.parametrize("work_dir", ["/tmp/transcriber", "/workspace", "/workspace-other/x"])
def test_work_dir_outside_the_workspace_is_refused(work_dir):
    with pytest.raises(RuntimeError, match="TRANSCRIBER_WORK_DIR"):
        transcripts_dir("/workspace", "", work_dir)
