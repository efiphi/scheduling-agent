"""WhatsApp inbox and webhook (whatsapp.py): T8, T28, UC-W7, UC-W8, invariant 12."""

import hashlib
import hmac
import json
from dataclasses import dataclass, field
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from api_fakes import FakeLogin, FakeRedis, FakeSessions, FakeStore
from fastapi.testclient import TestClient
from pydantic import SecretStr
from redis import Redis

from api.main import Deps, WhatsAppDeps, create_app
from api.whatsapp import (
    DECIDE_ABOVE,
    NO_SUMMARY,
    PAUSED_REPLY,
    STOP_FAILURE_LIMIT,
    VERIFIED_REPLY,
    Inbound,
    Inbox,
    InboxState,
    Notifier,
    hash_stop_code,
    parse_messages,
    split_message,
    stop_code_matches,
    valid_signature,
)

OWNER = "972500000001"
BACKUP = "972500000002"
STRANGER = "972500000009"
SECRET = SecretStr("synthetic-app-secret")


@dataclass
class FakeState:
    counts: dict[tuple[str, str], int] = field(default_factory=dict)
    windows: set[UUID] = field(default_factory=set)
    codes: dict[str, UUID] = field(default_factory=dict)
    seen: set[str] = field(default_factory=set)

    def handled(self, message_id: str) -> bool:
        return message_id in self.seen

    def mark_handled(self, message_id: str) -> None:
        self.seen.add(message_id)

    def over_limit(self, kind: str, key: str, limit: tuple[int, int]) -> bool:
        self.counts[(kind, key)] = self.counts.get((kind, key), 0) + 1
        return self.counts[(kind, key)] > limit[0]

    def limited(self, kind: str, key: str, limit: tuple[int, int]) -> bool:
        return self.counts.get((kind, key), 0) >= limit[0]

    def open_window(self, user_id: UUID) -> None:
        self.windows.add(user_id)

    def window_open(self, user_id: UUID) -> bool:
        return user_id in self.windows

    def start_verification(self, user_id: UUID) -> str:
        self.codes["K7P3Q9M2"] = user_id
        return "K7P3Q9M2"

    def take_verification(self, text: str) -> UUID | None:
        for word in text.upper().split():
            if word in self.codes:
                return self.codes.pop(word)
        return None


@dataclass
class FakeSender:
    sent: list[tuple[str, str]] = field(default_factory=list)
    buttons: list[tuple[str, str, list[tuple[str, str]]]] = field(default_factory=list)
    templates: list[tuple[str, str]] = field(default_factory=list)
    template_params: list[tuple[str, ...]] = field(default_factory=list)

    def send_text(self, to: str, text: str) -> None:
        self.sent.append((to, text))

    def send_buttons(self, to: str, text: str, buttons: list[tuple[str, str]]) -> None:
        self.buttons.append((to, text, buttons))

    def send_template(
        self, to: str, name: str, language: str, params: tuple[str, ...] = ()
    ) -> None:
        self.templates.append((to, name))
        self.template_params.append(params)


@dataclass
class Setup:
    inbox: Inbox
    store: FakeStore
    state: FakeState
    sender: FakeSender
    user: UUID


@pytest.fixture
def s() -> Setup:
    store, state, sender = FakeStore(), FakeState(), FakeSender()
    user = store.add_user()
    store.numbers[user] = OWNER
    store.backups[user] = [BACKUP]
    store.stop_hashes[user] = hash_stop_code("purple elephant 42")
    inbox = Inbox(store=store, state=cast(InboxState, state), sender=sender)
    return Setup(inbox, store, state, sender, user)


def msg(sender: str, text: str) -> Inbound:
    return Inbound(sender=sender, text=text, message_id=f"wamid.{uuid4().hex}")


# --- Unknown numbers --------------------------------------------------------------------


def test_uc_w7_an_unknown_number_gets_no_reply_and_nothing_happens(s: Setup) -> None:
    assert s.inbox.handle(msg(STRANGER, "what meetings does Efi have tomorrow?")) == "dropped"
    assert s.sender.sent == []
    assert (None, "whatsapp_unknown_sender") in s.store.events


def test_inbound_verification_binds_the_number_once(s: Setup) -> None:
    newcomer = s.store.add_user("new@example.com")
    code = s.state.start_verification(newcomer)
    assert s.inbox.handle(msg(STRANGER, f"אימות {code}")) == "verified"
    assert s.store.numbers[newcomer] == STRANGER
    assert s.sender.sent == [(STRANGER, VERIFIED_REPLY)]
    # The code works once.
    assert s.inbox.handle(msg("972500000008", code)) == "dropped"


def test_t28_unknown_numbers_cannot_guess_verification_codes_forever(s: Setup) -> None:
    for _ in range(5):
        s.inbox.handle(msg(STRANGER, "AAAAAAAA"))
    assert s.inbox.handle(msg(STRANGER, "BBBBBBBB")) == "rate_limited"


# --- The stop code ------------------------------------------------------------------------


@pytest.mark.parametrize("sender", [OWNER, BACKUP])
def test_uc_w8_the_stop_code_pauses_and_cancels_from_the_own_or_a_backup_number(
    s: Setup, sender: str
) -> None:
    s.store.add_action(s.user)
    assert s.inbox.handle(msg(sender, "  Purple   ELEPHANT 42 ")) == "stopped"
    assert s.store.users[s.user].status == "paused"
    assert s.store.actions(s.user, "pending") == []
    assert s.sender.sent == [(sender, PAUSED_REPLY)]


def test_t8_the_stop_code_from_an_unknown_number_does_nothing(s: Setup) -> None:
    # Something you know is not enough: it must come from a registered phone too.
    assert s.inbox.handle(msg(STRANGER, "purple elephant 42")) == "dropped"
    assert s.store.users[s.user].status == "active"


def test_a_backup_number_can_only_stop_nothing_else(s: Setup) -> None:
    assert s.inbox.handle(msg(BACKUP, "approve everything please")) == "backup_ignored"
    assert s.sender.sent == []
    assert (s.user, "stop_code_failed") in s.store.events


def test_t28_after_too_many_wrong_codes_even_the_right_one_is_not_checked(s: Setup) -> None:
    for _ in range(STOP_FAILURE_LIMIT[0]):
        s.inbox.handle(msg(BACKUP, "wrong guess"))
    assert s.inbox.handle(msg(BACKUP, "purple elephant 42")) == "stop_locked"
    assert s.store.users[s.user].status == "active"


def test_stop_code_is_stored_as_argon2id_not_plain_text() -> None:
    stored = hash_stop_code("purple elephant 42")
    assert stored.startswith("$argon2id$") and "purple" not in stored
    assert stop_code_matches(stored, "PURPLE elephant 42")
    assert not stop_code_matches(stored, "purple elephant 43")


# --- The owner ---------------------------------------------------------------------------


def test_the_owner_opens_the_24_hour_window(s: Setup) -> None:
    assert s.inbox.handle(msg(OWNER, "היי")) == "owner"
    assert s.state.window_open(s.user)


def test_a_paused_agent_says_so_and_does_nothing(s: Setup) -> None:
    s.store.pause(s.user, "web")
    assert s.inbox.handle(msg(OWNER, "תאשר הכל")) == "paused"


def test_t28_a_flood_from_one_number_is_dropped_early(s: Setup) -> None:
    for _ in range(20):
        s.inbox.handle(msg(OWNER, "hi"))
    assert s.inbox.handle(msg(OWNER, "hi")) == "rate_limited"


# --- The webhook ---------------------------------------------------------------------------


def signed(body: bytes) -> str:
    return (
        "sha256=" + hmac.new(SECRET.get_secret_value().encode(), body, hashlib.sha256).hexdigest()
    )


def test_signature_check() -> None:
    body = b'{"entry": []}'
    assert valid_signature(SECRET, body, signed(body))
    assert not valid_signature(SECRET, body + b" ", signed(body))
    assert not valid_signature(SECRET, body, None)
    assert not valid_signature(SECRET, body, "sha256=" + "0" * 64)


def webhook_client(s: Setup) -> TestClient:
    wa = WhatsAppDeps(
        inbox=s.inbox,
        state=cast(InboxState, s.state),
        app_secret=SECRET,
        verify_token=SecretStr("synthetic-verify"),
        agent_number="+1 555 0100",
    )
    deps = Deps(
        login=FakeLogin(),
        sessions=FakeSessions(),
        store=s.store,
        redis=cast(Redis, FakeRedis()),
        web_app_url="http://localhost:5173/",
        cookie_secure=True,
        whatsapp=wa,
    )
    return TestClient(create_app(deps))


def payload(sender: str, text: str) -> dict[str, Any]:
    message = {"from": sender, "id": "wamid.1", "type": "text", "text": {"body": text}}
    return {"entry": [{"changes": [{"value": {"messages": [message]}}]}]}


def test_t9_a_webhook_without_metas_signature_is_refused_unread(s: Setup) -> None:
    body = json.dumps(payload(OWNER, "purple elephant 42")).encode()
    client = webhook_client(s)
    assert (
        client.post(
            "/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=00"}
        ).status_code
        == 403
    )
    assert s.store.users[s.user].status == "active"


def test_a_signed_webhook_is_processed(s: Setup) -> None:
    body = json.dumps(payload(OWNER, "purple elephant 42")).encode()
    response = webhook_client(s).post(
        "/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": signed(body)}
    )
    assert response.status_code == 200
    assert s.store.users[s.user].status == "paused"


def test_handshake_needs_our_verify_token(s: Setup) -> None:
    client = webhook_client(s)
    good = {"hub.mode": "subscribe", "hub.verify_token": "synthetic-verify", "hub.challenge": "42"}
    assert client.get("/whatsapp/webhook", params=good).text == "42"
    assert (
        client.get("/whatsapp/webhook", params={**good, "hub.verify_token": "x"}).status_code == 403
    )


def test_only_text_messages_with_a_numeric_sender_are_read() -> None:
    body = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {"from": OWNER, "type": "text", "text": {"body": "hi"}},
                                {"from": OWNER, "type": "image", "image": {}},
                                {"from": "not-a-number", "type": "text", "text": {"body": "x"}},
                            ],
                            "statuses": [{"status": "delivered"}],
                        }
                    }
                ]
            }
        ]
    }
    assert [(m.sender, m.text) for m in parse_messages(body)] == [(OWNER, "hi"), (OWNER, "")]


def test_the_public_webhook_app_exposes_nothing_but_the_webhook(s: Setup) -> None:
    from api.main import create_webhook_app

    wa = WhatsAppDeps(
        inbox=s.inbox,
        state=cast(InboxState, s.state),
        app_secret=SECRET,
        verify_token=SecretStr("synthetic-verify"),
        agent_number="",
    )
    deps = Deps(
        login=FakeLogin(),
        sessions=FakeSessions(),
        store=s.store,
        redis=cast(Redis, FakeRedis()),
        web_app_url="",
        cookie_secure=True,
        whatsapp=wa,
    )
    client = TestClient(create_webhook_app(deps))
    assert client.get("/healthz").status_code == 200
    for path in ("/me", "/actions", "/auth/google/login", "/security", "/docs", "/openapi.json"):
        assert client.get(path).status_code == 404
    body = json.dumps(payload(OWNER, "hi")).encode()
    assert (
        client.post(
            "/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": signed(body)}
        ).status_code
        == 200
    )


# --- The approval card (ADR-019) -------------------------------------------------------------

INCOMING = {
    "sender": "dana@example.org",
    "subject": "פגישה על התקציב",
    "summary": "השולח מבקש שיחה, ושואל גם על התקציב.",
}


def action_with(s: Setup, **changes: Any) -> Any:
    action_id = s.store.add_action(s.user)
    _, action = s.store.actions_by_id[action_id]
    action.payload.update(changes)
    return action


def test_adr_019_the_card_shows_sender_subject_and_summary(s: Setup) -> None:
    action_with(s, incoming=INCOMING)
    assert s.inbox.handle(msg(OWNER, "hi")) == "offered"
    [(_, card, _)] = s.sender.buttons
    for value in INCOMING.values():
        assert value in card


def test_adr_019_without_a_summary_the_card_says_to_read_the_original(s: Setup) -> None:
    action_with(s, incoming={**INCOMING, "summary": None})
    s.inbox.handle(msg(OWNER, "hi"))
    [(_, card, _)] = s.sender.buttons
    assert NO_SUMMARY in card


def test_e10_an_action_from_before_the_summary_still_shows(s: Setup) -> None:
    action_with(s)
    assert s.inbox.handle(msg(OWNER, "hi")) == "offered"


def test_e10_a_long_card_is_sent_whole_never_cut(s: Setup) -> None:
    ending = "סוף-התקציר"
    long_summary = "מילה " * 280 + ending  # over the 1024 a message with buttons may hold
    action = action_with(s, incoming={**INCOMING, "summary": long_summary})
    s.inbox.handle(msg(OWNER, "hi"))
    assert ending in " ".join(text for _, text in s.sender.sent)
    [(_, question, buttons)] = s.sender.buttons
    assert question == DECIDE_ABOVE
    # The buttons still approve exactly this content (invariant 4).
    assert action.content_hash in buttons[0][0]


def test_split_message_loses_nothing_and_respects_the_limit() -> None:
    lines = ["א" * 30] * 400
    parts = split_message("\n".join(lines), limit=100)
    assert all(len(part) <= 100 for part in parts)
    assert "".join(parts).replace("\n", "") == "".join(lines)
    assert split_message("ב" * 250, limit=100) == ["ב" * 100, "ב" * 100, "ב" * 50]


def test_e2_the_card_shows_every_recipients_full_address(s: Setup) -> None:
    action_with(s, to=["dana@example.org", "dani@example.net"])
    s.inbox.handle(msg(OWNER, "hi"))
    [(_, card, _)] = s.sender.buttons
    assert "dana@example.org" in card and "dani@example.net" in card


def test_t27_the_agent_writes_only_to_a_registered_number(s: Setup) -> None:
    other_user = s.store.add_user()
    action_id = s.store.add_action(other_user)
    notifier = Notifier(
        store=s.store,
        state=cast(InboxState, s.state),
        inbox=s.inbox,
        sender=s.sender,
        template=None,
    )
    assert notifier.notify(other_user, action_id) == "no_whatsapp"
    assert s.sender.sent == [] and s.sender.buttons == [] and s.sender.templates == []


def test_t9_a_webhook_with_a_bad_signature_is_counted_not_stored(
    s: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    counted: list[str] = []
    monkeypatch.setattr("shared.security.record", lambda kind, user_id=None: counted.append(kind))
    response = webhook_client(s).post(
        "/whatsapp/webhook", content=b"{}", headers={"x-hub-signature-256": "sha256=00"}
    )
    assert response.status_code == 403
    assert counted == ["whatsapp_bad_signature"]
    assert s.store.events == []


def test_a_message_meta_sends_twice_is_handled_once(s: Setup) -> None:
    s.store.add_action(s.user)
    first = Inbound(sender=OWNER, text="היי", message_id="wamid.same")
    assert s.inbox.handle(first) == "offered"
    assert s.inbox.handle(first) == "duplicate"
    assert len(s.sender.buttons) == 1


def test_invariant_12_a_stop_code_whose_handling_failed_is_handled_on_the_resend(s: Setup) -> None:
    s.store.stop_hashes[s.user] = hash_stop_code("purple elephant 42")
    message = Inbound(sender=OWNER, text="purple elephant 42", message_id="wamid.stop")
    real_pause, calls = s.store.pause, []

    def broken_once(user_id: UUID, channel: str) -> int:
        calls.append(user_id)
        if len(calls) == 1:
            raise RuntimeError("database unavailable")
        return real_pause(user_id, channel)

    s.store.pause = broken_once  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        s.inbox.handle(message)
    assert s.inbox.handle(message) == "stopped"  # Meta's re-send is not dropped
