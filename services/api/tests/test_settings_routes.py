"""Scheduling settings from the web app (UC-A5, invariant 9). Synthetic data only."""

from typing import Any

from test_auth_and_approvals import Setup, s  # noqa: F401 - the fixture

GOOD: dict[str, Any] = {
    "time_zone": "Asia/Jerusalem",
    "work_days": [0, 1, 2, 3, 4],
    "work_start": "08:30",
    "work_end": "17:00",
    "end_of_workday": "21:00",
    "buffer_minutes": 10,
    "default_duration_minutes": 45,
}


def test_defaults_before_anything_is_saved(s: Setup) -> None:  # noqa: F811
    s.log_in()
    got = s.client.get("/settings").json()
    assert got["work_start"] == "09:00" and got["end_of_workday"] == "18:00"
    assert got["updated_via"] is None


def test_save_and_read_back(s: Setup) -> None:  # noqa: F811
    csrf = s.log_in()
    saved = s.client.put("/settings", json=GOOD, headers={"X-CSRF-Token": csrf})
    assert saved.status_code == 200
    assert saved.json()["end_of_workday"] == "21:00" and saved.json()["updated_via"] == "web"
    assert s.client.get("/settings").json()["default_duration_minutes"] == 45
    assert (s.user, "settings_changed") in s.store.audits


def test_t4_settings_change_only_with_a_csrf_token(s: Setup) -> None:  # noqa: F811
    s.log_in()
    assert s.client.put("/settings", json=GOOD).status_code == 403
    assert s.user not in s.store.saved_settings


def test_t4_settings_need_a_session(s: Setup) -> None:  # noqa: F811
    assert s.client.get("/settings").status_code == 401


def test_impossible_settings_are_refused(s: Setup) -> None:  # noqa: F811
    csrf = s.log_in()
    bad: list[dict[str, Any]] = [
        {"time_zone": "Mars/Olympus"},
        {"work_days": []},
        {"work_days": [7]},
        {"work_start": "18:00", "work_end": "09:00"},
        {"end_of_workday": "07:00"},  # approvals would expire before work starts (E7)
        {"work_start": "9:00"},
        {"buffer_minutes": -5},
        {"default_duration_minutes": 600},
        {"buffer_minutes": "10"},  # no silent coercion
        {"is_admin": True},  # unknown fields are an error
    ]
    for change in bad:
        response = s.client.put(
            "/settings", json={**GOOD, **change}, headers={"X-CSRF-Token": csrf}
        )
        assert response.status_code == 422, change
    assert s.user not in s.store.saved_settings
