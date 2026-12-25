"""End-to-end pipeline tests on synthetic mails, with a fake resolver (no network).

This is the core promise of the app: the same car arriving in several mails
(with different tracking links each time) produces exactly one notification.
"""

from pathlib import Path

from car_finder.pipeline import fallback_listing_id, process_texts
from car_finder.resolver import Resolved
from car_finder.store import Store

FIXTURES = Path(__file__).parent / "fixtures"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


# The same car, re-notified in a later mail with a different tracking link.
# Both links resolve to the same canonical listing, like the real service does.
SAME_CAR_URLS = (
    "https://clicks.updates.otomoto.pl/f/a/EEEEfake-link-token-3~~/FFFFtest-sig-3~",  # sample_mail
    "https://clicks.updates.otomoto.pl/f/a/OOOOfake-link-token-8~~/PPPPtest-sig-8~",  # single_listing_mail
)
SAME_CAR = Resolved(
    canonical_url="https://www.otomoto.pl/osobowe/oferta/test-car-123.html",
    listing_id="123",
)


def collector(notified: list):
    """Two-argument notify callback matching process_texts' notify(listing, url)."""
    return lambda listing, url: notified.append((listing, url))


def fake_resolve(tracking_url: str) -> Resolved:
    if tracking_url in SAME_CAR_URLS:
        return SAME_CAR
    tail = tracking_url.rsplit("/", 1)[-1]
    return Resolved(
        canonical_url=f"https://www.otomoto.pl/osobowe/oferta/{tail}.html",
        listing_id=tail,
    )


def test_notify_failure_keeps_listing_pending(tmp_path: Path):
    import pytest

    store = Store(tmp_path / "db.sqlite3")

    def broken_notify(listing, url):
        raise RuntimeError("telegram down")

    with pytest.raises(RuntimeError):
        process_texts(
            [("m-1", read_fixture("single_listing_mail.txt"))], store, broken_notify,
            resolve_fn=fake_resolve, pause=0,
        )
    # Nothing stored, nothing marked processed: the next cycle retries instead of losing the car.
    assert store.has_listing("123") is False
    assert store.is_message_processed("m-1") is False


def test_same_car_in_two_mails_notifies_once(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    notified: list = []
    # sample_mail: Test Make Model + Test Make Model 1.0 Test Trim (both new);
    # single_listing_mail: re-notifies Test Make Model 1.0 Test Trim via a fresh tracking link.
    mails = [
        ("m-1", read_fixture("sample_mail.txt")),
        ("m-2", read_fixture("single_listing_mail.txt")),
    ]
    new_count = process_texts(mails, store, collector(notified), resolve_fn=fake_resolve, pause=0)
    assert new_count == 2  # second mail's car is the same listing: deduped
    assert len(notified) == 2
    assert notified[1][0].title == "Test Make Model 1.0 Test Trim"


def test_second_run_over_same_mails_notifies_nothing(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    notified: list = []
    mails = [
        ("m-1", read_fixture("sample_mail.txt")),
        ("m-2", read_fixture("single_listing_mail.txt")),
    ]
    process_texts(mails, store, collector(notified), resolve_fn=fake_resolve, pause=0)
    notified.clear()
    assert process_texts(mails, store, collector(notified), resolve_fn=fake_resolve, pause=0) == 0
    assert notified == []


def test_backfill_mode_notify_none_counts_but_stays_silent(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    mails = [("m-1", read_fixture("sample_mail.txt"))]
    assert process_texts(mails, store, None, resolve_fn=fake_resolve, pause=0) == 2
    # Silent backfill seeded the db; the same car in a later mail is no longer new.
    notified: list = []
    later = [("m-2", read_fixture("single_listing_mail.txt"))]
    assert process_texts(later, store, collector(notified), resolve_fn=fake_resolve, pause=0) == 0
    assert notified == []


def test_unresolvable_link_falls_back_to_stable_hash(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    notified: list = []

    def none_resolve(tracking_url: str) -> None:
        return None

    mails = [("m-1", read_fixture("single_listing_mail.txt"))]
    assert process_texts(mails, store, collector(notified), resolve_fn=none_resolve, pause=0) == 1
    notified.clear()
    assert process_texts(
        [("m-1", read_fixture("single_listing_mail.txt"))], store, collector(notified),
        resolve_fn=none_resolve, pause=0,
    ) == 0
    assert notified == []


def test_fallback_listing_id_is_stable_and_discriminating():
    from car_finder.parser import Listing

    car = Listing(search="S", title="Test Car", price=100, tracking_url="u")
    same_car = Listing(search="S", title="Test Car", price=100, tracking_url="different-u")
    other = Listing(search="S", title="Other Car", price=100, tracking_url="u")
    assert fallback_listing_id(car) == fallback_listing_id(same_car)
    assert fallback_listing_id(car) != fallback_listing_id(other)
