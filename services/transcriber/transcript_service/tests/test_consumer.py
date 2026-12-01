import asyncio
import json
import logging
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import aio_pika
import pytest
from aio_pika.exceptions import AMQPConnectionError

from app.consumer import (
    JsonFormatter,
    RabbitPublisher,
    _log_connection_lost,
    connect,
    delivery_number,
    process_message,
    run,
)
from app.schemas import AudioReadyEvent, TranscriptReadyEvent
from app.worker import PermanentJobError


def audio_body(**changes) -> bytes:
    data = {
        "event_id": str(uuid4()),
        "event_type": "audio.ready",
        "job_id": str(uuid4()),
        "created_at": "2026-12-01T10:00:00Z",
        "render_type": "course",
        "audio_filename": "source.m4a",
    }
    data.update(changes)
    return json.dumps(data).encode()


def fake_message(body: bytes, headers=None):
    message = MagicMock()
    message.body = body
    message.headers = headers or {}
    message.ack, message.nack, message.reject = AsyncMock(), AsyncMock(), AsyncMock()
    return message


def fake_worker(error: Exception | None = None, status_error: Exception | None = None):
    worker = MagicMock()
    worker.handle = AsyncMock(side_effect=error)
    worker.publish_status = AsyncMock(side_effect=status_error)
    return worker


def published_status(worker):
    """(status, error_code) of the single job.status the consumer published."""
    worker.publish_status.assert_awaited_once()
    _event, status, code = worker.publish_status.call_args.args
    return status, code


def fake_retrier(error: Exception | None = None):
    return MagicMock(publish=AsyncMock(side_effect=error))


async def process(worker, message, retrier=None, **kwargs):
    kwargs.setdefault("retry_delay_seconds", 0)
    kwargs.setdefault("max_attempts", 3)
    kwargs.setdefault("retry_queue", "q.transcribe")
    await process_message(worker, retrier or fake_retrier(), message, **kwargs)


async def test_success_is_acked():
    worker, message, retrier = fake_worker(), fake_message(audio_body()), fake_retrier()

    await process(worker, message, retrier)

    worker.handle.assert_awaited_once()
    assert isinstance(worker.handle.call_args.args[0], AudioReadyEvent)
    message.ack.assert_awaited_once()
    message.nack.assert_not_called()
    message.reject.assert_not_called()
    retrier.publish.assert_not_called()
    worker.publish_status.assert_not_called()  # STARTED/SUCCEEDED are the worker's job


async def test_invalid_message_is_dead_lettered_without_calling_the_worker():
    worker, message = fake_worker(), fake_message(b'{"event_type": "audio.ready"}')

    await process(worker, message)

    worker.handle.assert_not_called()
    worker.publish_status.assert_not_called()
    message.reject.assert_awaited_once_with(requeue=False)


async def test_old_message_format_is_dead_lettered():
    old = audio_body(file_path="audio_staging/job.mp3")
    data = json.loads(old)
    del data["render_type"], data["audio_filename"]
    message = fake_message(json.dumps(data).encode())

    await process(fake_worker(), message)

    message.reject.assert_awaited_once_with(requeue=False)


async def test_non_json_message_is_dead_lettered():
    message = fake_message(b"not json")
    await process(fake_worker(), message)
    message.reject.assert_awaited_once_with(requeue=False)


async def test_permanent_failure_is_dead_lettered():
    message, retrier = fake_message(audio_body()), fake_retrier()
    worker = fake_worker(PermanentJobError("FILE_TOO_LARGE", "too big"))

    await process(worker, message, retrier)

    assert published_status(worker) == ("FAILED", "FILE_TOO_LARGE")
    message.reject.assert_awaited_once_with(requeue=False)
    message.ack.assert_not_called()
    retrier.publish.assert_not_called()


async def test_temporary_failure_republishes_with_next_attempt_after_a_growing_delay():
    message, retrier = fake_message(audio_body(attempt=2)), fake_retrier()
    worker = fake_worker(TimeoutError())

    with patch("app.consumer.asyncio.sleep", new=AsyncMock()) as sleep:
        await process(worker, message, retrier, retry_delay_seconds=5)

    assert published_status(worker) == ("RETRY_PENDING", "GROQ_TIMEOUT")
    sleep.assert_awaited_once_with(10)  # 5 s x attempt 2
    routing_key, retried = retrier.publish.call_args.args
    assert routing_key == "q.transcribe"
    assert retried.attempt == 3
    assert retried.job_id == AudioReadyEvent.model_validate_json(message.body).job_id
    message.ack.assert_awaited_once()  # original removed only after the copy is confirmed
    message.nack.assert_not_called()
    message.reject.assert_not_called()


async def test_last_attempt_is_dead_lettered_instead_of_retried():
    message, retrier = fake_message(audio_body(attempt=3)), fake_retrier()

    worker = fake_worker(TimeoutError())

    await process(worker, message, retrier, max_attempts=3)

    assert published_status(worker) == ("FAILED", "GROQ_TIMEOUT")
    message.reject.assert_awaited_once_with(requeue=False)
    retrier.publish.assert_not_called()
    message.ack.assert_not_called()


async def test_status_publish_failure_gives_the_message_back_to_the_broker():
    message, retrier = fake_message(audio_body()), fake_retrier()
    worker = fake_worker(TimeoutError(), status_error=ConnectionError("broker down"))

    await process(worker, message, retrier)

    message.nack.assert_awaited_once_with(requeue=True)
    message.ack.assert_not_called()
    message.reject.assert_not_called()
    retrier.publish.assert_not_called()


async def test_retry_publish_failure_gives_the_message_back_to_the_broker():
    message = fake_message(audio_body())

    await process(fake_worker(ConnectionError("groq down")), message, fake_retrier(ConnectionError("broker down")))

    message.nack.assert_awaited_once_with(requeue=True)
    message.ack.assert_not_called()


@pytest.mark.parametrize(
    ("headers", "expected"),
    [({}, 1), ({"x-delivery-count": 0}, 1), ({"x-delivery-count": 2}, 3), ({"x-delivery-count": "bad"}, 1)],
)
def test_delivery_number(headers, expected):
    assert delivery_number(fake_message(b"", headers)) == expected


async def test_publisher_sends_persistent_json_with_ids():
    exchange = MagicMock(publish=AsyncMock())
    event = TranscriptReadyEvent.from_audio(AudioReadyEvent.model_validate_json(audio_body()))

    await RabbitPublisher(exchange).publish("transcript.ready", event)

    message = exchange.publish.call_args.args[0]
    assert exchange.publish.call_args.kwargs == {"routing_key": "transcript.ready", "mandatory": True}
    assert message.delivery_mode == aio_pika.DeliveryMode.PERSISTENT
    assert message.content_type == "application/json"
    assert message.message_id == str(event.event_id)
    assert message.type == "transcript.ready"
    assert json.loads(message.body)["render_type"] == "course"


def test_json_formatter_keeps_only_allowed_fields():
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "job transcribed", None, None)
    record.job_id, record.stage, record.secret = "j-1", "transcribed", "do-not-log"

    entry = json.loads(JsonFormatter().format(record))

    assert entry["message"] == "job transcribed"
    assert (entry["job_id"], entry["stage"]) == ("j-1", "transcribed")
    assert "secret" not in entry


async def test_connect_retries_with_a_growing_delay_until_rabbitmq_answers(caplog):
    caplog.set_level("WARNING", logger="transcriber")
    connection = MagicMock()
    attempts = [AMQPConnectionError("refused"), OSError("no route"), connection]

    with patch("app.consumer.aio_pika.connect_robust", new=AsyncMock(side_effect=attempts)) as connect_robust:
        result = await connect(asyncio.Event(), url="amqp://x", first_delay=0.01, max_delay=0.02)

    assert result is connection
    assert connect_robust.await_count == 3
    retries = [r for r in caplog.records if r.getMessage() == "RabbitMQ not reachable, retrying"]
    assert [r.retry_in_s for r in retries] == [0.01, 0.02]  # doubled, then capped
    connection.close_callbacks.add.assert_called_once()
    connection.reconnect_callbacks.add.assert_called_once()


async def test_connect_gives_up_when_asked_to_stop():
    stop = asyncio.Event()
    stop.set()
    with patch("app.consumer.aio_pika.connect_robust", new=AsyncMock()) as connect_robust:
        assert await connect(stop, url="amqp://x") is None
    connect_robust.assert_not_called()


async def test_stop_interrupts_the_wait_between_attempts():
    stop = asyncio.Event()

    async def refuse_then_stop(_url):
        stop.set()
        raise AMQPConnectionError("refused")

    with patch("app.consumer.aio_pika.connect_robust", new=AsyncMock(side_effect=refuse_then_stop)):
        result = await asyncio.wait_for(connect(stop, url="amqp://x", first_delay=60), timeout=2)
    assert result is None


def test_connection_loss_is_logged_but_a_normal_close_is_not(caplog):
    caplog.set_level("INFO", logger="transcriber")
    _log_connection_lost(None, None)
    assert caplog.records == []
    _log_connection_lost(None, ConnectionResetError("gone"))
    assert caplog.records[-1].getMessage() == "RabbitMQ connection lost, reconnecting"


async def test_run_declares_consumes_and_closes_cleanly():
    queue = MagicMock(consume=AsyncMock(return_value="tag-1"), cancel=AsyncMock())
    channel = MagicMock(get_exchange=AsyncMock(return_value=MagicMock()))
    connection = MagicMock(channel=AsyncMock(return_value=channel), close=AsyncMock())
    stop = asyncio.Event()
    stop.set()

    with (
        patch("app.consumer.connect", new=AsyncMock(return_value=connection)) as connect_mock,
        patch("app.consumer.declare_topology", new=AsyncMock(return_value=queue)) as declare,
    ):
        await run(stop)

    connect_mock.assert_awaited_once_with(stop)
    connection.channel.assert_awaited_once_with(publisher_confirms=True, on_return_raises=True)
    declare.assert_awaited_once_with(channel)
    channel.get_exchange.assert_awaited_once_with("pipeline.events")
    queue.consume.assert_awaited_once()
    queue.cancel.assert_awaited_once_with("tag-1")
    connection.close.assert_awaited_once()


async def test_run_returns_quietly_when_stopped_before_rabbitmq_is_reachable():
    with (
        patch("app.consumer.connect", new=AsyncMock(return_value=None)),
        patch("app.consumer.declare_topology", new=AsyncMock()) as declare,
    ):
        await run(asyncio.Event())
    declare.assert_not_called()
