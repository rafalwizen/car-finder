"""Tests for the sqlite deduplication store."""

from pathlib import Path

from car_finder.parser import Listing
from car_finder.store import Store


def make_listing(title: str = "Test Car", price: int = 100, search: str = "Search A") -> Listing:
    return Listing(search=search, title=title, price=price, tracking_url="https://clicks.updates.otomoto.pl/f/a/x")


def test_add_listing_new_then_duplicate(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    listing = make_listing()
    url = "https://www.otomoto.pl/osobowe/oferta/test-car-123.html"
    assert store.add_listing("id-1", listing, url) is True
    assert store.add_listing("id-1", listing, url) is False


def test_add_listing_different_ids_are_both_new(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    assert store.add_listing("id-1", make_listing(title="A"), None) is True
    assert store.add_listing("id-2", make_listing(title="B"), None) is True
    assert store.listing_count() == 2


def test_processed_messages(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    assert store.is_message_processed("m-1") is False
    store.add_processed_message("m-1")
    assert store.is_message_processed("m-1") is True
    store.add_processed_message("m-1")  # idempotent
    assert store.message_count() == 1


def test_meta_roundtrip(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    assert store.get_meta("cursor") is None
    store.set_meta("cursor", "2026-12-25T10:00:00Z")
    assert store.get_meta("cursor") == "2026-12-25T10:00:00Z"
    store.set_meta("cursor", "2026-12-26T10:00:00Z")  # upsert
    assert store.get_meta("cursor") == "2026-12-26T10:00:00Z"


def test_is_fresh(tmp_path: Path):
    store = Store(tmp_path / "db.sqlite3")
    assert store.is_fresh() is True
    store.add_listing("id-1", make_listing(), None)
    assert store.is_fresh() is False


def test_creates_missing_parent_dirs(tmp_path: Path):
    db_path = tmp_path / "nested" / "dir" / "db.sqlite3"
    Store(db_path)
    assert db_path.exists()
