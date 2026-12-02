import aio_pika
from aio_pika.abc import AbstractChannel, AbstractExchange, AbstractQueue

from app import config

DLQ_ARGUMENTS = {"x-queue-type": "quorum"}
# Fixed by the contract (docs/EVENT_CONTRACT.md) and identical in every service.
DELIVERY_LIMIT = 2


def queue_arguments(dead_letter_queue: str) -> dict:
    """Arguments shared by every stage queue (q.transcribe, q.render, ...).

    Quorum queue with a dead-letter exchange. Normal retries are counted by the
    worker in the message's "attempt" field (see consumer.process_message), because
    RabbitMQ 4 does not count nack/requeue. x-delivery-limit is a safety net for
    deliveries lost when a worker crashes or disconnects, which RabbitMQ does count.

    Every service that declares one of these queues must use exactly these
    arguments, otherwise RabbitMQ refuses the declaration (PRECONDITION_FAILED).
    """
    return {
        "x-queue-type": "quorum",
        "x-delivery-limit": DELIVERY_LIMIT,
        "x-dead-letter-exchange": config.DEAD_LETTER_EXCHANGE,
        "x-dead-letter-routing-key": dead_letter_queue,
    }


QUEUE_ARGUMENTS = queue_arguments(config.TRANSCRIBE_DLQ)
RENDER_QUEUE_ARGUMENTS = queue_arguments(config.RENDER_DLQ)


async def _declare_stage(
    channel: AbstractChannel,
    events: AbstractExchange,
    dlx: AbstractExchange,
    queue_name: str,
    dead_letter_queue: str,
    routing_key: str,
) -> AbstractQueue:
    dlq = await channel.declare_queue(dead_letter_queue, durable=True, arguments=DLQ_ARGUMENTS)
    await dlq.bind(dlx, routing_key=dead_letter_queue)
    queue = await channel.declare_queue(queue_name, durable=True, arguments=queue_arguments(dead_letter_queue))
    await queue.bind(events, routing_key=routing_key)
    return queue


STATUS_QUEUE_ARGUMENTS = queue_arguments(config.STATUS_DLQ)


async def declare_topology(channel: AbstractChannel) -> AbstractQueue:
    """Declares the exchanges, q.transcribe (input), q.render and q.status (outputs). Safe to run again.

    The output queues are declared here too so that transcript.ready and job.status
    events are kept until their consumers run, and so that publishing them with
    mandatory=True never fails just because the other service started later.
    """
    await channel.set_qos(prefetch_count=config.WORKER_CONCURRENCY)

    events = await channel.declare_exchange(config.PIPELINE_EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True)
    dlx = await channel.declare_exchange(config.DEAD_LETTER_EXCHANGE, aio_pika.ExchangeType.DIRECT, durable=True)

    queue = await _declare_stage(
        channel, events, dlx, config.TRANSCRIBE_QUEUE, config.TRANSCRIBE_DLQ, config.CONSUME_ROUTING_KEY
    )
    await _declare_stage(channel, events, dlx, config.RENDER_QUEUE, config.RENDER_DLQ, config.NEXT_ROUTING_KEY)
    await _declare_stage(channel, events, dlx, config.STATUS_QUEUE, config.STATUS_DLQ, config.STATUS_ROUTING_KEY)
    return queue
