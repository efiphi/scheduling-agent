"""The api's database access, as api_service, one user per transaction (RLS, T13).

The role reads users, settings, threads, pending actions and questions; it may only change
an action's status and decision time (never its payload or hash, T3), insert approvals,
and mark questions answered (migrations 0001, 0004).

Approving is one transaction:
1. Lock the action row (FOR UPDATE), so two approval requests cannot both pass the checks.
2. It must be pending, not expired, and its content hash must equal the hash the user saw.
3. Insert the approval record: single use, bound to the action and the hash. The
   database's one-approval-per-action constraint rejects a second approval (T10).
4. Mark the action approved, and write the audit row.
"""

import json
from dataclasses import dataclass
from datetime import datetime, time
from enum import StrEnum
from typing import Any, Literal, Protocol, cast
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from db.session import set_user_context
from shared import metrics, security


class ApproveResult(StrEnum):
    """The outcome of an approval. Every refusal is a code in shared.refusals (E13)."""

    APPROVED = "approved"
    NOT_FOUND = "not_found"
    EXPIRED = "expired"
    HASH_MISMATCH = "hash_mismatch"
    ALREADY_APPROVED = "already_approved"
    ALREADY_REJECTED = "already_rejected"
    ALREADY_FAILED = "already_failed"


# A decided action says exactly how it was decided, so "already handled" is never vague.
DECIDED_RESULT = {
    "approved": ApproveResult.ALREADY_APPROVED,
    "executing": ApproveResult.ALREADY_APPROVED,
    "executed": ApproveResult.ALREADY_APPROVED,
    "rejected": ApproveResult.ALREADY_REJECTED,
    "failed": ApproveResult.ALREADY_FAILED,
    "expired": ApproveResult.EXPIRED,
}


@dataclass(frozen=True)
class User:
    user_id: UUID
    email: str
    status: str
    is_admin: bool


@dataclass(frozen=True)
class Action:
    action_id: UUID
    kind: str
    status: str
    payload: dict[str, Any]
    content_hash: str
    expires_at: datetime
    created_at: datetime


GoogleStatus = Literal["connected", "expired", "revoked", "not_connected"]


@dataclass(frozen=True)
class Invite:
    invite_id: UUID
    email: str
    status: str  # pending | used | expired | revoked
    expires_at: datetime
    created_at: datetime


@dataclass(frozen=True)
class AdminUser:
    """What the admin screen shows about a user: setup state, never their data."""

    email: str
    status: str
    is_admin: bool
    whatsapp_verified: bool
    google_status: str
    created_at: datetime


@dataclass(frozen=True)
class HistoryItem:
    """A decided action: what it was, how it ended, when, and the approval's channel."""

    action_id: UUID
    kind: str
    status: str
    at: datetime
    payload: dict[str, Any]
    channel: str | None
    # Why google-gateway stopped it, for a failed action (shared.refusals codes).
    failure_reason: str | None = None


@dataclass(frozen=True)
class SchedulingSettings:
    """The settings google-gateway actually reads when it proposes slots and sets expiry."""

    time_zone: str
    work_days: tuple[int, ...]  # 0 = Sunday ... 6 = Saturday
    work_start: time
    work_end: time
    end_of_workday: time  # pending actions expire at this time (E7)
    buffer_minutes: int
    default_duration_minutes: int
    updated_at: datetime | None = None
    updated_via: str | None = None


SETTINGS_FIELDS = (
    "time_zone",
    "work_days",
    "work_start",
    "work_end",
    "end_of_workday",
    "buffer_minutes",
    "default_duration_minutes",
)


@dataclass(frozen=True)
class Dashboard:
    """One user's activity since a moment, for the home screen. Counts only, no content."""

    waiting: int  # pending and not expired
    conversations: int  # threads the agent took up
    proposals: int  # replies with slots it drafted
    approved: int
    booked: int  # meetings created on the calendar
    approvals_by_channel: dict[str, int]
    median_minutes_to_approve: float | None
    security_events: dict[str, int]  # by kind
    filtered_emails_week: int  # skipped as not a meeting request; kept 7 days only


@dataclass(frozen=True)
class Question:
    question_id: UUID
    question: str
    created_at: datetime


class ApiStore(Protocol):
    def find_user(self, email: str) -> UUID | None: ...

    def user(self, user_id: UUID) -> User | None: ...

    def actions(self, user_id: UUID, status: str) -> list[Action]: ...

    def action(self, user_id: UUID, action_id: UUID) -> Action | None: ...

    def approve(
        self, user_id: UUID, action_id: UUID, content_hash: str, channel: str = "web"
    ) -> ApproveResult: ...

    def whatsapp_number(self, user_id: UUID) -> str | None: ...

    def reject(self, user_id: UUID, action_id: UUID) -> bool: ...

    def questions(self, user_id: UUID) -> list[Question]: ...

    def history(self, user_id: UUID, limit: int) -> list[HistoryItem]:
        """Actions that are no longer pending, newest first (UC-A3)."""
        ...

    def dismiss_question(self, user_id: UUID, question_id: UUID) -> bool: ...

    def audit(self, user_id: UUID, action: str, details: dict[str, Any]) -> None: ...

    # --- WhatsApp (step 1b) ----------------------------------------------------------

    def whatsapp_senders(self, number: str) -> list[tuple[UUID, str]]:
        """(user_id, "owner" | "backup") for every user this number belongs to."""
        ...

    def stop_code_hash(self, user_id: UUID) -> str | None: ...

    def whatsapp_verified(self, user_id: UUID) -> bool: ...

    def set_stop_code_hash(self, user_id: UUID, code_hash: str) -> None: ...

    def bind_whatsapp_number(self, user_id: UUID, number: str) -> bool:
        """False if the number already belongs to another user."""
        ...

    def backup_numbers(self, user_id: UUID) -> list[str]: ...

    def dashboard(self, user_id: UUID, since: datetime) -> Dashboard: ...

    def settings(self, user_id: UUID) -> SchedulingSettings: ...

    def update_settings(
        self, user_id: UUID, new: SchedulingSettings, via: str
    ) -> SchedulingSettings:
        """Save, audit which fields changed (names and values, no secrets), return the result."""
        ...

    def set_backup_numbers(self, user_id: UUID, numbers: list[str]) -> None: ...

    def pause(self, user_id: UUID, channel: str) -> int:
        """Pause the agent and cancel every pending action; returns how many (ADR-014)."""
        ...

    def resume(self, user_id: UUID) -> None: ...

    def security_event(self, user_id: UUID | None, kind: str, details: dict[str, Any]) -> None: ...

    # --- Invites (UC-A1, UC-A6, T14) ---------------------------------------------------

    def create_invite(
        self, admin_id: UUID, email: str, token_hash: str, expires_at: datetime
    ) -> Invite | None:
        """None if Postgres refuses: the caller is not an admin."""
        ...

    def invites(self, admin_id: UUID) -> list[Invite]: ...

    def revoke_invite(self, admin_id: UUID, invite_id: UUID) -> bool: ...

    def invite_email(self, token_hash: str) -> str | None:
        """The address a live invite is for; None if unknown, used, revoked or expired."""
        ...

    def accept_invite(self, token_hash: str, email: str) -> UUID | None:
        """Create the user from a live invite bound to this email; None for any refusal."""
        ...

    def admin_users(self, admin_id: UUID) -> list[AdminUser]: ...

    def google_status(self, user_id: UUID) -> GoogleStatus:
        """connected | expired | revoked | not_connected; never the token (migration 0008)."""
        ...


_INVITE_COLUMNS = (
    "invite_id, email,"
    " CASE WHEN used_at IS NOT NULL THEN 'used' WHEN revoked_at IS NOT NULL THEN 'revoked'"
    " WHEN expires_at <= now() THEN 'expired' ELSE 'pending' END,"
    " expires_at, created_at"
)


def _invite(row: Any) -> Invite:
    return Invite(UUID(str(row[0])), row[1], row[2], row[3], row[4])


_ACTION_COLUMNS = "action_id, kind, status, payload, content_hash, expires_at, created_at"

# Nothing writes 'expired': a pending action whose time passed simply reads as expired (E7).
# Every query that shows an action's status goes through this one view of the table, so the
# queue, WhatsApp, history and the dashboard agree on what is still waiting.
_ACTIONS = (
    "(SELECT user_id, action_id, kind,"
    " CASE WHEN status = 'pending' AND expires_at <= now() THEN 'expired' ELSE status END"
    " AS status, payload, content_hash, expires_at, created_at FROM app.pending_actions) AS a"
)


def _action(row: Any) -> Action:
    return Action(UUID(str(row[0])), row[1], row[2], dict(row[3]), row[4], row[5], row[6])


def _audit(conn: Any, user_id: UUID, action: str, details: dict[str, Any]) -> None:
    conn.execute(
        text(
            "INSERT INTO app.audit_log (user_id, actor, action, details)"
            " VALUES (:u, 'api', :a, CAST(:d AS jsonb))"
        ),
        {"u": user_id, "a": action, "d": json.dumps(details)},
    )


def _read_settings(conn: Any, user_id: UUID) -> SchedulingSettings:
    row = conn.execute(
        text(
            "SELECT time_zone, work_days, work_start, work_end, end_of_workday, buffer_minutes,"
            " default_duration_minutes, updated_at, updated_via"
            " FROM app.settings WHERE user_id = :u"
        ),
        {"u": user_id},
    ).one()  # every user gets a settings row when created (accept_invite, db.dev)
    return SchedulingSettings(row[0], tuple(row[1]), *row[2:])


def _plain(value: Any) -> Any:
    """A JSON-friendly form for the audit log."""
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, tuple):
        return list(value)
    return value


class SqlApiStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def find_user(self, email: str) -> UUID | None:
        # SECURITY DEFINER function (migration 0002): returns an id or nothing, before login.
        with self._engine.begin() as conn:
            found = conn.execute(
                text("SELECT app.find_user_by_email(:e)"), {"e": email}
            ).scalar_one_or_none()
        return None if found is None else UUID(str(found))

    def user(self, user_id: UUID) -> User | None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            row = conn.execute(
                text("SELECT user_id, email, status, is_admin FROM app.users WHERE user_id = :u"),
                {"u": user_id},
            ).one_or_none()
        return None if row is None else User(UUID(str(row[0])), row[1], row[2], row[3])

    def actions(self, user_id: UUID, status: str) -> list[Action]:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            rows = conn.execute(
                text(
                    f"SELECT {_ACTION_COLUMNS} FROM {_ACTIONS}"  # noqa: S608 - fixed SQL
                    " WHERE user_id = :u AND status = :s ORDER BY expires_at, created_at"
                ),
                {"u": user_id, "s": status},
            ).all()
        return [_action(r) for r in rows]

    def action(self, user_id: UUID, action_id: UUID) -> Action | None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            row = conn.execute(
                text(
                    f"SELECT {_ACTION_COLUMNS} FROM {_ACTIONS}"  # noqa: S608 - fixed SQL
                    " WHERE user_id = :u AND action_id = :a"
                ),
                {"u": user_id, "a": action_id},
            ).one_or_none()
        return None if row is None else _action(row)

    def approve(
        self, user_id: UUID, action_id: UUID, content_hash: str, channel: str = "web"
    ) -> ApproveResult:
        result = self._approve(user_id, action_id, content_hash, channel)
        metrics.ACTIONS_DECIDED.add(1, {"result": result.value, "channel": channel})
        return result

    def _approve(
        self, user_id: UUID, action_id: UUID, content_hash: str, channel: str
    ) -> ApproveResult:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            row = conn.execute(
                text(
                    "SELECT status, content_hash, expires_at <= now() FROM app.pending_actions"
                    " WHERE user_id = :u AND action_id = :a FOR UPDATE"
                ),
                {"u": user_id, "a": action_id},
            ).one_or_none()
            if row is None:
                return ApproveResult.NOT_FOUND
            status, stored_hash, expired = row
            if status != "pending":
                return DECIDED_RESULT.get(status, ApproveResult.ALREADY_APPROVED)
            if expired:
                return ApproveResult.EXPIRED
            if stored_hash != content_hash:
                return ApproveResult.HASH_MISMATCH
            conn.execute(
                text(
                    "INSERT INTO app.approvals (user_id, action_id, content_hash, channel)"
                    " VALUES (:u, :a, :h, :c)"
                ),
                {"u": user_id, "a": action_id, "h": content_hash, "c": channel},
            )
            conn.execute(
                text(
                    "UPDATE app.pending_actions SET status = 'approved', decided_at = now()"
                    " WHERE user_id = :u AND action_id = :a"
                ),
                {"u": user_id, "a": action_id},
            )
            _audit(
                conn, user_id, "action_approved", {"action_id": str(action_id), "channel": channel}
            )
        return ApproveResult.APPROVED

    def reject(self, user_id: UUID, action_id: UUID) -> bool:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            changed = conn.execute(
                text(
                    "UPDATE app.pending_actions SET status = 'rejected', decided_at = now()"
                    " WHERE user_id = :u AND action_id = :a AND status = 'pending'"
                    " AND expires_at > now()"
                ),
                {"u": user_id, "a": action_id},
            ).rowcount
            if changed:
                _audit(conn, user_id, "action_rejected", {"action_id": str(action_id)})
        return bool(changed)

    def questions(self, user_id: UUID) -> list[Question]:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            rows = conn.execute(
                text(
                    "SELECT question_id, question, created_at FROM app.user_questions"
                    " WHERE user_id = :u AND status = 'open' ORDER BY created_at DESC"
                ),
                {"u": user_id},
            ).all()
        return [Question(UUID(str(r[0])), r[1], r[2]) for r in rows]

    def dismiss_question(self, user_id: UUID, question_id: UUID) -> bool:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            changed = conn.execute(
                text(
                    "UPDATE app.user_questions SET status = 'dismissed', answered_at = now()"
                    " WHERE user_id = :u AND question_id = :q AND status = 'open'"
                ),
                {"u": user_id, "q": question_id},
            ).rowcount
        return bool(changed)

    def audit(self, user_id: UUID, action: str, details: dict[str, Any]) -> None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            _audit(conn, user_id, action, details)

    # --- WhatsApp ----------------------------------------------------------------------

    def whatsapp_senders(self, number: str) -> list[tuple[UUID, str]]:
        # SECURITY DEFINER (migration 0005): a webhook has a number, not yet a user.
        with self._engine.begin() as conn:
            rows = conn.execute(
                text("SELECT user_id, role FROM app.whatsapp_senders(:n)"), {"n": number}
            ).all()
        return [(UUID(str(r[0])), str(r[1])) for r in rows]

    def stop_code_hash(self, user_id: UUID) -> str | None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            value = conn.execute(
                text("SELECT stop_code_hash FROM app.users WHERE user_id = :u"), {"u": user_id}
            ).scalar_one_or_none()
        return None if value is None else str(value)

    def whatsapp_number(self, user_id: UUID) -> str | None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            number = conn.execute(
                text("SELECT whatsapp_number FROM app.users WHERE user_id = :u"), {"u": user_id}
            ).scalar_one_or_none()
        return None if number is None else str(number)

    def whatsapp_verified(self, user_id: UUID) -> bool:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            number = conn.execute(
                text("SELECT whatsapp_number FROM app.users WHERE user_id = :u"), {"u": user_id}
            ).scalar_one_or_none()
        return number is not None

    def set_stop_code_hash(self, user_id: UUID, code_hash: str) -> None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            conn.execute(
                text("UPDATE app.users SET stop_code_hash = :h WHERE user_id = :u"),
                {"h": code_hash, "u": user_id},
            )
            _audit(conn, user_id, "stop_code_changed", {})

    def bind_whatsapp_number(self, user_id: UUID, number: str) -> bool:
        try:
            with self._engine.begin() as conn:
                set_user_context(conn, user_id)
                conn.execute(
                    text("UPDATE app.users SET whatsapp_number = :n WHERE user_id = :u"),
                    {"n": number, "u": user_id},
                )
                _audit(conn, user_id, "whatsapp_number_verified", {})
        except IntegrityError:
            return False  # unique: the number is already another user's
        return True

    def backup_numbers(self, user_id: UUID) -> list[str]:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            rows = conn.execute(
                text("SELECT number FROM app.backup_numbers WHERE user_id = :u ORDER BY number"),
                {"u": user_id},
            ).scalars()
            return [str(r) for r in rows]

    def dashboard(self, user_id: UUID, since: datetime) -> Dashboard:
        p = {"u": user_id, "s": since}
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)

            def one(sql: str) -> Any:
                return conn.execute(text(sql), p).scalar_one()

            counts = conn.execute(
                text(
                    "SELECT"
                    " count(*) FILTER (WHERE status = 'pending' AND expires_at > now()),"
                    " count(*) FILTER (WHERE kind = 'reply_with_slots' AND created_at >= :s),"
                    " count(*) FILTER (WHERE kind = 'create_event' AND status = 'executed'"
                    "   AND executed_at >= :s)"
                    " FROM app.pending_actions WHERE user_id = :u"
                ),
                p,
            ).one()
            channels = conn.execute(
                text(
                    "SELECT channel, count(*) FROM app.approvals"
                    " WHERE user_id = :u AND approved_at >= :s GROUP BY channel"
                ),
                p,
            ).all()
            median = one(
                "SELECT percentile_cont(0.5) WITHIN GROUP"
                " (ORDER BY extract(epoch FROM p.approved_at - a.created_at) / 60)"
                " FROM app.approvals AS p JOIN app.pending_actions AS a"
                " ON a.user_id = p.user_id AND a.action_id = p.action_id"
                " WHERE p.user_id = :u AND p.approved_at >= :s"
            )
            events = conn.execute(
                text(
                    "SELECT kind, count(*) FROM app.security_events"
                    " WHERE user_id = :u AND at >= :s GROUP BY kind"
                ),
                p,
            ).all()
            return Dashboard(
                waiting=counts[0],
                conversations=one(
                    "SELECT count(*) FROM app.threads WHERE user_id = :u AND created_at >= :s"
                ),
                proposals=counts[1],
                approved=sum(n for _, n in channels),
                booked=counts[2],
                approvals_by_channel={c: n for c, n in channels},
                median_minutes_to_approve=None if median is None else float(median),
                security_events={k: n for k, n in events},
                filtered_emails_week=one(
                    "SELECT count(*) FROM app.skipped_emails"
                    " WHERE user_id = :u AND received_at >= now() - interval '7 days'"
                ),
            )

    def settings(self, user_id: UUID) -> SchedulingSettings:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            return _read_settings(conn, user_id)

    def update_settings(
        self, user_id: UUID, new: SchedulingSettings, via: str
    ) -> SchedulingSettings:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            old = _read_settings(conn, user_id)
            changed = {
                f: _plain(getattr(new, f))
                for f in SETTINGS_FIELDS
                if getattr(new, f) != getattr(old, f)
            }
            if not changed:
                return old
            conn.execute(
                text(
                    "UPDATE app.settings SET time_zone = :tz, work_days = :days,"
                    " work_start = :ws, work_end = :we, end_of_workday = :eod,"
                    " buffer_minutes = :buf, default_duration_minutes = :dur,"
                    " updated_at = now(), updated_via = :via WHERE user_id = :u"
                ),
                {
                    "u": user_id,
                    "tz": new.time_zone,
                    "days": list(new.work_days),
                    "ws": new.work_start,
                    "we": new.work_end,
                    "eod": new.end_of_workday,
                    "buf": new.buffer_minutes,
                    "dur": new.default_duration_minutes,
                    "via": via,
                },
            )
            _audit(conn, user_id, "settings_changed", {"via": via, "changed": changed})
            return _read_settings(conn, user_id)

    def set_backup_numbers(self, user_id: UUID, numbers: list[str]) -> None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            conn.execute(text("DELETE FROM app.backup_numbers WHERE user_id = :u"), {"u": user_id})
            for number in numbers:
                conn.execute(
                    text("INSERT INTO app.backup_numbers (user_id, number) VALUES (:u, :n)"),
                    {"u": user_id, "n": number},
                )
            _audit(conn, user_id, "backup_numbers_changed", {"count": len(numbers)})

    def pause(self, user_id: UUID, channel: str) -> int:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            conn.execute(
                text("UPDATE app.users SET status = 'paused' WHERE user_id = :u"), {"u": user_id}
            )
            cancelled = conn.execute(
                text(
                    "UPDATE app.pending_actions SET status = 'rejected', decided_at = now()"
                    " WHERE user_id = :u AND status IN ('pending', 'approved')"
                ),
                {"u": user_id},
            ).rowcount
            _audit(conn, user_id, "agent_paused", {"channel": channel, "cancelled": cancelled})
        return int(cancelled)

    def resume(self, user_id: UUID) -> None:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            conn.execute(
                text("UPDATE app.users SET status = 'active' WHERE user_id = :u"), {"u": user_id}
            )
            _audit(conn, user_id, "agent_resumed", {"channel": "web"})

    def security_event(self, user_id: UUID | None, kind: str, details: dict[str, Any]) -> None:
        with self._engine.begin() as conn:
            if user_id is not None:
                set_user_context(conn, user_id)
            conn.execute(
                text(
                    "INSERT INTO app.security_events (user_id, kind, details)"
                    " VALUES (:u, :k, CAST(:d AS jsonb))"
                ),
                {"u": user_id, "k": kind, "d": json.dumps(details)},
            )
        security.record(kind, user_id)  # a signal for detection rules (ADR-022)

    # --- Invites ------------------------------------------------------------------------

    def create_invite(
        self, admin_id: UUID, email: str, token_hash: str, expires_at: datetime
    ) -> Invite | None:
        try:
            with self._engine.begin() as conn:
                set_user_context(conn, admin_id)
                row = conn.execute(
                    text(
                        "INSERT INTO app.invites (user_id, email, token_hash, expires_at)"  # noqa: S608
                        f" VALUES (:u, lower(:e), :h, :x) RETURNING {_INVITE_COLUMNS}"
                    ),
                    {"u": admin_id, "e": email, "h": token_hash, "x": expires_at},
                ).one()
                _audit(conn, admin_id, "invite_created", {"invite_id": str(row[0])})
        except ProgrammingError:
            return None  # the RLS policy: only an admin may invite (migration 0007)
        return _invite(row)

    def invites(self, admin_id: UUID) -> list[Invite]:
        with self._engine.begin() as conn:
            set_user_context(conn, admin_id)
            rows = conn.execute(
                text(
                    f"SELECT {_INVITE_COLUMNS} FROM app.invites"  # noqa: S608 - fixed columns
                    " WHERE user_id = :u ORDER BY created_at DESC"
                ),
                {"u": admin_id},
            ).all()
        return [_invite(r) for r in rows]

    def revoke_invite(self, admin_id: UUID, invite_id: UUID) -> bool:
        with self._engine.begin() as conn:
            set_user_context(conn, admin_id)
            changed = conn.execute(
                text(
                    "UPDATE app.invites SET revoked_at = now()"
                    " WHERE user_id = :u AND invite_id = :i"
                    " AND used_at IS NULL AND revoked_at IS NULL"
                ),
                {"u": admin_id, "i": invite_id},
            ).rowcount
            if changed:
                _audit(conn, admin_id, "invite_revoked", {"invite_id": str(invite_id)})
        return bool(changed)

    def invite_email(self, token_hash: str) -> str | None:
        with self._engine.begin() as conn:  # before login: no user context
            found = conn.execute(
                text("SELECT app.invite_email(:h)"), {"h": token_hash}
            ).scalar_one_or_none()
        return None if found is None else str(found)

    def accept_invite(self, token_hash: str, email: str) -> UUID | None:
        with self._engine.begin() as conn:
            found = conn.execute(
                text("SELECT app.accept_invite(:h, :e)"), {"h": token_hash, "e": email}
            ).scalar_one_or_none()
        return None if found is None else UUID(str(found))

    def admin_users(self, admin_id: UUID) -> list[AdminUser]:
        with self._engine.begin() as conn:
            set_user_context(conn, admin_id)
            rows = conn.execute(text("SELECT * FROM app.admin_users()")).all()
        return [AdminUser(*r) for r in rows]

    def google_status(self, user_id: UUID) -> GoogleStatus:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            found = conn.execute(text("SELECT app.google_status()")).scalar_one()
        return cast(GoogleStatus, str(found))

    def history(self, user_id: UUID, limit: int) -> list[HistoryItem]:
        with self._engine.begin() as conn:
            set_user_context(conn, user_id)
            rows = conn.execute(
                text(
                    "SELECT a.action_id, a.kind,"
                    " CASE WHEN a.status = 'pending' THEN 'expired' ELSE a.status END,"
                    " coalesce(a.executed_at, a.decided_at, a.expires_at), a.payload, p.channel,"
                    " a.failure_reason"
                    " FROM app.pending_actions AS a"
                    " LEFT JOIN app.approvals AS p"
                    " ON p.user_id = a.user_id AND p.action_id = a.action_id"
                    " WHERE a.user_id = :u"
                    # Decided actions, and pending ones whose time passed (they read as expired).
                    " AND NOT (a.status = 'pending' AND a.expires_at > now())"
                    " ORDER BY 4 DESC LIMIT :n"
                ),
                {"u": user_id, "n": limit},
            ).all()
        return [
            HistoryItem(UUID(str(r[0])), r[1], r[2], r[3], dict(r[4]), r[5], r[6]) for r in rows
        ]
