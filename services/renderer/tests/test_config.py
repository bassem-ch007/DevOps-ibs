import pytest

from app import config
from app.config import work_dir


def test_default_output_folder_is_renderer():
    assert work_dir("/workspace", "", "", "renderer") == "renderer"


def test_compose_work_dir_becomes_a_relative_folder():
    assert work_dir("/workspace", "", "/workspace/renderer", "x") == "renderer"
    assert work_dir("/workspace/", "", "/workspace/renderer/", "x") == "renderer"


def test_relative_setting_wins():
    assert work_dir("/workspace", "out", "/workspace/renderer", "x") == "out"


@pytest.mark.parametrize("absolute", ["/tmp/renderer", "/workspace", "/workspace-other/x"])
def test_work_dir_outside_the_workspace_is_refused(absolute):
    with pytest.raises(RuntimeError, match="RENDERER_WORK_DIR"):
        work_dir("/workspace", "", absolute, "x")


def test_contract_names():
    assert (config.RENDER_QUEUE, config.CONSUME_ROUTING_KEY) == ("q.render", "transcript.ready")
    assert (config.DELIVERY_QUEUE, config.NEXT_ROUTING_KEY) == ("q.delivery", "document.ready")
    assert (config.STATUS_QUEUE, config.STATUS_ROUTING_KEY) == ("q.status", "job.status")
    assert config.RENDER_MODEL == "openai/gpt-oss-120b"
