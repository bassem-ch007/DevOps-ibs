import pytest

from app.config import work_dir


def wd(relative="", absolute="", default="transcriber"):
    return work_dir("/workspace", relative, absolute, default, "TRANSCRIBER_WORK_DIR")


def test_default_folder_is_used_when_nothing_is_set():
    assert wd() == "transcriber"
    assert work_dir("/workspace", "", "", "gateway", "GATEWAY_WORK_DIR") == "gateway"


def test_compose_work_dir_becomes_a_relative_folder():
    assert wd(absolute="/workspace/transcriber") == "transcriber"
    assert work_dir("/workspace/", "", "/workspace/transcriber/", "x", "N") == "transcriber"
    assert wd(absolute="/workspace/stages/transcriber") == "stages/transcriber"


def test_explicit_relative_folder_wins():
    assert wd(relative="my_transcripts", absolute="/workspace/transcriber") == "my_transcripts"


@pytest.mark.parametrize("absolute", ["/tmp/transcriber", "/workspace", "/workspace-other/x"])
def test_work_dir_outside_the_workspace_is_refused(absolute):
    with pytest.raises(RuntimeError, match="TRANSCRIBER_WORK_DIR"):
        wd(absolute=absolute)
