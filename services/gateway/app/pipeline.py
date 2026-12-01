"""Gateway RabbitMQ supervision, outbox dispatch and restart-safe SMTP delivery.

All work runs in the SAME Gateway process (one Uvicorn worker).
The workers never receive database credentials.
"""
import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from uuid import UUID

import aio_pika
import aiosmtplib
from aio_pika import DeliveryMode, ExchangeType, Message
from sqlalchemy import and_, func, or_, select

from app.auth.models import User
from app.jobs.models import Job
from app.jobs.service import consume_document, consume_status
from app.messaging.models import OutboxEvent

logger = logging.getLogger(__name__)
ROUTES = {
    "audio.ready": "q.transcribe",
    "transcript.ready": "q.render",
    "document.ready": "q.delivery",
    "job.status": "q.status",
}

class GatewayPipeline:
    def __init__(self, app):
        self.app = app
        self.tasks = []
        self.connection = None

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

    async def broker_loop(self):
        delay = 1
        while True:
            try:
                url = self.app.state.settings.rabbitmq_url.get_secret_value()
                self.connection = await aio_pika.connect_robust(url, timeout=5)
                channel = await self.connection.channel(publisher_confirms=True, on_return_raises=True)
                await channel.set_qos(prefetch_count=2)
                exchange = await channel.declare_exchange("pipeline.events", ExchangeType.TOPIC, durable=True)
                dead_exchange = await channel.declare_exchange("pipeline.dlx", ExchangeType.DIRECT, durable=True)
                for routing, name in ROUTES.items():
                    queue = await channel.declare_queue(
                        name, durable=True, arguments={"x-queue-type": "quorum", "x-delivery-limit": 2,
                        "x-dead-letter-exchange": "pipeline.dlx", "x-dead-letter-routing-key": name + ".dlq"}
                    )
                    await queue.bind(exchange, routing_key=routing)
                    dlq = await channel.declare_queue(name + ".dlq", durable=True, arguments={"x-queue-type": "quorum"})
                    await dlq.bind(dead_exchange, routing_key=name + ".dlq")
                    if routing == "job.status":
                        await queue.consume(lambda m, e=exchange: self.receive(m, "job.status", e))
                    if routing == "document.ready":
                        await queue.consume(lambda m, e=exchange: self.receive(m, "document.ready", e))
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
    async def publish(exchange, data):
        message = Message(
            json.dumps(data).encode("utf-8"), delivery_mode=DeliveryMode.PERSISTENT,
            content_type="application/json", message_id=str(data["event_id"]),
        )
        await asyncio.wait_for(
            exchange.publish(message, routing_key=str(data["event_type"]), mandatory=True),
            timeout=8,
        )

    async def publish_pending_outbox(self, exchange):
        factory = self.app.state.db_session_factory
        async with factory() as db:
            async with db.begin():
                rows = (await db.execute(
                    select(OutboxEvent)
                    .where(OutboxEvent.published_at.is_(None), OutboxEvent.next_attempt_at <= func.now())
                    .order_by(OutboxEvent.created_at).limit(10).with_for_update(skip_locked=True)
                )).scalars().all()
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
                        logger.warning("Outbox dispatch retry job=%s error=%s", row.job_id, type(exc).__name__)

    async def receive(self, message, expected, exchange):
        try:
            data = json.loads(message.body)
            if not isinstance(data, dict) or data.get("event_type") != expected or data.get("schema_version") != 1:
                raise ValueError("INVALID_EVENT_SCHEMA")
            UUID(str(data["event_id"]))
            job_id = UUID(str(data["job_id"]))
            if int(data["attempt"]) < 1:
                raise ValueError("INVALID_EVENT_ATTEMPT")
        except (TypeError, ValueError, KeyError):
            logger.warning("Dead-lettering malformed %s event", expected)
            await message.reject(requeue=False)
            return

        try:
            if expected == "document.ready":
                result = self.app.state.settings.workspace_dir / "renderer" / str(job_id) / "result.md"
                if not result.is_file() or result.is_symlink():
                    raise FileNotFoundError("RESULT_NOT_READY")
            async with self.app.state.db_session_factory() as db:
                if expected == "job.status":
                    disposition = await consume_status(db, data)
                else:
                    disposition = await consume_document(db, data)
            logger.info("event applied event=%s job=%s result=%s", expected, job_id, disposition)
            await message.ack()
        except ValueError as exc:
            logger.warning("Dead-lettering invalid %s event: %s", expected, str(exc)[:100])
            await message.reject(requeue=False)
        except Exception as exc:
            # Bounded transient retries: confirmed republish BEFORE acknowledgement.
            attempt = int(data["attempt"])
            if attempt >= 3:
                logger.error("Event exhausted retries job=%s event=%s error=%s", job_id, expected, type(exc).__name__)
                await message.reject(requeue=False)
                return
            try:
                await asyncio.sleep(min(8, 2 ** attempt))
                data["attempt"] = attempt + 1
                await self.publish(exchange, data)
                await message.ack()
            except Exception:
                logger.exception("Retry publish failed; original event remains pending")
                await message.nack(requeue=True)

    async def email_loop(self):
        while True:
            try:
                await self.send_one_pending_email()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Gateway SMTP recovery cycle failed")
            await asyncio.sleep(5)

    async def send_one_pending_email(self):
        factory = self.app.state.db_session_factory
        now = datetime.now(UTC)
        async with factory() as db:
            async with db.begin():
                candidate = (await db.execute(
                    select(Job, User.email).join(User, Job.user_id == User.id)
                    .where(
                        Job.status == "SUCCEEDED", Job.stage == "COMPLETED",
                        Job.email_attempts < 3,
                        or_(
                            and_(Job.email_status == "PENDING",
                                 or_(Job.next_email_retry_at.is_(None), Job.next_email_retry_at <= now)),
                            and_(Job.email_status == "SENDING",
                                 Job.email_claimed_at < now - timedelta(minutes=3)),
                        ),
                    )
                    .order_by(Job.created_at).limit(1).with_for_update(of=Job, skip_locked=True)
                )).first()
                if not candidate:
                    return
                job, recipient = candidate
                job.email_status = "SENDING"
                job.email_claimed_at = now
                job.email_attempts += 1
                job.updated_at = now
                job_id = job.id

        result = self.app.state.settings.workspace_dir / "renderer" / str(job_id) / "result.md"
        try:
            if not result.is_file() or result.is_symlink():
                raise FileNotFoundError("RESULT_NOT_READY")
            settings = self.app.state.settings
            mail = EmailMessage()
            mail["To"] = recipient
            mail["From"] = settings.smtp_from_address
            mail["Subject"] = "Your DevOps-ibs document is ready"
            mail["Message-ID"] = f"<{job_id}@lithoapp.online>"
            mail.set_content("Your generated Markdown document is attached.")
            mail.add_attachment(result.read_bytes(), maintype="text", subtype="markdown", filename="result.md")
            await aiosmtplib.send(
                mail, hostname=settings.smtp_host, port=settings.smtp_port,
                username=settings.smtp_username,
                password=settings.smtp_password.get_secret_value(),
                use_tls=settings.smtp_port == 465,
                start_tls=settings.smtp_port != 465, timeout=20,
            )
        except Exception as exc:
            logger.warning("SMTP delivery failed job=%s error=%s", job_id, type(exc).__name__)
            async with factory() as db:
                async with db.begin():
                    job = (await db.execute(select(Job).where(Job.id == job_id).with_for_update())).scalar_one()
                    job.email_error_code = type(exc).__name__[:100]
                    job.email_status = "FAILED" if job.email_attempts >= 3 else "PENDING"
                    job.next_email_retry_at = (
                        datetime.now(UTC) + timedelta(seconds=min(300, 5 * 2 ** job.email_attempts))
                        if job.email_attempts < 3 else None
                    )
                    job.updated_at = datetime.now(UTC)
        else:
            async with factory() as db:
                async with db.begin():
                    job = (await db.execute(select(Job).where(Job.id == job_id).with_for_update())).scalar_one()
                    job.email_status = "SENT"
                    job.email_sent_at = datetime.now(UTC)
                    job.email_error_code = None
                    job.updated_at = datetime.now(UTC)
            logger.info("SMTP provider accepted document job=%s", job_id)
