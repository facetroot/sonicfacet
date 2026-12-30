from sonicfacet.identity.normalization import normalize_name


def test_normalize_name_case_and_whitespace() -> None:
    assert normalize_name("  Fixture   Artist ") == "fixture artist"
    assert normalize_name("BANDA Uó") == normalize_name("Banda UÓ")


def test_normalize_name_unicode_compatibility() -> None:
    assert normalize_name("ＴＯＰＡＺ") == "topaz"
