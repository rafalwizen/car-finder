"""Tests for the tracking-link resolver, with a fake HTTP session (no network)."""

import requests

from car_finder.resolver import resolve


class FakeResponse:
    def __init__(self, url: str):
        self.url = url


class FakeSession:
    """Every GET lands on the same final URL."""
    def __init__(self, final_url: str):
        self._final_url = final_url

    def get(self, url: str, **kwargs):
        return FakeResponse(self._final_url)


class ExplodingSession:
    """Every GET raises a network error."""
    def get(self, url: str, **kwargs):
        raise requests.RequestException("boom")


LISTING_URL = "https://www.otomoto.pl/osobowe/oferta/toyota-yaris-1-0-cool-CR5D3D9A-1234567.html"


def test_resolves_listing_url_and_extracts_id():
    resolved = resolve("https://clicks.updates.otomoto.pl/f/a/tracking", session=FakeSession(LISTING_URL))
    assert resolved is not None
    assert resolved.listing_id == "1234567"
    assert resolved.canonical_url == LISTING_URL


def test_tracking_query_params_are_stripped():
    noisy = LISTING_URL + "?lid=abc&utm_source=braze&utm_medium=email"
    resolved = resolve("https://clicks.updates.otomoto.pl/f/a/tracking", session=FakeSession(noisy))
    assert resolved is not None
    assert resolved.canonical_url == LISTING_URL


def test_slug_without_trailing_digits_uses_whole_slug():
    url = "https://www.otomoto.pl/ciezarowe/oferta/some-slug-name.html"
    resolved = resolve("https://clicks.updates.otomoto.pl/f/a/tracking", session=FakeSession(url))
    assert resolved is not None
    assert resolved.listing_id == "some-slug-name"


def test_search_page_url_returns_none():
    url = "https://www.otomoto.pl/osobowe/toyota/yaris/"
    assert resolve("https://clicks.updates.otomoto.pl/f/a/tracking", session=FakeSession(url)) is None


def test_non_otomoto_url_returns_none():
    url = "https://example.com/oferta/something.html"
    assert resolve("https://clicks.updates.otomoto.pl/f/a/tracking", session=FakeSession(url)) is None


def test_network_error_returns_none():
    assert resolve("https://clicks.updates.otomoto.pl/f/a/tracking", session=ExplodingSession()) is None
