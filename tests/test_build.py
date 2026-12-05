"""Where src.build takes a wine's food pairings from."""

from src.build import food_pairings


def test_pairings_come_from_the_product_page_when_it_was_read():
    product = {"tasteSymbols": []}
    detail = {"tasteSymbolsList": ["Fisk", "Skaldjur"]}
    assert food_pairings(product, detail) == ["Fisk", "Skaldjur"]


def test_the_page_saying_none_outranks_an_older_catalog_value():
    # The page is fetched per wine and is what Systembolaget shows today.
    product = {"tasteSymbols": ["Fisk"]}
    assert food_pairings(product, {"tasteSymbolsList": None}) == []
    assert food_pairings(product, {"tasteSymbolsList": []}) == []


def test_a_record_cached_before_the_field_was_kept_falls_back_to_the_catalog():
    assert food_pairings({"tasteSymbols": ["Lamm"]}, {"ingredients": "x"}) == ["Lamm"]
    assert food_pairings({"tasteSymbols": []}, {}) == []
    assert food_pairings({}, {}) == []
