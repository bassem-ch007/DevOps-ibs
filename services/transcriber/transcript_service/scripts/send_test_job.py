"""Development helper: play the gateway for one job and print the transcript.

Copies an audio file to /workspace/gateway/<job_id>/source.<ext> (as the gateway does),
publishes audio.ready, then waits for /workspace/transcriber/<job_id>/transcript.txt.

Runs inside the transcriber container (it reuses the service's settings). From the repository root:

    Get-Content transcript_service/scripts/send_test_job.py |
        docker compose exec -T transcriber python - /workspace/uploads/test.m4a --render-type course

The audio file must be readable inside the container (see README, "Test with your own audio file").
"""

import argparse
import asyncio
import shutil
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import aio_pika

from app import config
from app.schemas import AudioReadyEvent
from app.storage import Workspace


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("audio", type=Path, help="audio file inside the container, e.g. /workspace/uploads/test.m4a")
    parser.add_argument("--render-type", choices=["course", "discussion"], default="course")
    parser.add_argument("--timeout", type=float, default=120, help="seconds to wait for the transcript")
    args = parser.parse_args()

    if not args.audio.is_file():
        print(f"audio file not found: {args.audio}", file=sys.stderr)
        return 1

    job_id = uuid.uuid4()
    audio_filename = f"source{args.audio.suffix.lower()}"
    workspace = Workspace(config.WORKSPACE_DIR, config.AUDIO_DIR, config.TRANSCRIPTS_DIR)
    staged = workspace.resolve(f"{config.AUDIO_DIR}/{job_id}/{audio_filename}")
    staged.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.audio, staged)
    staged.chmod(0o644)

    event = AudioReadyEvent(
        event_id=uuid.uuid4(),
        event_type="audio.ready",
        job_id=job_id,
        created_at=datetime.now(UTC),
        render_type=args.render_type,
        audio_filename=audio_filename,
    )

    connection = await aio_pika.connect_robust(config.RABBITMQ_URL)
    async with connection:
        channel = await connection.channel(publisher_confirms=True)
        exchange = await channel.get_exchange(config.PIPELINE_EXCHANGE)
        await exchange.publish(
            aio_pika.Message(
                event.model_dump_json().encode(),
                content_type="application/json",
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                message_id=str(event.event_id),
                type=event.event_type,
            ),
            routing_key=config.CONSUME_ROUTING_KEY,
        )
    print(f"sent audio.ready for job {job_id} ({staged}, render_type={args.render_type})")

    transcript = workspace.resolve(workspace.transcript_path(job_id))
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        if transcript.is_file():
            print(f"\n--- transcript ({transcript}) ---\n")
            print(transcript.read_text(encoding="utf-8"))
            return 0
        await asyncio.sleep(1)

    print(
        f"no transcript after {args.timeout:.0f} s. Check the worker logs "
        "(docker compose logs transcriber), q.status and the dead-letter queue.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
