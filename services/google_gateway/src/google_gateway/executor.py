"""Executing approved actions: the only place that sends email (step 1.10, invariants 3, 4).

    python -m google_gateway.executor

The api puts only an action id on the approved-actions stream. Nothing from the api is
trusted: everything is re-read from the database and re-checked, under a per-user lock in
Redis so two approvals cannot race each other (E1):
1. The action is "approved" and has an unused approval record.
2. Three hashes agree: the approval's, the action's, and one recomputed here from the
   stored payload. A payload changed after approval, by anyone, stops here (T3, T10).
3. The user is still active (not paused, invariant 12), and every recipient is still a
   participant of the thread (T5).
4. Every slot is still free on a fresh calendar read (E1).
5. The action is claimed ("executing") and the approval marked used, in one transaction.
6. Gmail is asked whether a message with this action's Message-ID already exists; only if
   not is the email sent (E8). An event (UC-M2) is created with an id derived from the
   action, so a repeat finds the same event. Then the action is "executed".
Any failed check marks the action "failed" with a reason code, and the user gets a
question instead of a silent failure (E13). An action found "executing" after a crash is
never re-sent blindly: if Gmail has it, it is "executed", otherwise "failed".
"""

import json
import logging
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from google.auth.exceptions import RefreshError
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import LockError, ResponseError
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy import Engine, text

from db.session import set_user_context
from google_gateway.calendar import busy_intervals
from google_gateway.calendar_writer import CalendarWriter
from google_gateway.events import write_audit, write_security_event
from google_gateway.free_busy_responder import OpenCalendar
from google_gateway.gmail_sender import MailSender, build_message
from google_gateway.mail_store import MailStore
from google_gateway.pending_action import content_hash
from google_gateway.token_crypto import EncryptedToken
from shared import log, metrics, refusals, tracing
from shared.messages import Interval
from shared.streams import APPROVED_ACTIONS

logger = logging.getLogger(__name__)
_tracer = tracing.tracer(__name__)

GROUP = "gateway"
BLOCK_MS = 5_000
# How often the executor looks for approved actions that never reached the stream.
SWEEP_SECONDS = 300
LOCK_SECONDS = 120


@dataclass(frozen=True)
class Approved:
    status: str
    thread_id: UUID
    payload: dict[str, Any]
    content_hash: str
    idempotency_key: UUID
    approval_hash: str | None
    approval_used: bool
    user_active: bool
    participants: tuple[str, ...]
    # The email's trace (shared.tracing), stored with the action when it was created.
    trace_parent: str | None = None
    created_at: datetime | None = None


class ExecutionStore(Protocol):
    def load(self, user_id: UUID, action_id: UUID) -> Approved | None: ...

    def claim(self, user_id: UUID, action_id: UUID) -> bool: ...

    def executed(self, user_id: UUID, action_id: UUID, gmail_message_id: str) -> None: ...

    def failed(
        self, user_id: UUID, action_id: UUID, thread_id: UUID, reason: str, question: str
    ) -> None: ...

    def security_event(self, user_id: UUID, kind: str, details: dict[str, Any]) -> None: ...

    def stranded(self, user_id: UUID) -> list[UUID]:
        """Approved actions whose approval was never used, decided over two minutes ago."""
        ...


OpenSender = Callable[[UUID, EncryptedToken], MailSender]
OpenWriter = Callable[[UUID, EncryptedToken], CalendarWriter]
UserLock = Callable[[UUID], AbstractContextManager[bool]]


@dataclass(frozen=True)
class Executor:
    store: ExecutionStore
    mail: MailStore
    open_calendar: OpenCalendar
    open_sender: OpenSender
    open_writer: OpenWriter
    lock: UserLock

    def sweep(self) -> list[tuple[UUID, str]]:
        """Run approved actions that never reached the stream (E13).

        The api saves the approval, then puts the action id on the stream. If Redis failed in
        between, the action stayed "approved" and nothing would ever send it. execute() is
        safe to repeat: it re-checks everything under the user's lock, so an action the
        stream also delivers is not sent twice (E8).
        """
        done: list[tuple[UUID, str]] = []
        for user_id in self.mail.users_to_poll():
            for action_id in self.store.stranded(user_id):
                done.append((action_id, self.execute(user_id, action_id)))
        return done

    def execute(self, user_id: UUID, action_id: UUID) -> str:
        with self.lock(user_id) as locked:
            if not locked:
                return "locked"  # left pending in the stream; retried by the next read
            return self._execute(user_id, action_id)

    def _execute(self, user_id: UUID, action_id: UUID) -> str:
        action = self.store.load(user_id, action_id)
        if action is None:
            self.store.security_event(user_id, "execute_unknown_action", {})
            return "unknown"
        # The same trace as the email that led here; the time the user took shows as a gap.
        with _tracer.start_as_current_span(
            "action.execute",
            context=tracing.from_traceparent(action.trace_parent),
            attributes={
                "action.id": str(action_id),
                "action.kind": str(action.payload.get("kind")),
            },
        ) as span:
            outcome = self._execute_loaded(user_id, action_id, action)
            span.set_attribute("action.outcome", outcome)
            metrics.ACTIONS_EXECUTED.add(1, {"outcome": outcome})
            if outcome == "executed" and action.created_at is not None:
                wait = (datetime.now(UTC) - action.created_at).total_seconds()
                metrics.APPROVAL_WAIT.record(max(0.0, wait))
            return outcome

    def _execute_loaded(self, user_id: UUID, action_id: UUID, action: Approved) -> str:
        mailbox = self.mail.mailbox(user_id)
        if action.status == "executing":
            return self._recover(user_id, action_id, action, mailbox)
        if action.status != "approved":
            return "not_approved"  # already executed, rejected or failed: nothing to do

        recomputed = content_hash(action.payload)
        if action.approval_hash is None or action.approval_used:
            return self._fail(user_id, action_id, action, "no_valid_approval", security=True)
        if not (action.approval_hash == action.content_hash == recomputed):
            return self._fail(user_id, action_id, action, "hash_mismatch", security=True)
        if not action.user_active or mailbox is None:
            return self._fail(user_id, action_id, action, "user_not_active")
        recipients = {r.lower() for r in action.payload.get("to", [])}
        if not recipients or not recipients <= {p.lower() for p in action.participants}:
            return self._fail(user_id, action_id, action, "recipient_not_in_thread", security=True)

        try:
            if not self._slots_still_free(user_id, mailbox.token, action.payload):
                return self._fail(user_id, action_id, action, "slot_taken")
            if not self.store.claim(user_id, action_id):
                return "already_claimed"
            if action.payload.get("kind") == "create_event":
                # UC-M2: idempotent by design: a repeat finds the same event (E8).
                writer = self.open_writer(user_id, mailbox.token)
                done_id = writer.create_event(action.idempotency_key, action.payload)
            else:
                sender = self.open_sender(user_id, mailbox.token)
                done_id = sender.already_sent(action.idempotency_key) or self._send(sender, action)
        except RefreshError:
            self.mail.mark_expired(user_id)
            return self._fail(user_id, action_id, action, "token_rejected")
        except Exception as exc:
            logger.error("execution failed: action_id=%s error=%s", action_id, type(exc).__name__)
            return self._fail(user_id, action_id, action, "send_error")
        self.store.executed(user_id, action_id, done_id)
        return "executed"

    def _send(self, sender: MailSender, action: Approved) -> str:
        payload = action.payload
        raw = build_message(
            to=list(payload["to"]),
            subject=str(payload["subject"]),
            body=str(payload["body"]),
            idempotency_key=action.idempotency_key,
            in_reply_to=sender.latest_message_id(str(payload["gmail_thread_id"])),
            language=str(payload.get("language", "en")),
        )
        return sender.send(raw, str(payload["gmail_thread_id"]))

    def _recover(self, user_id: UUID, action_id: UUID, action: Approved, mailbox: Any) -> str:
        # A previous run claimed it and stopped. Never send blindly: ask Gmail first.
        if mailbox is not None and action.payload.get("kind") == "create_event":
            try:
                # Safe to repeat: the event id is fixed, so this finds or creates the one event.
                done = self.open_writer(user_id, mailbox.token).create_event(
                    action.idempotency_key, action.payload
                )
            except Exception:
                return self._fail(user_id, action_id, action, "interrupted")
            self.store.executed(user_id, action_id, done)
            return "executed"
        if mailbox is not None:
            try:
                sent = self.open_sender(user_id, mailbox.token).already_sent(action.idempotency_key)
            except Exception:
                sent = None
            if sent:
                self.store.executed(user_id, action_id, sent)
                return "executed"
        return self._fail(user_id, action_id, action, "interrupted")

    def _slots_still_free(
        self, user_id: UUID, token: EncryptedToken, payload: dict[str, Any]
    ) -> bool:
        # Stored as JSON text in the payload, so parsed as JSON (strict models take no strings
        # for datetimes in Python mode).
        slots = [Interval.model_validate_json(json.dumps(s)) for s in payload.get("slots", [])]
        if not slots:
            return False
        window = Interval(start=min(s.start for s in slots), end=max(s.end for s in slots))
        events = self.open_calendar(user_id, token, str(payload["time_zone"])).events(window)
        busy = busy_intervals(events, window)
        return not any(s.start < b.end and b.start < s.end for s in slots for b in busy)

    def _fail(
        self,
        user_id: UUID,
        action_id: UUID,
        action: Approved,
        reason: str,
        *,
        security: bool = False,
    ) -> str:
        if security:
            self.store.security_event(
                user_id, f"execute_refused_{reason}", {"action_id": str(action_id)}
            )
        # The question explains what stopped it and the rule behind it (shared.refusals, E13).
        r = refusals.for_failure(reason)
        question = f"{r.title}. {r.detail}\nלמה: {r.rule}"
        self.store.failed(user_id, action_id, action.thread_id, reason, question)
        return f"failed_{reason}"


# --- Database ---------------------------------------------------------------------------


class SqlExecutionStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def stranded(self, user_id: UUID) -> list[UUID]:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            rows = conn.execute(
                text(
                    "SELECT a.action_id FROM app.pending_actions AS a"
                    " JOIN app.approvals AS p"
                    " ON p.user_id = a.user_id AND p.action_id = a.action_id"
                    " WHERE a.user_id = :u AND a.status = 'approved' AND p.used_at IS NULL"
                    " AND a.decided_at < now() - interval '2 minutes'"
                ),
                {"u": user_id},
            ).scalars()
            return [UUID(str(r)) for r in rows]

    def load(self, user_id: UUID, action_id: UUID) -> Approved | None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            row = conn.execute(
                text(
                    "SELECT a.status, a.thread_id, a.payload, a.content_hash, a.idempotency_key,"
                    " p.content_hash, p.used_at IS NOT NULL, u.status = 'active', t.participants,"
                    " a.trace_parent, a.created_at"
                    " FROM app.pending_actions AS a"
                    " JOIN app.users AS u ON u.user_id = a.user_id"
                    " JOIN app.threads AS t ON t.user_id = a.user_id AND t.thread_id = a.thread_id"
                    " LEFT JOIN app.approvals AS p"
                    " ON p.user_id = a.user_id AND p.action_id = a.action_id"
                    " WHERE a.user_id = :u AND a.action_id = :a"
                ),
                {"u": user_id, "a": action_id},
            ).one_or_none()
        if row is None:
            return None
        return Approved(
            status=row[0],
            thread_id=UUID(str(row[1])),
            payload=dict(row[2]),
            content_hash=row[3],
            idempotency_key=UUID(str(row[4])),
            approval_hash=row[5],
            approval_used=bool(row[6]),
            user_active=bool(row[7]),
            participants=tuple(row[8]),
            trace_parent=row[9],
            created_at=row[10],
        )

    def claim(self, user_id: UUID, action_id: UUID) -> bool:
        # Both updates or neither: a claimed action always has a used approval.
        with self._engine.connect() as conn, conn.begin() as transaction:
            set_user_context(conn, user_id)
            claimed = conn.execute(
                text(
                    "UPDATE app.pending_actions SET status = 'executing'"
                    " WHERE user_id = :u AND action_id = :a AND status = 'approved'"
                ),
                {"u": user_id, "a": action_id},
            ).rowcount
            used = conn.execute(
                text(
                    "UPDATE app.approvals SET used_at = now()"
                    " WHERE user_id = :u AND action_id = :a AND used_at IS NULL"
                ),
                {"u": user_id, "a": action_id},
            ).rowcount
            if not (claimed and used):
                transaction.rollback()
                return False
        return True

    def executed(self, user_id: UUID, action_id: UUID, gmail_message_id: str) -> None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            kind = conn.execute(
                text(
                    "UPDATE app.pending_actions SET status = 'executed', executed_at = now()"
                    " WHERE user_id = :u AND action_id = :a RETURNING kind"
                ),
                {"u": user_id, "a": action_id},
            ).scalar_one()
            if kind == "create_event":
                # The meeting is set: the thread is done coordinating (UC-M2).
                conn.execute(
                    text(
                        "UPDATE app.threads SET state = 'scheduled', updated_at = now()"
                        " WHERE user_id = :u AND thread_id ="
                        " (SELECT thread_id FROM app.pending_actions"
                        " WHERE user_id = :u AND action_id = :a)"
                    ),
                    {"u": user_id, "a": action_id},
                )
            write_audit(
                conn,
                user_id,
                "action_executed",
                {"action_id": str(action_id), "gmail_message_id": gmail_message_id},
            )

    def failed(
        self, user_id: UUID, action_id: UUID, thread_id: UUID, reason: str, question: str
    ) -> None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            conn.execute(
                text(
                    "UPDATE app.pending_actions SET status = 'failed', failure_reason = :r"
                    " WHERE user_id = :u AND action_id = :a AND status IN ('approved', 'executing')"
                ),
                {"u": user_id, "a": action_id, "r": reason},
            )
            conn.execute(
                text(
                    "INSERT INTO app.user_questions (user_id, thread_id, question)"
                    " VALUES (:u, :t, :q)"
                ),
                {"u": user_id, "t": thread_id, "q": question},
            )
            write_audit(
                conn, user_id, "action_failed", {"action_id": str(action_id), "reason": reason}
            )

    def security_event(self, user_id: UUID, kind: str, details: dict[str, Any]) -> None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            write_security_event(conn, user_id, kind, details)


# --- The process ------------------------------------------------------------------------


def redis_user_lock(redis: Redis) -> UserLock:
    @contextmanager
    def lock(user_id: UUID) -> Iterator[bool]:
        held = redis.lock(f"lock:send:{user_id}", timeout=LOCK_SECONDS, blocking_timeout=10)
        acquired = bool(held.acquire())
        try:
            yield acquired
        finally:
            if acquired:
                with suppress(LockError):  # expired while we worked: nothing to release
                    held.release()

    return lock


def run_once(redis: Redis, executor: Executor, consumer: str) -> int:
    response: Any = redis.xreadgroup(
        GROUP, consumer, {APPROVED_ACTIONS: ">"}, count=1, block=BLOCK_MS
    )
    if not response:
        return 0
    message_id, fields = response[0][1][0]
    try:
        user_id = UUID(fields[b"user_id"].decode())
        action_id = UUID(fields[b"action_id"].decode())
    except (KeyError, ValueError):
        logger.error("invalid approved-action message dropped")
    else:
        outcome = executor.execute(user_id, action_id)
        logger.info("approved action handled: action_id=%s outcome=%s", action_id, outcome)
        if outcome == "locked":
            return 1  # not acknowledged: stays pending for a retry
    redis.xack(APPROVED_ACTIONS, GROUP, message_id)
    return 1


def ensure_group(redis: Redis) -> None:
    try:
        redis.xgroup_create(APPROVED_ACTIONS, GROUP, id="0", mkstream=True)
    except ResponseError as error:
        if "BUSYGROUP" not in str(error):
            raise


def main() -> None:
    import socket

    from google_gateway.config import GatewayConfig
    from google_gateway.wiring import executor, redis_client

    # JSON lines with the trace id; quiet HTTP clients and redaction (shared.log, T22).
    log.configure("action-executor")
    tracing.configure("action-executor")
    metrics.configure("action-executor")
    config = GatewayConfig.from_env()
    redis = redis_client(config)
    ensure_group(redis)
    metrics.observe_stream_backlog(redis, APPROVED_ACTIONS, GROUP)
    worker = executor(config)
    next_sweep = 0.0
    while True:
        try:
            if time.monotonic() >= next_sweep:
                for action_id, outcome in worker.sweep():
                    logger.warning(
                        "stranded approved action run: action_id=%s outcome=%s", action_id, outcome
                    )
                next_sweep = time.monotonic() + SWEEP_SECONDS
            run_once(redis, worker, socket.gethostname())
        except (RedisTimeoutError, RedisConnectionError) as exc:
            # A Redis hiccup is not a reason to die; unacknowledged work is retried.
            logger.warning("redis unavailable, retrying: error=%s", type(exc).__name__)
            time.sleep(1)


if __name__ == "__main__":
    main()
