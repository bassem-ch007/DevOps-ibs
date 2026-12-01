from app.api.routes.jobs import valid_header
from app.jobs.service import RANK

def test_audio_signature_allowlist():
    assert valid_header(".flac", b"fLaC" + bytes(16))
    assert valid_header(".wav", b"RIFF" + bytes(4) + b"WAVE")
    assert not valid_header(".mp3", b"plain text")
    assert not valid_header(".ogg", b"plain text")

def test_pipeline_stage_order():
    assert list(RANK) == ["QUEUED", "TRANSCRIBING", "RENDERING", "COMPLETED"]
