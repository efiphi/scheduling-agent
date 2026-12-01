"""The daily model spend cap as the rest of the system sees it (T24, E13).

The agent stops reading new email when the day's spend reaches its budget. It also sets this
flag, so the api can tell the owner instead of the agent going quiet (E13). One key per UTC
day, like the agent's cost counter, so the flag clears itself at midnight.
"""

from datetime import UTC, datetime


def reached_key(now: datetime) -> str:
    return f"cost:agent:cap-reached:{now.astimezone(UTC):%Y-%m-%d}"
