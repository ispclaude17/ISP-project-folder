"""Only the listed websites may call the functions from a browser."""

from checker.intake.cors import allowed_origin

CUSTOMER, OPERATOR = "https://customer.example.app", "https://operator.example.app"


def test_a_listed_site_is_echoed_back_and_an_unlisted_one_gets_nothing() -> None:
    allowed = f"{CUSTOMER}, {OPERATOR}/"

    assert allowed_origin(CUSTOMER, allowed) == CUSTOMER and allowed_origin(OPERATOR, allowed) == OPERATOR
    assert allowed_origin("https://evil.example", allowed) is None


def test_no_setting_or_no_origin_header_means_no_cors_and_never_a_wildcard() -> None:
    assert allowed_origin(CUSTOMER, None) is None and allowed_origin(CUSTOMER, "") is None and allowed_origin(None, CUSTOMER) is None
    assert allowed_origin(CUSTOMER, "*") is None


def test_a_site_that_only_starts_the_same_way_is_not_allowed() -> None:
    assert allowed_origin("https://customer.example.app.evil.example", CUSTOMER) is None and allowed_origin("http://customer.example.app", CUSTOMER) is None
