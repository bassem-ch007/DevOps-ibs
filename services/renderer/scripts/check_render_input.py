"""Coupling check: are the messages waiting in q.render valid input for the renderer?

Reads every message in q.render, validates it with TranscriptReadyEvent, checks the
transcript file exists, then puts all messages back untouched. Nothing is consumed.

    docker compose run --rm renderer-tests python scripts/check_render_input.py
"""

import asyncio
import os
import sys
from pathlib import Path

import aio_pika
from pydantic import ValidationError

from app.schemas import TranscriptReadyEvent

QUEUE = os.getenv("RENDER_QUEUE", "q.render")
WORKSPACE = Path(os.getenv("WORKSPACE_DIR", "/workspace"))


async def main() -> int:
    connection = await aio_pika.connect_robust(os.environ["RABBITMQ_URL"])
    async with connection:
        channel = await connection.channel()
        queue = await channel.declare_queue(QUEUE, passive=True)  # passive: never creates or changes it
        held = []
        while (message := await queue.get(fail=False, no_ack=False)) is not None:
            held.append(message)  # held unacknowledged, so get() moves on to the next one

        problems = 0
        for message in held:
            try:
                event = TranscriptReadyEvent.model_validate_json(message.body)
            except ValidationError as exc:
                problems += 1
                print(f"INVALID  {message.body[:120]!r}\n         {exc.errors(include_input=False)}")
                continue
            transcript = WORKSPACE / event.transcript_path
            exists = transcript.is_file()
            problems += not exists
            print(
                f"{'OK     ' if exists else 'MISSING'}  job {event.job_id}  {event.output_type}/{event.language}"
                f"  {event.transcript_path} ({transcript.stat().st_size if exists else 0} bytes)"
            )

        for message in held:
            await message.nack(requeue=True)  # give everything back for the renderer
    print(f"\n{len(held)} message(s) in {QUEUE}, {problems} problem(s); all left in the queue.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
