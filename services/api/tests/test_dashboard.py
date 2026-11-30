"""The home screen's numbers (UC-A3). Counts only, from synthetic data."""

from datetime import timedelta

from api_fakes import HASH
from test_auth_and_approvals import Setup, s  # noqa: F401 - the fixture

from api.dashboard import GROUPS
from shared.security import KINDS

# Kinds left off the security panel on purpose: the owner's own stop is not an attack, and a
# refused login has no user to show it to.
NOT_ON_THE_PANEL = {"agent_stopped_by_code", "login_not_invited"}


def test_every_security_event_kind_is_on_the_panel_or_left_off_on_purpose() -> None:
    grouped = {k for _, kinds in GROUPS for k in kinds}
    assert grouped <= KINDS.keys()
    assert grouped | NOT_ON_THE_PANEL == KINDS.keys()


def test_counts_and_channels(s: Setup) -> None:  # noqa: F811
    csrf = s.log_in()
    approved = s.store.add_action(s.user)
    s.store.add_action(s.user)  # still waiting
    s.store.add_action(s.user, expires_in=timedelta(minutes=-1))  # expired: not waiting
    s.client.post(
        f"/actions/{approved}/approve", json={"content_hash": HASH}, headers={"X-CSRF-Token": csrf}
    )
    s.store.dashboard_events = {"policy_guard_rejected": 3, "whatsapp_unknown_sender": 1, "seed": 9}
    d = s.client.get("/dashboard").json()
    assert (d["waiting"], d["proposals"], d["approved"], d["approvals_web"]) == (1, 3, 1, 1)
    assert d["security"][0] == {
        "label": "תוכניות שהשומר עצר",
        "count": 3,
        "threats": ["T1", "T3", "T5"],
    }
    assert d["security_total"] == 4  # an unlisted kind ("seed") is not counted


def test_t13_the_dashboard_needs_a_session(s: Setup) -> None:  # noqa: F811
    assert s.client.get("/dashboard").status_code == 401
