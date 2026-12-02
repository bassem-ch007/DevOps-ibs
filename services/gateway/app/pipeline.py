"""Gateway RabbitMQ supervision, outbox dispatch, SMTP delivery and post-SENT cleanup.

All work runs in the SAME Gateway process (one Uvicorn worker).
The workers never receive database credentials.
"""

import asyncio
import hashlib
import json
import logging
import shutil
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr
from functools import partial
from pathlib import Path
from uuid import UUID

import aio_pika
import aiosmtplib
from aio_pika import DeliveryMode, ExchangeType, Message
from sqlalchemy import and_, func, or_, select

from app import email_template
from app.auth.models import User
from app.jobs.models import Job
from app.jobs.service import ResultNotReadyError, consume_document, consume_status
from app.messaging.models import OutboxEvent

logger = logging.getLogger(__name__)

EXCHANGE = "pipeline.events"
DEAD_LETTER_EXCHANGE = "pipeline.dlx"
DELIVERY_LIMIT = 2  # must equal the workers' declaration (docs/EVENT_CONTRACT.md)
ROUTES = {
    "audio.ready": "q.transcribe",
    "transcript.ready": "q.render",
    "document.ready": "q.delivery",
    "job.status": "q.status",
}
# Gateway-side transport retry counter. It lives in an AMQP header, never in the v1
# payload, so the worker's `attempt` (used by the state machine) is never changed.
RETRY_HEADER = "x-gateway-retry"


def queue_arguments(queue: str) -> dict:
    return {
        "x-queue-type": "quorum",
        "x-delivery-limit": DELIVERY_LIMIT,
        "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
        "x-dead-letter-routing-key": queue + ".dlq",
    }


def job_paths(workspace: Path, job_id: UUID) -> dict[str, Path]:
    """The three per-job folders on the shared volume, from the validated job id only."""
    return {
        "gateway": workspace / "gateway" / str(job_id),
        "transcriber": workspace / "transcriber" / str(job_id),
        "renderer": workspace / "renderer" / str(job_id),
    }


def result_path(workspace: Path, job_id: UUID) -> Path:
    return job_paths(workspace, job_id)["renderer"] / "result.md"


def remove_job_files(workspace: Path, job_id: UUID) -> None:
    """Deletes the job's audio, transcript and Markdown folders. Safe to repeat."""
    root = workspace.resolve()
    for folder in job_paths(workspace, job_id).values():
        if folder.is_symlink():
            folder.unlink()
            continue
        if not folder.exists():
            continue
        if not folder.resolve().is_relative_to(root):
            raise RuntimeError("UNSAFE_CLEANUP_PATH")
        shutil.rmtree(folder)


def smtp_tls_options(security: str, port: int) -> dict[str, bool]:
    if security == "auto":
        security = "ssl" if port == 465 else "starttls"
    return {"use_tls": security == "ssl", "start_tls": security == "starttls"}


def message_id(job_id: UUID, sender: str) -> str:
    """Stable per job (helps spot a duplicate send) without revealing the job id."""
    digest = hashlib.sha256(f"document-ready:{job_id}".encode()).hexdigest()[:32]
    domain = sender.rsplit("@", 1)[-1] if "@" in sender else "localhost"
    return f"<{digest}@{domain}>"


def build_email(
    settings,
    recipient: str,
    full_name: str | None,
    job_id: UUID,
    render_type: str,
    markdown: bytes,
) -> EmailMessage:
    text, html = email_template.render(render_type, full_name, settings.app_name, settings.app_url)
    mail = EmailMessage()
    mail["To"] = recipient
    mail["From"] = formataddr((settings.smtp_from_name, settings.smtp_from_address))
    mail["Subject"] = email_template.subject(render_type)
    mail["Message-ID"] = message_id(job_id, settings.smtp_from_address)
    mail.set_content(text)
    mail.add_alternative(html, subtype="html")
    mail.add_attachment(markdown, maintype="text", subtype="markdown", filename="result.md")
    return mail


class GatewayPipeline:
    def __init__(self, app):
        self.app = app
        self.tasks = []
        self.connection = None

    @property
    def settings(self):
        return self.app.state.settings

    def start(self):
        self.tasks = [
            asyncio.create_task(self.broker_loop(), name="gateway-broker"),
            asyncio.create_task(self.email_loop(), name="gateway-email"),
        ]

    async def stop(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        if self.connection and not self.connection.is_closed:
            await self.connection.close()
        self.app.state.broker_ready = False

    # ---------------------------------------------------------------- broker

    async def broker_loop(self):
        delay = 1
        while True:
            try:
                url = self.settings.rabbitmq_url.get_secret_value()
                self.connection = await aio_pika.connect_robust(url, timeout=5)
                channel = await self.connection.channel(
                    publisher_confirms=True, on_return_raises=True
                )
                await channel.set_qos(prefetch_count=2)
                exchange = await channel.declare_exchange(
                    EXCHANGE, ExchangeType.TOPIC, durable=True
                )
                dead_exchange = await channel.declare_exchange(
                    DEAD_LETTER_EXCHANGE, ExchangeType.DIRECT, durable=True
                )
                queues = {}
                for routing, name in ROUTES.items():
                    queue = await channel.declare_queue(
                        name, durable=True, arguments=queue_arguments(name)
                    )
                    await queue.bind(exchange, routing_key=routing)
                    dlq = await channel.declare_queue(
                        name + ".dlq", durable=True, arguments={"x-queue-type": "quorum"}
                    )
                    await dlq.bind(dead_exchange, routing_key=name + ".dlq")
                    queues[routing] = queue
                retry_exchange = channel.default_exchange
                for routing in ("job.status", "document.ready"):
                    await queues[routing].consume(
                        partial(self.receive, expected=routing, retry_exchange=retry_exchange)
                    )
                self.app.state.broker_ready = True
                delay = 1
                logger.info("Gateway RabbitMQ publisher and consumers ready")
                while not self.connection.is_closed and not channel.is_closed:
                    await self.publish_pending_outbox(exchange)
                    await asyncio.sleep(2)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Gateway RabbitMQ reconnect required: %s", type(exc).__name__)
            finally:
                self.app.state.broker_ready = False
                if self.connection and not self.connection.is_closed:
                    await self.connection.close()
            await asyncio.sleep(delay)
            delay = min(30, delay * 2)

    @staticmethod
    async def publish(exchange, data, routing_key=None, headers=None):
        message = Message(
            json.dumps(data).encode("utf-8"),
            delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json",
            message_id=str(data["event_id"]),
            type=str(data["event_type"]),
            headers=headers or {},
        )
        await asyncio.wait_for(
            exchange.publish(
                message, routing_key=routing_key or str(data["event_type"]), mandatory=True
            ),
            timeout=8,
        )

    async def publish_pending_outbox(self, exchange):
        factory = self.app.state.db_session_factory
        async with factory() as db:
            async with db.begin():
                rows = (
                    (
                        await db.execute(
                            select(OutboxEvent)
                            .where(
                                OutboxEvent.published_at.is_(None),
                                OutboxEvent.next_attempt_at <= func.now(),
                            )
                            .order_by(OutboxEvent.created_at)
                            .limit(10)
                            .with_for_update(skip_locked=True)
                        )
                    )
                    .scalars()
                    .all()
                )
                for row in rows:
                    try:
                        await self.publish(exchange, row.payload)
                        row.published_at = datetime.now(UTC)
                        row.last_error = None
                    except Exception as exc:
                        row.attempt_count += 1
                        row.last_error = type(exc).__name__[:255]
                        row.next_attempt_at = datetime.now(UTC) + timedelta(
                            seconds=min(300, 2 ** min(8, row.attempt_count))
                        )
                        logger.warning(
                            "Outbox dispatch retry job=%s error=%s", row.job_id, type(exc).__name__
                        )

    async def receive(self, message, expected, retry_exchange):
        """Applies one q.status / q.delivery message; ACK only after the DB commit."""
        try:
            data = json.loads(message.body)
            if (
                not isinstance(data, dict)
                or data.get("event_type") != expected
                or data.get("schema_version") != 1
            ):
                raise ValueError("INVALID_EVENT_SCHEMA")
            UUID(str(data["event_id"]))
            job_id = UUID(str(data["job_id"]))
            attempt = data.get("attempt")
            if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 1:
                raise ValueError("INVALID_EVENT_ATTEMPT")
        except (TypeError, ValueError, KeyError):
            logger.warning("Dead-lettering malformed %s event", expected)
            await message.reject(requeue=False)
            return

        try:
            async with self.app.state.db_session_factory() as db:
                if expected == "job.status":
                    disposition = await consume_status(db, data)
                else:
                    disposition = await consume_document(
                        db, data, result_path(self.settings.workspace_dir, job_id)
                    )
            logger.info("event applied event=%s job=%s result=%s", expected, job_id, disposition)
            await message.ack()
        except ValueError as exc:
            # Identifiable but invalid (unknown job, bad stage/status): no retry can fix it.
            logger.warning(
                "Dead-lettering invalid %s event job=%s: %s", expected, job_id, str(exc)[:100]
            )
            await message.reject(requeue=False)
        except Exception as exc:
            await self.retry_or_dead_letter(message, data, expected, job_id, exc, retry_exchange)

    async def retry_or_dead_letter(self, message, data, expected, job_id, exc, retry_exchange):
        """Temporary failure (DB down, result.md not visible yet): bounded republish, then DLQ."""
        handled = int((message.headers or {}).get(RETRY_HEADER, 0) or 0) + 1
        code = str(exc) if isinstance(exc, ResultNotReadyError) else type(exc).__name__
        if handled >= self.settings.event_max_attempts:
            logger.error(
                "Event exhausted gateway retries job=%s event=%s error=%s", job_id, expected, code
            )
            await message.reject(requeue=False)
            return
        try:
            await asyncio.sleep(min(8, 2**handled))
            await self.publish(
                retry_exchange, data, routing_key=ROUTES[expected], headers={RETRY_HEADER: handled}
            )
            await message.ack()
            logger.warning("Event retry scheduled job=%s event=%s error=%s", job_id, expected, code)
        except Exception:
            logger.exception("Retry publish failed; original event remains pending")
            await message.nack(requeue=True)

    # ------------------------------------------------------- email + cleanup

    async def email_loop(self):
        while True:
            try:
                while await self.send_one_pending_email():
                    pass
                await self.cleanup_sent_jobs()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Gateway SMTP/cleanup cycle failed")
            await asyncio.sleep(5)

    async def send_one_pending_email(self) -> bool:
        """Claims one completed job and emails result.md. Returns False when nothing is due."""
        settings = self.settings
        factory = self.app.state.db_session_factory
        now = datetime.now(UTC)
        async with factory() as db:
            async with db.begin():
                candidate = (
                    await db.execute(
                        select(Job, User.email, User.full_name)
                        .join(User, Job.user_id == User.id)
                        .where(
                            Job.status == "SUCCEEDED",
                            Job.stage == "COMPLETED",
                            Job.email_attempts < settings.email_max_attempts,
                            or_(
                                and_(
                                    Job.email_status == "PENDING",
                                    or_(
                                        Job.next_email_retry_at.is_(None),
                                        Job.next_email_retry_at <= now,
                                    ),
                                ),
                                # Crash while sending: the claim expires and the job is retried.
                                and_(
                                    Job.email_status == "SENDING",
                                    Job.email_claimed_at < now - timedelta(minutes=3),
                                ),
                            ),
                        )
                        .order_by(Job.created_at)
                        .limit(1)
                        .with_for_update(of=Job, skip_locked=True)
                    )
                ).first()
                if not candidate:
                    return False
                job, recipient, full_name = candidate
                job.email_status = "SENDING"
                job.email_claimed_at = now
                job.email_attempts += 1
                job.updated_at = now
                job_id, render_type = job.id, job.render_type

        try:
            path = result_path(settings.workspace_dir, job_id)
            if path.is_symlink() or not path.is_file():
                raise FileNotFoundError("RESULT_NOT_READY")
            mail = build_email(
                settings, recipient, full_name, job_id, render_type, path.read_bytes()
            )
            await aiosmtplib.send(
                mail,
                hostname=settings.smtp_host,
                port=settings.smtp_port,
                username=settings.smtp_username or None,
                password=settings.smtp_password.get_secret_value() or None,
                timeout=settings.smtp_timeout_seconds,
                **smtp_tls_options(settings.smtp_security, settings.smtp_port),
            )
        except Exception as exc:
            logger.warning("SMTP delivery failed job=%s error=%s", job_id, type(exc).__name__)
            async with factory() as db:
                async with db.begin():
                    job = (
                        await db.execute(select(Job).where(Job.id == job_id).with_for_update())
                    ).scalar_one()
                    job.email_error_code = type(exc).__name__[:100]
                    final = job.email_attempts >= settings.email_max_attempts
                    job.email_status = "FAILED" if final else "PENDING"
                    job.next_email_retry_at = (
                        None
                        if final
                        else datetime.now(UTC)
                        + timedelta(seconds=min(300, 5 * 2**job.email_attempts))
                    )
                    job.updated_at = datetime.now(UTC)
            return True

        async with factory() as db:
            async with db.begin():
                job = (
                    await db.execute(select(Job).where(Job.id == job_id).with_for_update())
                ).scalar_one()
                job.email_status = "SENT"
                job.email_sent_at = datetime.now(UTC)
                job.email_error_code = None
                job.updated_at = datetime.now(UTC)
        logger.info("SMTP provider accepted document job=%s", job_id)
        # SENT is committed: files can go now (retried by cleanup_sent_jobs if this fails).
        await self.cleanup_job(job_id)
        return True

    async def cleanup_sent_jobs(self, limit: int = 20):
        """Retries cleanup for SENT jobs whose files are still there (crash, permission error)."""
        async with self.app.state.db_session_factory() as db:
            ids = (
                (
                    await db.execute(
                        select(Job.id)
                        .where(Job.email_status == "SENT", Job.files_cleaned_at.is_(None))
                        .order_by(Job.email_sent_at)
                        .limit(limit)
                    )
                )
                .scalars()
                .all()
            )
        for job_id in ids:
            await self.cleanup_job(job_id)

    async def cleanup_job(self, job_id: UUID) -> bool:
        try:
            await asyncio.to_thread(remove_job_files, self.settings.workspace_dir, job_id)
        except Exception as exc:
            logger.warning(
                "Cleanup failed job=%s error=%s (will retry)", job_id, type(exc).__name__
            )
            return False
        async with self.app.state.db_session_factory() as db:
            async with db.begin():
                job = (
                    await db.execute(select(Job).where(Job.id == job_id).with_for_update())
                ).scalar_one()
                if job.email_status == "SENT" and job.files_cleaned_at is None:
                    job.files_cleaned_at = datetime.now(UTC)
        logger.info("Job files removed after SENT job=%s", job_id)
        return True
