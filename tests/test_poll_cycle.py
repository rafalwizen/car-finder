"""Tests for the AgentMail poll cycle (cursor handling + dedupe across cycles)."""

from pathlib import Path

from car_finder.agentmail import MailMessage
from car_finder.pipeline import CURSOR_KEY, rewind_cursor, run_poll_cycle
from car_finder.resolver import Resolved
from car_finder.store import Store

FIXTURES = Path(__file__).parent / "fixtures"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def collector(notified: list):
    return lambda listing, url: notified.append((listing, url))


# The same car re-notified in a later mail with a different tracking link;
# both links resolve to the same canonical listing, like the real service does.
SAME_CAR_URLS = (
    "https://clicks.updates.otomoto.pl/f/a/EEEEfake-link-token-3~~/FFFFtest-sig-3~",  # sample_mail
    "https://clicks.updates.otomoto.pl/f/a/OOOOfake-link-token-8~~/PPPPtest-sig-8~",  # single_listing_mail
)
SAME_CAR = Resolved(
    canonical_url="https://www.otomoto.pl/osobowe/oferta/test-car-123.html",
    listing_id="123",
)


def fake_resolve(tracking_url: str) -> Resolved:
    if tracking_url in SAME_CAR_URLS:
        return SAME_CAR
    tail = tracking_url.rsplit("/", 1)[-1]
    return Resolved(
        canonical_url=f"https://www.otomoto.pl/osobowe/oferta/{tail}.html",
        listing_id=tail,
    )


class FakeClient:
    def __init__(self, messages: list[MailMessage], texts: dict[str, str | None]):
        self._messages = messages
        self._texts = texts
        self.list_calls: list = []

    def list_otomoto_messages(self, after: str | None = None) -> list[MailMessage]:
        self.list_calls.append(after)
        return [m for m in self._messages if after is None or m.timestamp > after]

    def get_message_text(self, message_id: str) -> str | None:
        return self._texts[message_id]


def test_poll_cycle_processes_mail_and_advances_cursor(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    client = FakeClient(
        messages=[MailMessage("m1", "2026-12-24T10:00:00+00:00", "otomoto", "s")],
        texts={"m1": read_fixture("sample_mail.txt")},
    )
    notified: list = []
    assert run_poll_cycle(client, store, collector(notified), resolve_fn=fake_resolve, pause=0) == 2
    assert store.get_meta(CURSOR_KEY) == "2026-12-24T10:00:00+00:00"


def test_second_cycle_rewinds_cursor_and_notifies_nothing(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    client = FakeClient(
        messages=[MailMessage("m1", "2026-12-24T10:00:00+00:00", "otomoto", "s")],
        texts={"m1": read_fixture("sample_mail.txt")},
    )
    notified: list = []
    run_poll_cycle(client, store, collector(notified), resolve_fn=fake_resolve, pause=0)
    notified.clear()

    assert run_poll_cycle(client, store, collector(notified), resolve_fn=fake_resolve, pause=0) == 0
    assert notified == []
    # The second fetch must overlap the cursor window instead of trusting it blindly.
    assert client.list_calls[1] == "2026-12-24T09:59:00.000Z"


def test_new_mail_in_second_cycle_notifies_only_new_car(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    texts = {
        "m1": read_fixture("sample_mail.txt"),
        "m2": read_fixture("single_listing_mail.txt"),  # re-notifies the same car
    }
    client = FakeClient(
        messages=[
            MailMessage("m1", "2026-12-24T10:00:00+00:00", "otomoto", "s"),
            MailMessage("m2", "2026-12-25T10:00:00+00:00", "otomoto", "s"),
        ],
        texts=texts,
    )
    notified: list = []
    run_poll_cycle(client, store, collector(notified), resolve_fn=fake_resolve, pause=0)
    notified.clear()
    # Second mail re-notifies Test Make Model 1.0 Test Trim with a fresh tracking link.
    client._messages = [m for m in client._messages if m.message_id == "m2"]
    assert run_poll_cycle(client, store, collector(notified), resolve_fn=fake_resolve, pause=0) == 0
    assert notified == []


def test_message_without_text_is_skipped_but_cursor_advances(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    client = FakeClient(
        messages=[MailMessage("m1", "2026-12-24T10:00:00+00:00", "otomoto", "s")],
        texts={"m1": None},
    )
    assert run_poll_cycle(client, store, collector([]), resolve_fn=fake_resolve, pause=0) == 0
    assert store.get_meta(CURSOR_KEY) == "2026-12-24T10:00:00+00:00"


def test_rewind_cursor():
    assert rewind_cursor(None) is None
    assert rewind_cursor("not-a-date") == "not-a-date"
    assert rewind_cursor("2026-12-24T10:00:00+00:00") == "2026-12-24T09:59:00.000Z"


def test_rewind_cursor_matches_agentmail_timestamp_format():
    # Regression: the API rejects "+00:00" offsets in the after parameter.
    assert rewind_cursor("2026-12-18T18:16:36.863Z") == "2026-12-18T18:15:36.863Z"
