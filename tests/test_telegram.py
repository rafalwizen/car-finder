"""Tests for Telegram notifications, with a fake HTTP session (no network)."""

from car_finder.parser import Listing
from car_finder.telegram import fetch_chat_id, send_listing


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self):
        return self._payload


class RecordingSession:
    def __init__(self, payload):
        self._payload = payload
        self.post_calls = []
        self.get_calls = []

    def post(self, url, json=None, timeout=None):
        self.post_calls.append((url, json))
        return FakeResponse(self._payload)

    def get(self, url, timeout=None):
        self.get_calls.append(url)
        return FakeResponse(self._payload)


def test_send_listing_formats_escapes_and_links():
    session = RecordingSession({"ok": True})
    listing = Listing(search="S & <filtr>", title="Test & <Car>", price=6900, tracking_url="u")
    send_listing("TOKEN", "555", listing, "https://www.otomoto.pl/osobowe/oferta/x.html", session=session)

    url, payload = session.post_calls[0]
    assert url == "https://api.telegram.org/botTOKEN/sendMessage"
    assert payload["chat_id"] == "555"
    assert payload["parse_mode"] == "HTML"
    text = payload["text"]
    assert "Test &amp; &lt;Car&gt;" in text
    assert "S &amp; &lt;filtr&gt;" in text
    assert "6 900" in text
    assert "https://www.otomoto.pl/osobowe/oferta/x.html" in text


def test_send_listing_price_with_thousands_separator():
    session = RecordingSession({"ok": True})
    listing = Listing(search="S", title="Test Car", price=10500, tracking_url="u")
    send_listing("TOKEN", "1", listing, "u", session=session)
    assert "10 500" in session.post_calls[0][1]["text"]


def test_fetch_chat_id_returns_latest_conversation():
    payload = {
        "result": [
            {"message": {"chat": {"id": 111}}},
            {"message": {"chat": {"id": 222}}},
            {"channel_post": {"chat": {"id": 333}}},
        ]
    }
    session = RecordingSession(payload)
    assert fetch_chat_id("TOKEN", session=session) == "333"


def test_fetch_chat_id_empty_returns_none():
    session = RecordingSession({"result": []})
    assert fetch_chat_id("TOKEN", session=session) is None
