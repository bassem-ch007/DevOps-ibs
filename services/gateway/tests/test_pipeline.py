"""q.status / q.delivery handling, transport retries, SMTP options, cleanup (GW-05..GW-07)."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app import pipeline as pipeline_module
from app.jobs.service import ResultNotReadyError
from app.pipeline import (
    DELIVERY_LIMIT,
    RETRY_HEADER,
    GatewayPipeline,
    build_email,
    queue_arguments,
    remove_job_files,
    smtp_tls_options,
)


def status_body(**changes):
    data = {
        "event_id": str(uuid4()),
        "event_type": "job.status",
        "job_id": str(uuid4()),
        "schema_version": 1,
        "attempt": 1,
        "created_at": "2026-12-02T12:00:00Z",
        "stage": "TRANSCRIBING",
        "status": "STARTED",
        "error_code": None,
    }
    data.update(changes)
    return data


def message(data, headers=None):
    msg = MagicMock()
    msg.body = json.dumps(data).encode() if not isinstance(data, bytes) else data
    msg.headers = headers or {}
    msg.ack, msg.nack, msg.reject = AsyncMock(), AsyncMock(), AsyncMock()
    return msg


@pytest.fixture
def pipe(tmp_path, monkeypatch):
    session = MagicMock()
    factory = MagicMock()
    factory.return_value.__aenter__ = AsyncMock(return_value=session)
    factory.return_value.__aexit__ = AsyncMock(return_value=None)
    settings = SimpleNamespace(workspace_dir=tmp_path, event_max_attempts=3)
    app = SimpleNamespace(state=SimpleNamespace(db_session_factory=factory, settings=settings))
    monkeypatch.setattr(pipeline_module.asyncio, "sleep", AsyncMock())
    p = GatewayPipeline(app)
    p.publish = AsyncMock()
    return p


async def test_valid_status_is_applied_then_acked(pipe, monkeypatch):
    consume = AsyncMock(return_value="applied")
    monkeypatch.setattr(pipeline_module, "consume_status", consume)
    msg = message(status_body())

    await pipe.receive(msg, "job.status", MagicMock())

    consume.assert_awaited_once()
    msg.ack.assert_awaited_once()
    msg.reject.assert_not_called()


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        status_body(event_type="document.ready"),
        status_body(schema_version=2),
        status_body(job_id="nope"),
        status_body(attempt=0),
        status_body(attempt="1"),
    ],
)
async def test_malformed_messages_are_dead_lettered(pipe, monkeypatch, body):
    consume = AsyncMock()
    monkeypatch.setattr(pipeline_module, "consume_status", consume)
    msg = message(body)

    await pipe.receive(msg, "job.status", MagicMock())

    msg.reject.assert_awaited_once_with(requeue=False)
    consume.assert_not_called()


async def test_identifiable_but_invalid_status_is_dead_lettered(pipe, monkeypatch):
    monkeypatch.setattr(
        pipeline_module, "consume_status", AsyncMock(side_effect=ValueError("UNKNOWN_JOB"))
    )
    msg = message(status_body())

    await pipe.receive(msg, "job.status", MagicMock())

    msg.reject.assert_awaited_once_with(requeue=False)


async def test_temporary_failure_is_republished_with_a_header_not_a_new_attempt(pipe, monkeypatch):
    monkeypatch.setattr(
        pipeline_module, "consume_status", AsyncMock(side_effect=ConnectionError("db"))
    )
    data = status_body(attempt=2)
    msg = message(data)
    retry_exchange = MagicMock()

    await pipe.receive(msg, "job.status", retry_exchange)

    exchange, published = pipe.publish.call_args.args
    assert exchange is retry_exchange
    assert published["attempt"] == 2  # the worker's attempt is never changed (GW-06)
    assert published["event_id"] == data["event_id"]
    assert pipe.publish.call_args.kwargs == {
        "routing_key": "q.status",
        "headers": {RETRY_HEADER: 1},
    }
    msg.ack.assert_awaited_once()


async def test_gateway_retries_are_bounded_then_dead_lettered(pipe, monkeypatch):
    monkeypatch.setattr(
        pipeline_module, "consume_status", AsyncMock(side_effect=ConnectionError("db"))
    )
    msg = message(status_body(), headers={RETRY_HEADER: 2})

    await pipe.receive(msg, "job.status", MagicMock())

    pipe.publish.assert_not_called()
    msg.reject.assert_awaited_once_with(requeue=False)


async def test_failed_retry_publish_requeues_the_original(pipe, monkeypatch):
    monkeypatch.setattr(
        pipeline_module, "consume_status", AsyncMock(side_effect=ConnectionError("db"))
    )
    pipe.publish.side_effect = ConnectionError("broker")
    msg = message(status_body())

    await pipe.receive(msg, "job.status", MagicMock())

    msg.nack.assert_awaited_once_with(requeue=True)
    msg.ack.assert_not_called()


async def test_document_ready_checks_the_job_result_path(pipe, monkeypatch, tmp_path):
    consume = AsyncMock(return_value="applied")
    monkeypatch.setattr(pipeline_module, "consume_document", consume)
    job_id = uuid4()
    msg = message(status_body(event_type="document.ready", job_id=str(job_id)))

    await pipe.receive(msg, "document.ready", MagicMock())

    assert consume.call_args.args[2] == tmp_path / "renderer" / str(job_id) / "result.md"
    msg.ack.assert_awaited_once()


async def test_document_without_result_file_is_retried_on_the_delivery_queue(pipe, monkeypatch):
    monkeypatch.setattr(
        pipeline_module,
        "consume_document",
        AsyncMock(side_effect=ResultNotReadyError("RESULT_NOT_READY")),
    )
    msg = message(status_body(event_type="document.ready"))

    await pipe.receive(msg, "document.ready", MagicMock())

    assert pipe.publish.call_args.kwargs["routing_key"] == "q.delivery"
    msg.ack.assert_awaited_once()


def test_queue_arguments_match_the_workers():
    assert DELIVERY_LIMIT == 2
    assert queue_arguments("q.status") == {
        "x-queue-type": "quorum",
        "x-delivery-limit": 2,
        "x-dead-letter-exchange": "pipeline.dlx",
        "x-dead-letter-routing-key": "q.status.dlq",
    }


@pytest.mark.parametrize(
    ("security", "port", "expected"),
    [
        ("auto", 587, {"use_tls": False, "start_tls": True}),
        ("auto", 465, {"use_tls": True, "start_tls": False}),
        ("starttls", 25, {"use_tls": False, "start_tls": True}),
        ("ssl", 2465, {"use_tls": True, "start_tls": False}),
        ("none", 1025, {"use_tls": False, "start_tls": False}),
    ],
)
def test_smtp_security(security, port, expected):
    assert smtp_tls_options(security, port) == expected


NOTES = b"# Notes\n"


def email_settings():
    return SimpleNamespace(
        smtp_from_name="DevOps-ibs",
        smtp_from_address="noreply@lithoapp.online",
        app_name="DevOps-ibs",
        app_url="https://app.lithoapp.online",
    )


def test_email_has_text_html_and_the_markdown_attachment():
    job_id = uuid4()

    mail = build_email(email_settings(), "user@example.com", "Sara", job_id, "course", NOTES)

    assert mail["To"] == "user@example.com"
    assert mail["Subject"] == "Your course notes are ready"
    assert "noreply@lithoapp.online" in mail["From"]
    text = mail.get_body(("plain",)).get_content()
    html = mail.get_body(("html",)).get_content()
    for body in (text, html):
        assert "Hello Sara," in body
        assert "Thank you for using DevOps-ibs" in body
        assert "result.md" in body
        assert "You will find them attached" in body
    assert 'href="https://app.lithoapp.online"' in html
    [attachment] = list(mail.iter_attachments())
    assert attachment.get_filename() == "result.md"
    assert attachment.get_content_type() == "text/markdown"
    assert attachment.get_payload(decode=True) == NOTES


def test_email_never_reveals_the_job_id_or_technical_details():
    job_id = uuid4()

    mail = build_email(email_settings(), "user@example.com", None, job_id, "discussion", b"# x")

    raw = mail.as_string()
    assert str(job_id) not in raw
    assert str(job_id).replace("-", "") not in raw
    for word in ("job id", "Job id", "/workspace", "transcriber", "renderer", "RabbitMQ"):
        assert word not in raw
    assert mail["Subject"] == "Your discussion summary is ready"
    assert "Hello," in mail.get_body(("plain",)).get_content()


def test_message_id_is_stable_per_job():
    job_id = uuid4()
    first = build_email(email_settings(), "a@example.com", None, job_id, "course", b"# x")
    second = build_email(email_settings(), "a@example.com", None, job_id, "course", b"# x")
    other = build_email(email_settings(), "a@example.com", None, uuid4(), "course", b"# x")
    assert first["Message-ID"] == second["Message-ID"] != other["Message-ID"]
    assert first["Message-ID"].endswith("@lithoapp.online>")


def test_names_are_html_escaped():
    mail = build_email(
        email_settings(), "a@example.com", "<script>alert(1)</script>", uuid4(), "course", b"# x"
    )
    html = mail.get_body(("html",)).get_content()
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_cleanup_removes_only_this_jobs_folders_and_can_repeat(tmp_path):
    job_id, other = uuid4(), uuid4()
    for stage, name in (
        ("gateway", "source.m4a"),
        ("transcriber", "transcript.txt"),
        ("renderer", "result.md"),
    ):
        for jid in (job_id, other):
            folder = tmp_path / stage / str(jid)
            folder.mkdir(parents=True)
            (folder / name).write_text("x")

    remove_job_files(tmp_path, job_id)
    remove_job_files(tmp_path, job_id)  # idempotent

    for stage in ("gateway", "transcriber", "renderer"):
        assert not (tmp_path / stage / str(job_id)).exists()
        assert (tmp_path / stage / str(other)).exists()


def test_cleanup_does_not_follow_a_symlinked_job_folder(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep")
    workspace = tmp_path / "workspace"
    (workspace / "renderer").mkdir(parents=True)
    job_id = uuid4()
    (workspace / "renderer" / str(job_id)).symlink_to(outside, target_is_directory=True)

    remove_job_files(workspace, job_id)

    assert (outside / "keep.txt").exists()
    assert not (workspace / "renderer" / str(job_id)).exists()


async def test_cleanup_failure_does_not_mark_the_job_cleaned(pipe, monkeypatch):
    monkeypatch.setattr(
        pipeline_module, "remove_job_files", MagicMock(side_effect=PermissionError())
    )
    assert await pipe.cleanup_job(uuid4()) is False
    pipe.app.state.db_session_factory.assert_not_called()
