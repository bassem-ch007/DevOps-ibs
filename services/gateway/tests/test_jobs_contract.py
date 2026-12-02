from app.jobs.audio import ALLOWED_EXTENSIONS, valid_header


def test_only_the_four_agreed_formats_are_allowed():
    assert ALLOWED_EXTENSIONS == (".mp3", ".wav", ".m4a", ".flac")


def test_audio_signature_allowlist():
    assert valid_header(".flac", b"fLaC" + bytes(16))
    assert valid_header(".wav", b"RIFF" + bytes(4) + b"WAVE")
    assert valid_header(".m4a", bytes(4) + b"ftypM4A ")
    assert valid_header(".mp3", b"ID3" + bytes(13))
    assert valid_header(".mp3", b"\xff\xfb" + bytes(14))
    assert not valid_header(".mp3", b"plain text")
    assert not valid_header(".wav", b"RIFF" + bytes(4) + b"AVI ")
    # formats dropped by GW-01
    assert not valid_header(".ogg", b"OggS" + bytes(12))
    assert not valid_header(".webm", b"\x1a\x45\xdf\xa3" + bytes(12))
