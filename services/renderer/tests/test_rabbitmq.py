from unittest.mock import AsyncMock, MagicMock

import aio_pika

from app import config
from app.rabbitmq import DLQ_ARGUMENTS, declare_topology, queue_arguments


def fake_channel():
    events, dlx = MagicMock(name="events"), MagicMock(name="dlx")
    queues = {}

    async def declare_queue(name, **kwargs):
        queues[name] = MagicMock(name=name, bind=AsyncMock(), kwargs=kwargs)
        return queues[name]

    channel = MagicMock()
    channel.set_qos = AsyncMock()
    channel.declare_exchange = AsyncMock(side_effect=[events, dlx])
    channel.declare_queue = AsyncMock(side_effect=declare_queue)
    return channel, events, dlx, queues


async def test_declares_input_and_output_queues_with_their_bindings():
    channel, events, dlx, queues = fake_channel()

    result = await declare_topology(channel)

    assert result is queues["q.render"]
    channel.set_qos.assert_awaited_once_with(prefetch_count=config.WORKER_CONCURRENCY)
    channel.declare_exchange.assert_any_await("pipeline.events", aio_pika.ExchangeType.TOPIC, durable=True)
    channel.declare_exchange.assert_any_await("pipeline.dlx", aio_pika.ExchangeType.DIRECT, durable=True)
    expected = {"q.render": "transcript.ready", "q.delivery": "document.ready", "q.status": "job.status"}
    for queue, routing_key in expected.items():
        queues[queue].bind.assert_awaited_once_with(events, routing_key=routing_key)
        queues[f"{queue}.dlq"].bind.assert_awaited_once_with(dlx, routing_key=f"{queue}.dlq")
        assert queues[queue].kwargs == {"durable": True, "arguments": queue_arguments(f"{queue}.dlq")}
        assert queues[f"{queue}.dlq"].kwargs == {"durable": True, "arguments": DLQ_ARGUMENTS}


def test_q_render_arguments_match_the_transcribers_declaration():
    # The transcriber declares q.render with exactly these arguments; any difference
    # makes RabbitMQ refuse the second declaration (PRECONDITION_FAILED).
    assert queue_arguments("q.render.dlq") == {
        "x-queue-type": "quorum",
        "x-delivery-limit": 2,
        "x-dead-letter-exchange": "pipeline.dlx",
        "x-dead-letter-routing-key": "q.render.dlq",
    }
