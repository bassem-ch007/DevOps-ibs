import asyncio
import json
import logging
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import aio_pika
from aio_pika.exceptions import AMQPConnectionError

from app.consumer import JsonFormatter, RabbitPublisher, connect, process_message, run
from app.schemas import DocumentReadyEvent, TranscriptReadyEvent
from app.worker import PermanentJobError


def transcript_body(**changes) -> bytes:
    data = {
        "event_id": str(uuid4()),
        "event_type": "transcript.ready",
        "job_id": str(uuid4()),
        "created_at": "2026-12-01T10:00:00Z",
        "transcript_path": "transcriber/job.txt",
        "language": "en",
        "input_type": "lecture",
        "output_type": "revision_questions",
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


def fake_retrier(error: Exception | None = None):
    return MagicMock(publish=AsyncMock(side_effect=error))


async def process(worker, message, retrier=None, **kwargs):
    kwargs.setdefault("retry_delay_seconds", 0)
    kwargs.setdefault("max_attempts", 3)
    kwargs.setdefault("retry_queue", "q.render")
    await process_message(worker, retrier or fake_retrier(), message, **kwargs)


def statuses(worker):
    return [(c.args[1], c.args[2]) for c in worker.publish_status.await_args_list]


async def test_success_is_acked():
    worker, message, retrier = fake_worker(), fake_message(transcript_body()), fake_retrier()

    await process(worker, message, retrier)

    assert isinstance(worker.handle.call_args.args[0], TranscriptReadyEvent)
    message.ack.assert_awaited_once()
    message.reject.assert_not_called()
    retrier.publish.assert_not_called()
    assert statuses(worker) == []  # STARTED and SUCCEEDED come from the worker itself


async def test_invalid_message_is_dead_lettered_without_calling_the_worker():
    worker, message = fake_worker(), fake_message(b'{"event_type": "transcript.ready"}')

    await process(worker, message)

    worker.handle.assert_not_called()
    worker.publish_status.assert_not_called()
    message.reject.assert_awaited_once_with(requeue=False)


async def test_permanent_failure_publishes_failed_and_is_dead_lettered():
    worker = fake_worker(PermanentJobError("empty_transcript", "nothing to render"))
    message, retrier = fake_message(transcript_body()), fake_retrier()

    await process(worker, message, retrier)

    assert statuses(worker) == [("FAILED", "empty_transcript")]
    message.reject.assert_awaited_once_with(requeue=False)
    retrier.publish.assert_not_called()


async def test_temporary_failure_publishes_retry_pending_and_republishes_the_next_attempt():
    worker = fake_worker(TimeoutError("groq slow"))
    message, retrier = fake_message(transcript_body(attempt=2)), fake_retrier()

    with patch("app.consumer.asyncio.sleep", new=AsyncMock()) as sleep:
        await process(worker, message, retrier, retry_delay_seconds=5)

    assert statuses(worker) == [("RETRY_PENDING", "TimeoutError")]
    sleep.assert_awaited_once_with(10)  # 5 s x attempt 2
    routing_key, retried = retrier.publish.call_args.args
    assert (routing_key, retried.attempt) == ("q.render", 3)
    message.ack.assert_awaited_once()


async def test_last_attempt_publishes_failed_and_is_dead_lettered():
    worker = fake_worker(TimeoutError("groq slow"))
    message, retrier = fake_message(transcript_body(attempt=3)), fake_retrier()

    await process(worker, message, retrier, max_attempts=3)

    assert statuses(worker) == [("FAILED", "TimeoutError")]
    message.reject.assert_awaited_once_with(requeue=False)
    retrier.publish.assert_not_called()


async def test_status_publish_failure_gives_the_message_back_to_the_broker():
    worker = fake_worker(PermanentJobError("empty_transcript", "x"), status_error=ConnectionError("broker down"))
    message = fake_message(transcript_body())

    await process(worker, message)

    message.nack.assert_awaited_once_with(requeue=True)
    message.reject.assert_not_called()


async def test_retry_publish_failure_gives_the_message_back_to_the_broker():
    message = fake_message(transcript_body())

    await process(fake_worker(TimeoutError()), message, fake_retrier(ConnectionError("broker down")))

    message.nack.assert_awaited_once_with(requeue=True)
    message.ack.assert_not_called()


async def test_publisher_sends_persistent_json_with_ids_and_mandatory():
    exchange = MagicMock(publish=AsyncMock())
    transcript = TranscriptReadyEvent.model_validate_json(transcript_body())
    event = DocumentReadyEvent.from_transcript(transcript, "renderer/x/result.md")

    await RabbitPublisher(exchange).publish("document.ready", event)

    message = exchange.publish.call_args.args[0]
    assert exchange.publish.call_args.kwargs == {"routing_key": "document.ready", "mandatory": True}
    assert message.delivery_mode == aio_pika.DeliveryMode.PERSISTENT
    assert message.message_id == str(event.event_id)
    assert message.type == "document.ready"
    assert json.loads(message.body)["document_path"] == "renderer/x/result.md"


def test_json_formatter_keeps_only_allowed_fields():
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "job rendered", None, None)
    record.job_id, record.save_attempts, record.secret = "j-1", 2, "transcript text"

    entry = json.loads(JsonFormatter().format(record))

    assert (entry["message"], entry["job_id"], entry["save_attempts"]) == ("job rendered", "j-1", 2)
    assert "secret" not in entry


async def test_connect_retries_until_rabbitmq_answers():
    connection = MagicMock()
    attempts = [AMQPConnectionError("refused"), OSError("no route"), connection]

    with patch("app.consumer.aio_pika.connect_robust", new=AsyncMock(side_effect=attempts)) as connect_robust:
        result = await connect(asyncio.Event(), url="amqp://x", first_delay=0.01, max_delay=0.02)

    assert result is connection
    assert connect_robust.await_count == 3


async def test_connect_gives_up_when_asked_to_stop():
    stop = asyncio.Event()
    stop.set()
    with patch("app.consumer.aio_pika.connect_robust", new=AsyncMock()) as connect_robust:
        assert await connect(stop, url="amqp://x") is None
    connect_robust.assert_not_called()


async def test_run_declares_consumes_and_closes_cleanly():
    queue = MagicMock(consume=AsyncMock(return_value="tag-1"), cancel=AsyncMock())
    channel = MagicMock(get_exchange=AsyncMock(return_value=MagicMock()))
    connection = MagicMock(channel=AsyncMock(return_value=channel), close=AsyncMock())
    stop = asyncio.Event()
    stop.set()

    with (
        patch("app.consumer.connect", new=AsyncMock(return_value=connection)),
        patch("app.consumer.declare_topology", new=AsyncMock(return_value=queue)) as declare,
    ):
        await run(stop)

    connection.channel.assert_awaited_once_with(publisher_confirms=True, on_return_raises=True)
    declare.assert_awaited_once_with(channel)
    queue.consume.assert_awaited_once()
    queue.cancel.assert_awaited_once_with("tag-1")
    connection.close.assert_awaited_once()
