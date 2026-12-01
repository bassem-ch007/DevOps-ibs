from unittest.mock import AsyncMock, MagicMock

import aio_pika

from app import config
from app.rabbitmq import (
    DLQ_ARGUMENTS,
    QUEUE_ARGUMENTS,
    RENDER_QUEUE_ARGUMENTS,
    STATUS_QUEUE_ARGUMENTS,
    declare_topology,
)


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


async def test_declares_the_contract_topology():
    channel, events, dlx, queues = fake_channel()

    result = await declare_topology(channel)

    assert result is queues["q.transcribe"]
    channel.set_qos.assert_awaited_once_with(prefetch_count=config.WORKER_CONCURRENCY)
    channel.declare_exchange.assert_any_await("pipeline.events", aio_pika.ExchangeType.TOPIC, durable=True)
    channel.declare_exchange.assert_any_await("pipeline.dlx", aio_pika.ExchangeType.DIRECT, durable=True)
    assert set(queues) == {
        "q.transcribe",
        "q.transcribe.dlq",
        "q.render",
        "q.render.dlq",
        "q.status",
        "q.status.dlq",
    }

    queues["q.transcribe"].bind.assert_awaited_once_with(events, routing_key="audio.ready")
    queues["q.transcribe.dlq"].bind.assert_awaited_once_with(dlx, routing_key="q.transcribe.dlq")


async def test_render_queue_is_declared_so_transcript_ready_is_never_dropped():
    channel, events, dlx, queues = fake_channel()

    await declare_topology(channel)

    queues["q.render"].bind.assert_awaited_once_with(events, routing_key="transcript.ready")
    queues["q.render.dlq"].bind.assert_awaited_once_with(dlx, routing_key="q.render.dlq")
    assert queues["q.render"].kwargs == {"durable": True, "arguments": RENDER_QUEUE_ARGUMENTS}
    assert queues["q.render.dlq"].kwargs == {"durable": True, "arguments": DLQ_ARGUMENTS}


def test_stage_queues_share_the_same_arguments_except_their_dead_letter_queue():
    assert QUEUE_ARGUMENTS == {
        "x-queue-type": "quorum",
        "x-delivery-limit": config.MAX_ATTEMPTS - 1,
        "x-dead-letter-exchange": "pipeline.dlx",
        "x-dead-letter-routing-key": "q.transcribe.dlq",
    }
    assert RENDER_QUEUE_ARGUMENTS == {**QUEUE_ARGUMENTS, "x-dead-letter-routing-key": "q.render.dlq"}
    assert STATUS_QUEUE_ARGUMENTS == {**QUEUE_ARGUMENTS, "x-dead-letter-routing-key": "q.status.dlq"}


def test_routing_keys_follow_the_contract():
    assert config.CONSUME_ROUTING_KEY == "audio.ready"
    assert config.NEXT_ROUTING_KEY == "transcript.ready"
    assert config.STATUS_ROUTING_KEY == "job.status"


async def test_status_queue_is_declared_so_job_status_is_never_dropped():
    channel, events, dlx, queues = fake_channel()

    await declare_topology(channel)

    queues["q.status"].bind.assert_awaited_once_with(events, routing_key="job.status")
    queues["q.status.dlq"].bind.assert_awaited_once_with(dlx, routing_key="q.status.dlq")
    assert queues["q.status"].kwargs == {"durable": True, "arguments": STATUS_QUEUE_ARGUMENTS}
