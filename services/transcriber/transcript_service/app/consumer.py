"""Transcriber worker entry point: python -m app.consumer"""

import asyncio
import json
import logging
import signal
from datetime import UTC, datetime
from functools import partial
from typing import Protocol

import aio_pika
from aio_pika.abc import AbstractExchange, AbstractIncomingMessage, AbstractRobustConnection
from aio_pika.exceptions import AMQPConnectionError
from pydantic import BaseModel, ValidationError

from app import config
from app.rabbitmq import declare_topology
from app.schemas import AudioReadyEvent
from app.storage import Workspace
from app.transcriber import GroqTranscriber
from app.worker import PermanentJobError, TranscriptionWorker, error_code

logger = logging.getLogger("transcriber")

LOG_FIELDS = ("job_id", "attempt", "stage", "duration_s", "error_code", "delivery", "retry_in_s")


class JsonFormatter(logging.Formatter):
    """One JSON line per log record, with only the fields the PRD allows."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        entry.update({key: getattr(record, key) for key in LOG_FIELDS if hasattr(record, key)})
        return json.dumps(entry)


def setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    # Library request logs are noise next to the job logs.
    for noisy in ("httpx", "httpcore", "aio_pika"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    # aiormq logs a full traceback for every failed connection attempt; connect() logs one line instead.
    logging.getLogger("aiormq").setLevel(logging.CRITICAL)


class RabbitPublisher:
    """Publishes events as persistent JSON messages and awaits the broker's confirmation.

    mandatory=True: if no queue is bound to the routing key, RabbitMQ returns the
    message and publish() raises, so the job is retried instead of the event being
    silently dropped.
    """

    def __init__(self, exchange: AbstractExchange) -> None:
        self._exchange = exchange

    async def publish(self, routing_key: str, event: BaseModel) -> None:
        message = aio_pika.Message(
            body=event.model_dump_json().encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=str(getattr(event, "event_id", "")) or None,
            type=getattr(event, "event_type", None),
        )
        await self._exchange.publish(message, routing_key=routing_key, mandatory=True)


def delivery_number(message: AbstractIncomingMessage) -> int:
    """1 for the first delivery. Quorum queues only count crashed deliveries here
    (RabbitMQ 4 does not count nack/requeue), so this is for logs, not for retries."""
    count = (message.headers or {}).get("x-delivery-count", 0)
    try:
        return int(count) + 1
    except (TypeError, ValueError):
        return 1


class Retrier(Protocol):
    async def publish(self, routing_key: str, event: BaseModel) -> None: ...


async def process_message(
    worker: TranscriptionWorker,
    retrier: Retrier,
    message: AbstractIncomingMessage,
    retry_delay_seconds: float = config.RETRY_DELAY_SECONDS,
    max_attempts: int = config.MAX_ATTEMPTS,
    retry_queue: str = config.TRANSCRIBE_QUEUE,
) -> None:
    """Ack on success; FAILED status + dead-letter on permanent failure or when attempts run out;
    RETRY_PENDING status + a delayed copy with attempt + 1 otherwise.

    The attempt field in the message is the retry counter, because RabbitMQ 4 does not
    count nack/requeue towards the delivery limit. If a status event cannot be published,
    the message goes back to the broker so the gateway always gets the final status.
    """
    delivery = delivery_number(message)

    try:
        event = AudioReadyEvent.model_validate_json(message.body)
    except ValidationError as exc:
        logger.error("invalid audio.ready message", extra={"error_code": "INVALID_MESSAGE", "delivery": delivery})
        logger.debug("validation errors: %s", exc.errors(include_input=False))
        await message.reject(requeue=False)  # unsupported schema: dead-letter for inspection
        return

    log = {"job_id": str(event.job_id), "attempt": event.attempt, "delivery": delivery}
    try:
        await worker.handle(event)
    except Exception as exc:
        code = error_code(exc)
        final = isinstance(exc, PermanentJobError) or event.attempt >= max_attempts
        try:
            await worker.publish_status(event, "FAILED" if final else "RETRY_PENDING", code)
        except Exception:
            logger.error("status publish failed, requeueing", extra={**log, "stage": "status"})
            await message.nack(requeue=True)
            return

        if final:
            reason = "sent to dead-letter queue" if isinstance(exc, PermanentJobError) else "attempts exhausted"
            logger.warning(reason, extra={**log, "stage": "failed", "error_code": code})
            await message.reject(requeue=False)
            return

        logger.warning("temporary failure, will retry", extra={**log, "stage": "retry", "error_code": code})
        await asyncio.sleep(retry_delay_seconds * event.attempt)
        try:
            await retrier.publish(retry_queue, event.model_copy(update={"attempt": event.attempt + 1}))
        except Exception:
            # Could not schedule the retry: give the message back to the broker instead of losing it.
            logger.error("retry publish failed, requeueing", extra={**log, "stage": "retry"})
            await message.nack(requeue=True)
            return
        await message.ack()
        return

    await message.ack()


async def connect(
    stop: asyncio.Event,
    url: str = config.RABBITMQ_URL,
    first_delay: float = 1.0,
    max_delay: float = config.RABBITMQ_CONNECT_MAX_DELAY_SECONDS,
) -> AbstractRobustConnection | None:
    """Connects to RabbitMQ, retrying with a growing delay until it works or stop is set.

    Once connected, aio_pika reconnects by itself (and re-registers the consumer)
    if the connection drops; the callbacks only log it.
    """
    delay = first_delay
    while not stop.is_set():
        try:
            connection = await aio_pika.connect_robust(url)
        except (TimeoutError, AMQPConnectionError, OSError) as exc:
            logger.warning(
                "RabbitMQ not reachable, retrying",
                extra={"stage": "connecting", "error_code": type(exc).__name__, "retry_in_s": delay},
            )
            try:
                await asyncio.wait_for(stop.wait(), timeout=delay)
            except TimeoutError:
                pass
            delay = min(delay * 2, max_delay)
            continue

        connection.close_callbacks.add(_log_connection_lost)
        connection.reconnect_callbacks.add(_log_reconnected)
        logger.info("connected to RabbitMQ", extra={"stage": "connected"})
        return connection
    return None


def _log_connection_lost(_sender: object, exc: BaseException | None = None) -> None:
    # Called with exc=None when we close the connection ourselves at shutdown.
    if exc is not None:
        logger.warning(
            "RabbitMQ connection lost, reconnecting",
            extra={"stage": "connecting", "error_code": type(exc).__name__},
        )


def _log_reconnected(*_: object) -> None:
    logger.info("RabbitMQ reconnected", extra={"stage": "connected"})


async def run(stop: asyncio.Event) -> None:
    connection = await connect(stop)
    if connection is None:  # asked to stop before RabbitMQ was reachable
        return
    try:
        channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
        queue = await declare_topology(channel)
        exchange = await channel.get_exchange(config.PIPELINE_EXCHANGE)

        worker = TranscriptionWorker(
            GroqTranscriber(config.GROQ_API_KEY, config.TRANSCRIPTION_MODEL, config.MAX_FILE_BYTES),
            Workspace(config.WORKSPACE_DIR, config.AUDIO_DIR, config.TRANSCRIPTS_DIR),
            RabbitPublisher(exchange),
            language=config.TRANSCRIPTION_LANGUAGE,
            next_routing_key=config.NEXT_ROUTING_KEY,
            status_routing_key=config.STATUS_ROUTING_KEY,
        )
        # Retries go straight to q.transcribe through the default exchange, not to other subscribers.
        retrier = RabbitPublisher(channel.default_exchange)
        tag = await queue.consume(partial(process_message, worker, retrier))
        logger.info("consuming", extra={"stage": "started"})

        await stop.wait()
        await queue.cancel(tag)
        logger.info("stopped consuming", extra={"stage": "stopping"})
    finally:
        await connection.close()


def main() -> None:
    setup_logging()

    async def _main() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, stop.set)
            except NotImplementedError:  # Windows: Ctrl+C still raises KeyboardInterrupt
                pass
        await run(stop)

    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
