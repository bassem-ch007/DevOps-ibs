"""Development helper: send one audio.ready job to the transcriber and print the transcript.

Runs inside the transcriber container (it reuses the service's settings). From the repository root:

    Get-Content transcript_service/scripts/send_test_job.py |
        docker compose exec -T transcriber python - audio_staging/test.m4a --language fr

The audio file must already be in the shared workspace (see README, "Test with your own audio file").
"""

import argparse
import asyncio
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import aio_pika

from app import config
from app.schemas import AudioReadyEvent


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file_path", help="audio path relative to the workspace, e.g. audio_staging/test.m4a")
    parser.add_argument("--language", default="en", help="ISO-639-1 code of the audio (default: en)")
    parser.add_argument("--input-type", default="meeting")
    parser.add_argument("--output-type", default="summary")
    parser.add_argument("--timeout", type=float, default=120, help="seconds to wait for the transcript")
    args = parser.parse_args()

    event = AudioReadyEvent(
        event_id=uuid.uuid4(),
        event_type="audio.ready",
        job_id=uuid.uuid4(),
        created_at=datetime.now(UTC),
        file_path=args.file_path,
        language=args.language,
        input_type=args.input_type,
        output_type=args.output_type,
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
            ),
            routing_key=config.CONSUME_ROUTING_KEY,
        )
    print(f"sent audio.ready for job {event.job_id} ({args.file_path}, language={args.language})")

    transcript = Path(config.WORKSPACE_DIR) / config.TRANSCRIPTS_DIR / f"{event.job_id}.txt"
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        if transcript.is_file():
            print(f"\n--- transcript ({transcript}) ---\n")
            print(transcript.read_text(encoding="utf-8"))
            return 0
        await asyncio.sleep(1)

    print(
        f"no transcript after {args.timeout:.0f} s. Check the worker logs "
        "(docker compose logs transcriber) and the dead-letter queue.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
