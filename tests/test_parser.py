"""Tests for the Otomoto notification email parser, using synthetic fixtures."""

from pathlib import Path

from car_finder.parser import parse_mail

FIXTURES = Path(__file__).parent / "fixtures"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_sample_mail_two_listings():
    listings = parse_mail(read_fixture("sample_mail.txt"))
    assert len(listings) == 2
    assert all(l.search == "Osobowe, Test, Make, Model, I (2000-2005)" for l in listings)
    assert listings[0].title == "Test Make Model"
    assert listings[0].price == 10500
    assert listings[1].title == "Test Make Model 1.0 Test Trim"
    assert listings[1].price == 6900


def test_listing_urls_are_tracking_links():
    for listing in parse_mail(read_fixture("sample_mail.txt")):
        assert listing.tracking_url.startswith("https://clicks.updates.otomoto.pl/")
        # The trailing footnote (" 1") must not leak into the URL.
        assert " 1" not in listing.tracking_url


def test_single_listing_mail():
    listings = parse_mail(read_fixture("single_listing_mail.txt"))
    assert len(listings) == 1
    assert listings[0].title == "Test Make Model 1.0 Test Trim"
    assert listings[0].price == 6900


def test_multi_search_mail_splits_by_search():
    listings = parse_mail(read_fixture("multi_search_mail.txt"))
    assert len(listings) == 2
    searches = {listing.search for listing in listings}
    assert searches == {
        "Osobowe, Test, Second, Model, III (2014-2020)",
        "Osobowe, Test, Make, Model, I (2000-2005)",
    }


def test_price_links_and_unsubscribe_links_are_not_listings():
    # "Zobacz ogłoszenie" / "Zobacz wszystkie" / unsubscribe links carry no price.
    for name in ("sample_mail.txt", "single_listing_mail.txt", "multi_search_mail.txt"):
        for listing in parse_mail(read_fixture(name)):
            assert "Zobacz" not in listing.title
            assert "ogłoszeni" not in listing.title
            assert "wyszukiwani" not in listing.title


def test_non_otomoto_text_returns_empty_list():
    assert parse_mail("Cześć, co słychać?") == []
    assert parse_mail("") == []
