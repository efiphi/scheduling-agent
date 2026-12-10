"""The demo counterpart (demo/counterpart.py): it may only ever write to the demo mailbox."""

from __future__ import annotations

import email.message
from datetime import date
from email.message import EmailMessage

import pytest

from demo import counterpart

SENDER = "counterpart@example.com"
DEMO = "demo-mailbox@example.com"


def test_the_batch_goes_only_to_the_demo_mailbox() -> None:
    messages = counterpart.batch(SENDER, DEMO, date(2026, 12, 9))
    assert len(messages) == 4
    for m in messages:
        counterpart.guard(m, DEMO)
        assert "09.12" in m["Subject"]


def test_any_other_recipient_is_refused_before_connecting(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_network(*_: object, **__: object) -> None:
        raise AssertionError("connected to SMTP")

    monkeypatch.setattr("smtplib.SMTP_SSL", no_network)
    good, bad = counterpart.batch(SENDER, DEMO, date(2026, 12, 9))[:2]
    bad.replace_header("To", "someone@example.org")
    with pytest.raises(counterpart.NotTheDemoMailbox):
        counterpart.send([good, bad], SENDER, "app-password", DEMO)

    hidden = counterpart.batch(SENDER, DEMO, date(2026, 12, 9))[0]
    hidden["Bcc"] = "someone@example.org"
    with pytest.raises(counterpart.NotTheDemoMailbox):
        counterpart.guard(hidden, DEMO)


def _offer(body: str) -> email.message.Message:
    m = EmailMessage()
    m["From"] = DEMO
    m["Subject"] = "Re: Quick sync on the Q1 roadmap (09.12)"
    m["Message-ID"] = "<offer-1@example.com>"
    m.set_content(body)
    # Round-trip through bytes, as the reply mode reads it from IMAP.
    return counterpart.parse_offer(m.as_bytes())


def test_reply_picks_the_first_slot_in_the_thread() -> None:
    offer = _offer(
        "Hi Dana,\n\nThese times work:\n"
        "- Thursday, 10 December, 10:00-10:30\n"
        "- Friday, 11 December, 09:00-09:30\n\n"
        "Sent by the user's scheduling agent."
    )
    reply = counterpart.pick_reply(offer, SENDER, DEMO)
    assert reply is not None
    assert "Thursday, 10 December, 10:00-10:30 works for me" in reply.get_content()
    assert reply["In-Reply-To"] == "<offer-1@example.com>"
    assert reply["Subject"] == "Re: Quick sync on the Q1 roadmap (09.12)"
    counterpart.guard(reply, DEMO)


def test_reply_in_hebrew_for_a_hebrew_offer() -> None:
    reply = counterpart.pick_reply(_offer("- יום חמישי, 10 בדצמבר, 10:00-10:30\n"), SENDER, DEMO)
    assert reply is not None
    assert "יום חמישי, 10 בדצמבר, 10:00-10:30 מתאים לי" in reply.get_content()


def test_no_reply_without_a_slot() -> None:
    assert counterpart.pick_reply(_offer("Thanks, talk soon."), SENDER, DEMO) is None
