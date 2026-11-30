"""The home screen's numbers (UC-A3): what the agent did, and what the guards stopped.

Most of the work happens in WhatsApp, so the web app is where the owner sees the whole
picture. Counts only: no subject, sender or body ever reaches this response (T19, T22).
"""

from pydantic import BaseModel

from api.store import Dashboard
from shared.security import KINDS

# Security events grouped the way the owner thinks about them. Each group names its threats
# from docs/02-threat-model.md; the web app shows them as tags.
GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("תוכניות שהשומר עצר", ("policy_guard_rejected", "confirm_slot_not_offered")),
    (
        "שליחות שנעצרו רגע לפני",
        (
            "execute_unknown_action",
            "execute_refused_no_valid_approval",
            "execute_refused_hash_mismatch",
            "execute_refused_recipient_not_in_thread",
        ),
    ),
    (
        "הודעות ווטסאפ שנדחו",
        (
            "whatsapp_bad_signature",
            "whatsapp_unknown_sender",
            "whatsapp_number_taken",
            "whatsapp_unknown_button",
        ),
    ),
    ("ניסיונות עצירה שגויים", ("stop_code_failed",)),
    ("הצפת מיילים שנבלמה", ("email_rate_limited",)),
    (
        "חריגות בחיבור ל-Google",
        (
            "oauth_invalid_state",
            "oauth_exchange_failed",
            "google_account_mismatch",
            "google_token_rejected",
        ),
    ),
    ("הפרדה בין משתמשים", ("plan_task_mismatch", "free_busy_task_mismatch")),
)


class SecurityGroupOut(BaseModel):
    label: str
    count: int
    threats: list[str]


class DashboardOut(BaseModel):
    days: int
    waiting: int
    conversations: int
    proposals: int
    approved: int
    booked: int
    approvals_web: int
    approvals_whatsapp: int
    median_minutes_to_approve: float | None
    security: list[SecurityGroupOut]  # largest first; empty groups left out
    security_total: int
    filtered_emails_week: int


def dashboard_out(d: Dashboard, days: int) -> DashboardOut:
    groups = []
    for label, kinds in GROUPS:
        count = sum(d.security_events.get(k, 0) for k in kinds)
        if count:
            threats = sorted({t for k in kinds for t in KINDS[k]}, key=lambda t: (t[0], int(t[1:])))
            groups.append(SecurityGroupOut(label=label, count=count, threats=threats))
    groups.sort(key=lambda g: -g.count)
    by = d.approvals_by_channel
    return DashboardOut(
        days=days,
        waiting=d.waiting,
        conversations=d.conversations,
        proposals=d.proposals,
        approved=d.approved,
        booked=d.booked,
        approvals_web=by.get("web", 0),
        approvals_whatsapp=by.get("whatsapp", 0) + by.get("whatsapp_command", 0),
        median_minutes_to_approve=d.median_minutes_to_approve,
        security=groups,
        security_total=sum(g.count for g in groups),
        filtered_emails_week=d.filtered_emails_week,
    )
