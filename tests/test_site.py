"""The arithmetic behind the coverage page and the substance pages.

These are the figures the site publishes about itself, and the ones most
likely to be quoted by someone else. What is tested here is mostly that the
rows add up: a breakdown that silently drops a group still renders, still
looks plausible, and is wrong in the direction that flatters the shelf.
"""

from __future__ import annotations

import fnmatch
import json
import re

import pytest

from src.site import (
    HASHED_ASSETS,
    STABLE_FILES,
    hashed_name,
    headers_file,
    CHART,
    ONLY_ONE_WINES,
    SUBSTANCE_EXAMPLES,
    sole_declarations,
    FIXED_RANGE,
    LIST_CATEGORIES,
    check_vocabulary,
    count,
    ROOT,
    TEMPLATE_DIR,
    importer_rows,
    findability,
    breakdown,
    covered_stats,
    pct,
    substance_pages,
    vintage_chart,
    vintage_rows,
)


def wine(**overrides: object) -> dict:
    """One wine, declaring nothing, with everything the site reads present."""
    base = {
        "name": "Test",
        "product_number": "1234501",
        "declaration_status": "not_declared",
        "parse_status": "complete",
        "vintage": None,
        "country": "Italien",
        "category": "Rött vin",
        "additives": [],
        "gases": [],
        "base_ingredients": [],
    }
    base.update(overrides)
    return base


def declaring(**overrides: object) -> dict:
    return wine(declaration_status="declared", **overrides)


# --- vintage_rows ------------------------------------------------------------

def test_vintage_rows_account_for_every_wine() -> None:
    """No wine may fall out of the table between the corpus and the page."""
    wines = (
        [declaring(vintage=2024) for _ in range(45)]
        + [wine(vintage=2023) for _ in range(41)]
        # Two thin years, below the minimum, that must be aggregated not dropped.
        + [wine(vintage=2019) for _ in range(5)]
        + [declaring(vintage=2018) for _ in range(3)]
        + [wine(vintage=None) for _ in range(12)]
    )
    rows = vintage_rows(wines)

    assert sum(row["wines"] for row in rows) == len(wines)
    assert sum(row["declared"] for row in rows) == 48

    kinds = [row["kind"] for row in rows]
    assert kinds == ["year", "year", "aggregated", "undated"]
    # The eight wines from the two thin years, counted once, named never.
    assert rows[2]["wines"] == 8
    assert rows[2]["declared"] == 3
    assert rows[3]["wines"] == 12


def test_thin_covered_years_are_not_aggregated_with_the_old_ones() -> None:
    """The covered rows must sum to the headline figure above the table.

    A vintage newer than the corpus is always thin — nine 2026 bottles in a
    catalogue that has not turned over yet — and folding those in with 2011
    both understates the covered rows and files certainly-covered wines under
    a heading that says the opposite.
    """
    wines = (
        [declaring(vintage=2024) for _ in range(50)]
        + [declaring(vintage=2026) for _ in range(9)]
        + [wine(vintage=2011) for _ in range(4)]
    )
    rows = vintage_rows(wines)

    covered = [row for row in rows if row["covered"]]
    assert sum(row["wines"] for row in covered) == 59
    assert sum(row["declared"] for row in covered) == 59

    kinds = [row["kind"] for row in rows]
    assert kinds == ["year", "aggregated_covered", "aggregated"]
    assert rows[1]["wines"] == 9
    assert rows[2]["covered"] is False


def test_vintage_rows_mark_only_the_certainly_covered() -> None:
    wines = (
        [declaring(vintage=2024) for _ in range(40)]
        + [declaring(vintage=2023) for _ in range(40)]
    )
    covered = {row["value"]: row["covered"] for row in vintage_rows(wines)}

    assert covered["2024"] is True
    # 2023 wines may well be covered — the requirement turns on production
    # date, not vintage — but the dataset cannot show it, so the page does not
    # claim it either way.
    assert covered["2023"] is False


def test_undated_wines_are_never_marked_covered() -> None:
    rows = vintage_rows([wine(vintage=None) for _ in range(50)])

    assert rows[0]["kind"] == "undated"
    assert rows[0]["covered"] is False


# --- breakdown ---------------------------------------------------------------

def test_breakdown_aggregates_thin_groups_rather_than_dropping_them() -> None:
    wines = (
        [declaring(country="Italien") for _ in range(50)]
        + [wine(country="Georgien") for _ in range(3)]
        + [declaring(country="Libanon") for _ in range(2)]
    )
    rows = breakdown(wines, "country")

    assert sum(row["wines"] for row in rows) == 55
    assert [row["value"] for row in rows] == ["Italien", None]
    assert rows[-1]["kind"] == "aggregated"
    assert rows[-1]["wines"] == 5
    assert rows[-1]["declared"] == 2


def test_breakdown_share_is_declared_over_group() -> None:
    wines = (
        [declaring(category="Vitt vin") for _ in range(30)]
        + [wine(category="Vitt vin") for _ in range(70)]
    )
    rows = breakdown(wines, "category")

    assert rows[0]["share"] == 30.0


def test_breakdown_keeps_a_blank_field_apart_from_a_thin_sample() -> None:
    """Two different facts, two different rows.

    "Too few to publish a percentage" and "Systembolaget left the field empty"
    would otherwise share one row under a caption that describes only the
    first — the conflation the filter already avoids for grape and pairing.
    """
    wines = (
        [declaring(country="Italien") for _ in range(50)]
        + [wine(country="Georgien") for _ in range(3)]
        + [declaring(country="") for _ in range(80)]
    )
    rows = breakdown(wines, "country")

    assert [row["kind"] for row in rows] == ["value", "aggregated", "blank"]
    assert rows[1]["wines"] == 3
    assert rows[2]["wines"] == 80
    assert sum(row["wines"] for row in rows) == 133


# --- covered_stats -----------------------------------------------------------

def test_covered_stats_splits_the_shelf_without_losing_a_bottle() -> None:
    wines = (
        [declaring(vintage=2025) for _ in range(10)]
        + [wine(vintage=2024) for _ in range(10)]
        + [wine(vintage=2022) for _ in range(6)]
        + [wine(vintage=None) for _ in range(4)]
    )
    stats = covered_stats(wines)

    assert stats["wines"] == 20
    assert stats["declared"] == 10
    assert stats["share"] == 50.0
    assert stats["undated"] == 4
    assert stats["older"] == 6
    assert stats["outside"] == 10
    assert stats["wines"] + stats["outside"] == len(wines)


def test_covered_stats_survives_a_non_numeric_vintage() -> None:
    """Vintage comes from supplier-entered text and is not always a year."""
    stats = covered_stats([wine(vintage="NV"), declaring(vintage=2024)])

    assert stats["wines"] == 1
    assert stats["older"] == 1


# --- substance_pages ---------------------------------------------------------

SULFITES = {"id": "sulfites", "name": {"sv": "Sulfiter", "en": "Sulfites"}}
CO2 = {"id": "carbon_dioxide", "name": {"sv": "Koldioxid", "en": "Carbon dioxide"}}


def test_substance_pages_count_declaring_wines() -> None:
    wines = [declaring(name=f"W{i}", additives=[SULFITES]) for i in range(3)]
    pages = {p["id"]: p for p in substance_pages(wines)[0]}

    assert pages["sulfites"]["count"] == 3
    assert pages["sulfites"]["bucket"] == "additive"
    # The dictionary is what a substance *is*, so the E-number and the
    # misspellings come from there rather than from the parsed wine.
    assert pages["sulfites"]["e_number"] == "E220-E228"
    assert "sulfiter" in pages["sulfites"]["aliases"]


def test_substance_pages_cover_gases_and_raw_materials() -> None:
    """A reader who saw the word on a label is owed a page either way."""
    pages = {p["id"]: p for p in substance_pages([declaring(gases=[CO2])])[0]}

    assert pages["carbon_dioxide"]["bucket"] == "gas"


def test_substance_pages_report_an_id_the_dictionary_does_not_define() -> None:
    """Better a missing page than an invented description of a substance.

    The id is returned rather than dropped, because the index page publishes
    how many substances it covers and that sentence is wrong if the ones
    without an entry are forgotten.
    """
    ghost = {"id": "e999", "name": {"sv": "E999", "en": "E999"}}
    pages, undefined = substance_pages([declaring(additives=[ghost])])

    assert pages == []
    assert undefined == ["e999"]


def test_substance_examples_are_alphabetical_not_ranked() -> None:
    wines = [
        declaring(name="Zinfandel", additives=[SULFITES]),
        declaring(name="Amarone", additives=[SULFITES]),
    ]
    page = substance_pages(wines)[0][0]

    assert [w["name"] for w in page["examples"]] == ["Amarone", "Zinfandel"]


def test_substance_pages_count_the_partly_read_declarations() -> None:
    """A substance can rest entirely on a declaration we could not finish.

    Two do in the live corpus (carmine, anthocyanins), and a page that listed
    that wine unmarked would present it as settled.
    """
    wines = [
        declaring(name="Read in full", additives=[SULFITES]),
        declaring(name="Unread tail", parse_status="partial", additives=[SULFITES]),
    ]
    page = substance_pages(wines)[0][0]

    assert page["count"] == 2
    assert page["partial_count"] == 1


def test_a_substance_carried_only_by_a_partial_declaration_says_so() -> None:
    wines = [declaring(name="Only one", parse_status="partial", additives=[SULFITES])]
    page = substance_pages(wines)[0][0]

    assert page["count"] == page["partial_count"] == 1


# --- pct ---------------------------------------------------------------------

def test_pct_uses_the_typography_of_the_language() -> None:
    """Two conventions that differ in both places, and the sign belongs to the
    filter. Thirteen templates used to append a Swedish space themselves,
    which is how English pages came to read "19.3 %"."""
    assert pct(19.34, "sv") == "19,3\u00a0%"
    assert pct(19.34, "en") == "19.3%"
    # Non-breaking: a percentage that wraps between number and sign has
    # stopped being one value.
    assert "\u00a0" in pct(5.0, "sv") and " " not in pct(5.0, "sv")


# --- findability -------------------------------------------------------------

def stocked(count: int | None, **overrides: object) -> dict:
    return wine(store_count=count, fetched_at="2026-08-02T03:14:00Z", **overrides)


def test_findability_words_scale_with_the_count() -> None:
    assert findability(stocked(187))["key"] == "shelves_many"
    assert findability(stocked(1))["key"] == "shelves_one"
    # Zero is the common case, not a missing value: 9 161 wines are in no
    # store at all, and the median order-only wine is one of them.
    assert findability(stocked(0))["key"] == "shelves_none"


def test_findability_is_silent_when_the_field_was_never_fetched() -> None:
    """A blank is not zero stores. Saying "no shelf" from a null would be a
    claim about the shelf drawn from our own missing data."""
    assert findability(stocked(None))["key"] is None


def test_findability_keeps_stock_apart_from_the_store_count() -> None:
    """Two facts of different ages. A wine can be shelved widely and still be
    out of stock today, so the page never folds one into the other."""
    out = findability(stocked(187, out_of_stock=True))

    assert out["key"] == "shelves_many"
    assert out["count"] == 187
    assert out["out"] is True


def test_findability_carries_the_date_the_count_was_read() -> None:
    """Nothing about stock is stated without its timestamp."""
    assert findability(stocked(42))["as_of"] == "2026-08-02"


def test_no_order_promise_over_a_sold_out_bottle() -> None:
    """"A wait, not a dead end" is false once the wine is gone."""
    assert findability(stocked(0, out_of_stock=True))["can_order"] is False
    assert findability(stocked(0))["can_order"] is True
    # Temporarily out is a different flag: it comes back, so the promise holds.
    assert findability(stocked(1, temporarily_out_of_stock=True))["can_order"] is True


def test_no_order_promise_where_the_wine_is_already_on_shelves() -> None:
    """452 stores do not need to be told the bottle can be ordered."""
    assert findability(stocked(452))["can_order"] is False


# --- importer_rows -----------------------------------------------------------

def supplied(name: str, vintage: int | None, declared: bool) -> dict:
    return wine(
        name=f"{name} {vintage}",
        supplier=name,
        vintage=vintage,
        declaration_status="declared" if declared else "not_declared",
    )


def test_importers_are_ranked_only_over_the_covered_vintages() -> None:
    """The whole design of the table is in this qualifier.

    An importer whose covered stock declares on 40 bottles of 40 must not be
    marked down for older stock the requirement never reached.
    """
    wines = (
        [supplied("Lidby", 2024, True) for _ in range(40)]
        + [supplied("Lidby", 2019, False) for _ in range(400)]
    )
    row = importer_rows(wines)["named"][0]

    assert row["wines"] == 40
    assert row["share"] == 100.0
    # The raw figure is carried, so the page can show it labelled — but it is
    # never what the rows are sorted on.
    assert round(row["all_share"], 1) == 9.1


def test_importers_below_the_threshold_are_counted_but_never_named() -> None:
    wines = (
        [supplied("Big", 2024, True) for _ in range(40)]
        + [supplied("Small", 2024, True) for _ in range(5)]
        + [supplied("Tiny", 2024, False) for _ in range(3)]
    )
    rows = importer_rows(wines)

    assert [r["name"] for r in rows["named"]] == ["Big"]
    assert rows["thin"]["wines"] == 8
    assert rows["thin"]["declared"] == 5
    assert rows["thin"]["suppliers"] == 2


def test_the_ranking_is_by_the_corrected_share_not_the_raw_one() -> None:
    """Published raw, the table would accuse the best importer of being worst.

    Lidby declares on every covered bottle and carries a deep back catalogue;
    Tryffel declares on few and has almost no old stock. Sorting on all
    vintages inverts them.
    """
    wines = (
        [supplied("Lidby", 2024, True) for _ in range(40)]
        + [supplied("Lidby", 2019, False) for _ in range(300)]
        + [supplied("Tryffel", 2024, True) for _ in range(10)]
        + [supplied("Tryffel", 2024, False) for _ in range(30)]
    )
    named = importer_rows(wines)["named"]

    assert [r["name"] for r in named] == ["Lidby", "Tryffel"]
    assert named[0]["all_share"] < named[1]["all_share"]


def test_every_named_row_carries_its_own_wines() -> None:
    """A row that cannot be checked bottle by bottle may not be published."""
    wines = [supplied("Big", 2024, i % 2 == 0) for i in range(40)]
    row = importer_rows(wines)["named"][0]

    assert len(row["qualifying"]) == row["wines"]
    assert row["slug"] == "big"


def test_a_wine_with_no_supplier_is_left_out_entirely() -> None:
    """Better absent than gathered into a row that names nobody in particular."""
    rows = importer_rows([wine(supplier="", vintage=2024) for _ in range(50)])

    assert rows["named"] == []
    assert rows["thin"]["wines"] == 0


def test_every_named_row_keeps_its_correction_route() -> None:
    """What the old REPO_PUBLIC gate was protecting, now that the table ships.

    docs/site-plan.md, "Naming importers": a compliance statistic about a real
    company is only publishable while it is corrigible. The gate could be
    retired once the repository went public (2026-08-29), but the sentence it
    was guarding cannot — a translation that quietly drops {link} or {n} would
    leave 19 named companies with no stated way to answer back.
    """
    strings = json.loads((TEMPLATE_DIR / "strings.json").read_text("utf-8"))

    for lang in ("sv", "en"):
        sentence = strings[lang]["importer_correction"]
        assert "{link}" in sentence, f"{lang}: no route to report an error"
        assert "{n}" in sentence, f"{lang}: no stated turnaround"
        assert strings[lang]["importer_issues"], f"{lang}: the link has no text"


# --- theme -------------------------------------------------------------------

def test_the_theme_follows_the_system_unless_the_reader_overrides_it() -> None:
    """Three states, and the cascade is what makes the third one work.

    The OS decides by default; an explicit choice wins in both directions. The
    `:not([data-theme="light"])` guard is the whole mechanism — without it a
    reader on a dark OS who asks for light gets dark anyway, and nothing else
    in the file would look wrong.
    """
    css = (TEMPLATE_DIR / "site.css").read_text(encoding="utf-8")

    assert ':root {' in css
    assert '@media (prefers-color-scheme: dark) {' in css
    assert ':root:not([data-theme="light"]) {' in css
    assert ':root[data-theme="dark"] {' in css

    # An explicit dark choice has to be declared after the media block, or a
    # reader on a light OS asking for dark loses to the base palette.
    assert css.index('@media (prefers-color-scheme: dark)') < css.index(':root[data-theme="dark"]')


def test_no_hard_coded_theme_colour_survives_in_the_stylesheet() -> None:
    """Every colour is a variable, or half the page stays light in dark mode.

    Four did not, and each was invisible until the theme was switched: two
    inputs and the block that quotes a supplier's own declaration.
    """
    css = (TEMPLATE_DIR / "site.css").read_text(encoding="utf-8")
    palette = {
        "--ink", "--muted", "--line", "--paper", "--accent", "--field",
        # The header slab carries its own four: it is dark in both themes, so
        # what reads against it is not what reads against the page.
        "--wine-slab", "--wine-hoist", "--on-wine", "--on-wine-lift",
    }
    # A hex literal, not an id selector: `#filters` is a selector and fine.
    hex_colour = re.compile(r"#[0-9a-fA-F]{3,8}\b")

    for line in css.splitlines():
        body = line.split("/*")[0]
        if any(f"{name}:" in body for name in palette):
            continue
        found = hex_colour.findall(body)
        assert not found, f"hard-coded colour outside the palette: {line.strip()}"


# --- the icon ----------------------------------------------------------------

def test_the_icon_ink_matches_the_stylesheet_accent() -> None:
    """One mark, one palette. The icon is drawn by a separate script, so the
    two can drift silently — a wine glass in last season's red on a tab strip
    is the kind of thing nobody notices for months."""
    css = (TEMPLATE_DIR / "site.css").read_text(encoding="utf-8")
    icon = (ROOT / "tools" / "make_icons.py").read_text(encoding="utf-8")

    accents = {m.lower() for m in re.findall(r"--accent:\s*#([0-9a-fA-F]{6})", css)}
    inks = {
        "".join(f"{int(part, 16):02x}" for part in parts)
        for parts in re.findall(
            r"INK_(?:LIGHT|DARK) = \(0x([0-9A-Fa-f]{2}), 0x([0-9A-Fa-f]{2}), 0x([0-9A-Fa-f]{2})\)",
            icon,
        )
    }

    assert inks, "could not read the icon inks"
    assert inks == accents, f"icon {sorted(inks)} vs stylesheet {sorted(accents)}"


def test_the_favicon_is_the_header_glass_and_not_a_copy_of_it() -> None:
    """The mark in the tab has to be the same drawing as the one in the page.

    Replaces an older test that checked the five rectangles landed on whole
    pixels at 16 px. That guarantee is deliberately gone: the mark is curves
    now, decided 2026-08-24, and a curve at tab size is antialiased. What
    replaced it is exactness — the favicon is one window onto the header
    glass, `viewBox="0.5 3.4 27 27"` turned -18 degrees, so the two can never
    drift. This test is what makes that claim checkable: hand-edit either SVG,
    or change a curve without re-running the tool, and it fails.
    """
    import tools.make_icons as icons

    for name in ("favicon.svg", "safari-pinned-tab.svg"):
        committed = (ROOT / "templates" / "icons" / name).read_text(encoding="utf-8")
        drawn = icons.svg(themed=(name == "favicon.svg"))
        assert committed == drawn, f"{name} is not what make_icons.py draws"

        paths = re.findall(r'<path d="([^"]+)"', committed)
        assert paths == list(icons.GLASS), f"{name} carries a different glass"

    # The README's tile is the same window again, on paper.
    assert icons.README_ICON.read_text(encoding="utf-8") == icons.readme_icon(), \
        "docs/icon.svg is not what make_icons.py draws"

    # The raster set has to exist for the tags in base.html to resolve. Sizes
    # are a floor, not a fingerprint: a truncated or empty file is the failure
    # worth catching, not a byte count that changes with zlib.
    for name, floor in (
        ("favicon-32.png", 200),
        ("apple-touch-icon.png", 800),
        ("favicon.ico", 400),
        ("opengraph.png", 2000),
    ):
        blob = (ROOT / "templates" / "icons" / name).read_bytes()
        assert len(blob) > floor, f"{name} looks truncated"


def test_the_header_draws_the_same_glass_the_favicon_is_cut_from() -> None:
    """One mark, two places, and neither may be edited alone.

    tools/make_icons.py cuts the favicon out of these four paths; base.html
    draws them in the header. If they were separate copies the first careless
    edit would leave the tab showing a glass the page no longer draws — which
    is the whole reason the favicon was rebuilt in the first place.
    """
    import tools.make_icons as icons

    header = (TEMPLATE_DIR / "base.html").read_text(encoding="utf-8")
    block = header[header.index('class="hoist-glass"'):header.index("</svg>", header.index('class="hoist-glass"'))]
    drawn = re.findall(r'<path d="([^"]+)"', block)

    assert drawn, "the header has no glass"
    assert drawn == list(icons.GLASS), "header glass and favicon geometry differ"


def test_the_glass_tips_on_visible_focus_and_not_on_a_tap() -> None:
    """A tap on the theme switch used to leave the glass tipped.

    It is the one control in the header that does not navigate, so with
    `:focus-within` the focus stayed on the button after the tap and the glass
    stayed leaning until the reader touched something else. The links never
    showed the fault, because the page they load arrives upright.
    `:focus-visible` is the same promise to a keyboard and no promise at all to
    a fingertip, which is what was wanted.
    """
    css = (TEMPLATE_DIR / "site.css").read_text(encoding="utf-8")
    tip = css[css.index(".hoist-glass {"):css.index("transform: rotate(-7deg)")]
    # The comment above the rule names the selector it replaced.
    tip = re.sub(r"/\*.*?\*/", "", tip, flags=re.S)

    assert "header:has(:focus-visible) .hoist-glass" in tip
    assert ":focus-within" not in tip, "a tap will leave the glass tipped"


def test_the_phone_breakpoint_is_the_same_number_in_the_css_and_the_script() -> None:
    """The stylesheet lays the header out; the script decides where it docks.

    Below the breakpoint the header is static, so the docking observer is
    disconnected — two files holding the same number. Move one and the other
    keeps observing a header that cannot stick, which reads as the docking
    latching on and never letting go. The script's bound is one pixel above
    the stylesheet's, since one is min-width and the other max-width.
    """
    css = (TEMPLATE_DIR / "site.css").read_text(encoding="utf-8")
    script = (TEMPLATE_DIR / "base.html").read_text(encoding="utf-8")

    phone = css.index("position: static")
    query = css.rindex("@media (max-width: ", 0, phone)
    lays_out = float(re.match(r"@media \(max-width: ([\d.]+)rem\)", css[query:]).group(1))
    docks = float(
        re.search(r'matchMedia\("\(min-width: ([\d.]+)rem\)"\)', script).group(1)
    )

    assert docks == lays_out + 1 / 16, (
        f"the phone layout ends at {lays_out}rem but docking starts at {docks}rem"
    )


def test_the_navigation_says_which_of_the_four_you_are_standing_on() -> None:
    """Four links and, until now, nothing marking the current one.

    A class would be enough to draw the underline; aria-current is what carries
    the same fact to a reader who cannot see it.
    """
    header = (TEMPLATE_DIR / "base.html").read_text(encoding="utf-8")
    for section in ("find", "substances", "coverage", "method"):
        assert f'section == "{section}"' in header, f"nothing marks {section}"
    assert header.count('aria-current="page"') == 4


def test_every_page_carries_a_canonical_and_the_pair_points_both_ways() -> None:
    """Nothing else on the page says /tackning and /en/coverage are the same
    page. Wine pages are the exception on purpose: built in Swedish only, so
    they get a canonical and no alternates rather than a promise of an English
    page that was never written."""
    from src.site import ORIGIN, page_urls

    sv = page_urls("sv", "/tackning/", "/en/coverage/")
    en = page_urls("en", "/tackning/", "/en/coverage/")
    assert sv["canonical"] == f"{ORIGIN}/tackning/"
    assert en["canonical"] == f"{ORIGIN}/en/coverage/"
    assert sv["alternates"] == en["alternates"], "the pair must agree from both sides"
    assert [a["lang"] for a in sv["alternates"]] == ["sv", "en", "x-default"]
    assert sv["alternates"][2]["href"] == f"{ORIGIN}/tackning/", "x-default is Swedish"

    wine = page_urls("sv", "/vin/12345-nagot/", None)
    assert wine["canonical"] == f"{ORIGIN}/vin/12345-nagot/"
    assert wine["alternates"] == [], "a Swedish-only page claims no translation"


# --- the vintage figure ------------------------------------------------------

def test_only_real_years_get_a_bar() -> None:
    """The aggregated and undated rows have no place on a time axis.

    2 844 wines carry no vintage. Plotting them anywhere would invent a year
    for them; leaving them out silently would let the figure pass for the whole
    shelf, which is what the caption exists to deny.
    """
    wines = (
        [supplied("A", 2024, True) for _ in range(50)]
        + [supplied("A", 2023, False) for _ in range(50)]
        + [supplied("A", 2011, True) for _ in range(3)]     # thin -> aggregated
        + [wine(supplier="A", vintage=None) for _ in range(80)]  # undated
    )
    chart = vintage_chart(vintage_rows(wines))

    assert [b["year"] for b in chart["bars"]] == ["2023", "2024"]


def test_bars_run_chronologically() -> None:
    """Left to right in time. vintage_rows() returns newest first for the
    table, and a figure that inherited that order would read backwards."""
    wines = (
        [supplied("A", year, True) for year in (2022, 2023, 2024) for _ in range(45)]
    )
    chart = vintage_chart(vintage_rows(wines))

    years = [b["year"] for b in chart["bars"]]
    assert years == sorted(years)
    assert [b["x"] for b in chart["bars"]] == sorted(b["x"] for b in chart["bars"])


def test_a_vintage_declaring_nothing_gets_no_stub() -> None:
    """Zero is drawn as zero. A minimum visible height would put a bar under a
    year that declares on nothing, which is a small lie in the one place the
    figure is most stark — the hit area is what makes it readable instead."""
    wines = (
        [supplied("A", 2024, True) for _ in range(45)]
        + [supplied("A", 2023, False) for _ in range(45)]
    )
    chart = vintage_chart(vintage_rows(wines))
    empty = next(b for b in chart["bars"] if b["year"] == "2023")

    assert empty["height"] == 0
    assert empty["hit_width"] > 0, "a zero bar still needs somewhere to point"


def test_the_requirement_boundary_sits_at_the_first_covered_vintage() -> None:
    wines = [supplied("A", year, True) for year in (2023, 2024) for _ in range(45)]
    chart = vintage_chart(vintage_rows(wines))
    first_covered = next(b for b in chart["bars"] if b["covered"])

    assert chart["boundary"] == first_covered["x"] - CHART["gap"] / 2


def test_the_figure_carries_no_second_encoding_of_its_own_values() -> None:
    """One series, one colour. Shading each bar by its own height would
    double-encode the value and rank the vintages against each other, which is
    the reading *What the site must never say* forbids.
    """
    template = (TEMPLATE_DIR / "coverage.html").read_text(encoding="utf-8")
    figure = template[template.index('<figure class="chart"'):template.index("</figure>")]

    assert 'class="bar"' in figure
    # No per-bar class, style or fill that could vary with the datum.
    assert "fill=" not in figure
    assert "style=" not in figure
    assert "{{ b.share }}" not in figure.replace("b.share|pct(lang)", "")


def test_the_figure_is_not_the_only_place_a_value_lives() -> None:
    """Tooltips enhance, never gate. The table below is the accessible twin."""
    template = (TEMPLATE_DIR / "coverage.html").read_text(encoding="utf-8")
    # From the figure onwards, not from the top: the shared breakdown_table
    # macro defines a table of its own further up the file.
    after = template[template.index('<figure class="chart"'):]

    assert '<table class="breakdown">' in after, "the vintage table must follow the figure"
    assert after.index("</figure>") < after.index('<table class="breakdown">')


def test_counts_are_grouped_in_the_language_being_written() -> None:
    """`15124` in running Swedish prose is a typo, not a number."""
    assert count(15124, "sv") == "15 124"
    assert count(15124, "en") == "15,124"
    assert count(44, "sv") == "44"
    assert count(None, "sv") == ""


def test_the_figure_reconciles_against_the_page_it_sits_on() -> None:
    """The caption names what the figure covers and what it leaves out, and
    the two have to add up to the site total — otherwise a reader checking the
    arithmetic comes up short and has no way to know which number is wrong."""
    wines = (
        [supplied("A", 2024, True) for _ in range(50)]
        + [supplied("A", 2023, False) for _ in range(45)]
        + [supplied("A", 2011, True) for _ in range(3)]
        + [wine(supplier="A", vintage=None) for _ in range(80)]
    )
    chart = vintage_chart(vintage_rows(wines))
    rows = vintage_rows(wines)

    aggregated = sum(r["wines"] for r in rows if r["kind"] != "year")
    assert chart["plotted"] + aggregated == len(wines)


def test_the_boundary_note_names_the_year_the_line_is_actually_drawn_at() -> None:
    """COVERED_FROM is the law; the line is drawn at data.

    They are the same year today and will not always be. Once 2024 sells down
    past the threshold it is aggregated away, and a note hard-coded to 2024
    would point at a bar that is not on the chart.
    """
    wines = (
        [wine(vintage=year) for year in (2022, 2023) for _ in range(60)]
        + [declaring(vintage=2024) for _ in range(12)]   # thin, aggregated away
        + [declaring(vintage=year) for year in (2025, 2026) for _ in range(60)]
    )
    chart = vintage_chart(vintage_rows(wines))

    assert "2024" not in [b["year"] for b in chart["bars"]]
    assert chart["boundary_year"] == "2025"
    first_covered = next(b for b in chart["bars"] if b["covered"])
    assert chart["boundary"] == first_covered["x"] - CHART["gap"] / 2


def test_a_new_vintage_needs_no_code_change_to_appear() -> None:
    """The question this was written to answer: next year's releases arrive on
    their own. Nothing enumerates the years, and `covered` is derived from the
    cutoff in law rather than from a list that has to be maintained."""
    wines = [
        declaring(vintage=year)
        for year in range(2023, 2031)
        for _ in range(50)
    ]
    chart = vintage_chart(vintage_rows(wines))

    assert [b["year"] for b in chart["bars"]] == [str(y) for y in range(2023, 2031)]
    assert [b["year"] for b in chart["bars"] if b["covered"]] == \
        [str(y) for y in range(2024, 2031)]


def test_the_axis_keeps_a_real_gap_between_year_labels() -> None:
    """Four digits at the tick size are about 40 units wide, so labels need
    more than 40 units of pitch or they touch. The first threshold was the
    label width itself, which let them collide at 20 bars."""
    for count_of_years in (10, 15, 20, 26, 34):
        chart = vintage_chart(vintage_rows(
            [declaring(vintage=2026 - i) for i in range(count_of_years)
             for _ in range(50)]))
        band = chart["bars"][1]["x"] - chart["bars"][0]["x"]

        assert band * chart["label_step"] >= CHART["label_pitch"], (
            f"{count_of_years} years: labels {band * chart['label_step']:.0f} "
            f"units apart, need {CHART['label_pitch']}"
        )


def test_the_newest_vintage_is_always_labelled() -> None:
    """Thinning used to count from the oldest bar, which dropped the label off
    the most recent vintage whenever the count was even — the one year the
    figure is actually about."""
    for count_of_years in range(8, 32):
        chart = vintage_chart(vintage_rows(
            [declaring(vintage=2026 - i) for i in range(count_of_years)
             for _ in range(50)]))
        last = len(chart["bars"]) - 1

        assert (last - last) % chart["label_step"] == 0, "the newest bar must be labelled"


# --- vocabulary we do not control --------------------------------------------

def test_a_renamed_category_is_noticed() -> None:
    """The two places the site matches Systembolaget's words literally.

    A rename upstream stops the saved lists being built and empties the
    filter's range mode, and both failures look exactly like a slice that
    happens to hold nothing. Hermetic on purpose: it checks the detector, not
    tonight's catalogue, so a crawl cannot turn the suite red.
    """
    healthy = [
        wine(category=category, assortment="Fast sortiment")
        for category in LIST_CATEGORIES
    ]
    assert check_vocabulary(healthy) == []

    renamed = [w | {"category": "Rosé"} if w["category"] == "Rosévin" else w
               for w in healthy]
    assert check_vocabulary(renamed) == ["Rosévin"]

    no_range = [w | {"assortment": "Ordinarie sortiment"} for w in healthy]
    assert FIXED_RANGE in check_vocabulary(no_range)


def test_todays_catalogue_still_uses_the_names_the_site_matches() -> None:
    """Not hermetic, and deliberately so — this one is the canary.

    It reads the live dataset, so it turns red the day Systembolaget renames a
    category. That is the point: the alternative is noticing when someone
    happens to look at a list that has been empty for a month.
    """
    payload = json.loads((ROOT / "data" / "wines.json").read_text(encoding="utf-8"))

    assert check_vocabulary(payload["wines"]) == []


def test_the_range_name_is_the_same_in_python_and_in_the_browser() -> None:
    """`FIXED_RANGE` is matched literally in src/site.py and in hitta.js.

    Two copies of somebody else's word, and the failure mode if they drift is
    that the filter's "today" mode silently matches nothing while the build
    reports itself healthy.
    """
    js = (TEMPLATE_DIR / "hitta.js").read_text(encoding="utf-8")
    declared = re.search(r'var FIXED_RANGE = "([^"]+)"', js)

    assert declared, "hitta.js no longer declares FIXED_RANGE"
    assert declared.group(1) == FIXED_RANGE


def test_the_caption_names_every_wine_it_leaves_out() -> None:
    """Two exclusions with two different reasons, and both are counted.

    Undated wines and vintages too thin to draw are not the same fact, and
    giving only one of them leaves a reader who checks the arithmetic short by
    the other with no way to see which number is wrong.
    """
    wines = (
        [declaring(vintage=2024) for _ in range(50)]
        + [wine(vintage=2023) for _ in range(45)]
        + [declaring(vintage=2011) for _ in range(3)]     # thin year
        + [wine(vintage=None) for _ in range(80)]         # undated
    )
    chart = vintage_chart(vintage_rows(wines))
    stats = covered_stats(wines)

    assert chart["thin_years"] == 3
    assert chart["plotted"] + chart["thin_years"] + stats["undated"] == len(wines)


def test_no_boundary_line_once_every_bar_is_covered() -> None:
    """The rule would sit on the y-axis, under a note about what lies to the
    left of it, with nothing there. Years away, and still a line describing
    nothing."""
    wines = [declaring(vintage=year) for year in (2024, 2025) for _ in range(50)]
    chart = vintage_chart(vintage_rows(wines))

    assert all(b["covered"] for b in chart["bars"])
    assert chart["boundary"] is None


def _css_tokens(nodes, in_function=False):
    """Flatten a stylesheet to tokens, keeping only whitespace that means something.

    Whitespace is dropped where CSS ignores it and kept as one space everywhere
    else — between `0` and `auto`, or in `[open] .x` and `a :hover`, where it
    is a descendant combinator. Which side of the space a character is on
    matters: after `:` it is noise, before `:` it changes the selector. Inside
    a function `+` and `-` keep their spaces, because `calc(1px+2%)` is invalid.
    """
    import tinycss2

    loose_after = {",", ":", ";", ">", "~", "+", "(", "[", "{", "}"}
    loose_before = {",", ";", "!", ">", "~", "+", ")", "]", "{", "}"}
    raw_space = object()  # only this level's own whitespace is filtered below
    out = []
    for node in nodes:
        if node.type == "comment":
            continue
        if node.type == "whitespace":
            out.append(raw_space)
        elif node.type == "function":
            out += [node.lower_name, "("] + _css_tokens(node.arguments, True) + [")"]
        elif node.type in ("() block", "[] block", "{} block"):
            out += [node.type[0]] + _css_tokens(node.content, in_function) + [node.type[1]]
        elif node.type in ("qualified-rule", "at-rule"):
            if node.type == "at-rule":
                out.append("@" + node.lower_at_keyword)
            out += _css_tokens(node.prelude, in_function)
            if node.content is not None:
                out += ["{"] + _css_tokens(tinycss2.parse_component_value_list(
                    tinycss2.serialize(node.content)), in_function) + ["}"]
            else:
                out.append(";")
        else:
            out.append(tinycss2.serialize([node]))
    kept = []
    for i, tok in enumerate(out):
        if tok is raw_space:
            prev = kept[-1] if kept else None
            nxt = next((t for t in out[i + 1:] if t is not raw_space), None)
            if prev in (None, " ") or nxt is None:
                continue
            if in_function and "+" in (prev, nxt):
                pass
            elif prev in loose_after or nxt in loose_before:
                continue
            tok = " "
        if tok == "}" and kept and kept[-1] == ";":
            kept.pop()  # a trailing semicolon before `}` is optional
        kept.append(tok)
    return kept


def test_shipped_css_declares_exactly_what_the_source_does(tmp_path):
    """The build minifies site.css; minifying must never change what it says.

    A minifier that drops a rule, or a meaningful space, still produces a file
    that loads without error and mostly renders — the damage shows up as one
    misaligned table on one page. So the shipped file is compared with the
    source token for token, and the test is checked against a broken copy to
    make sure it can fail.
    """
    import rcssmin
    import tinycss2

    source = (TEMPLATE_DIR / "site.css").read_text(encoding="utf-8")
    shipped = rcssmin.cssmin(source)

    def parse(css):
        rules = tinycss2.parse_stylesheet(css)
        assert not [r for r in rules if r.type == "error"]
        return _css_tokens(rules)

    assert len(shipped) < len(source) * 0.6
    assert "/*" not in shipped
    assert parse(shipped) == parse(source)

    # The comparison must notice a space the minifier should have kept.
    assert parse("a{margin:0auto}") != parse("a { margin: 0 auto; }")
    assert parse("a b{c:d}") != parse("ab{c:d}")
    assert parse("[x] .y{c:d}") != parse("[x].y{c:d}")
    assert parse("a{b:calc(var(--m) + 1rem)}") != parse("a{b:calc(var(--m)+ 1rem)}")


def test_the_templates_every_page_shares_carry_no_build_date() -> None:
    """A date in the shared footer makes every page differ from the previous
    day's build, so the first deploy after each UTC midnight re-uploads all of
    them (issue #24). Pages that must be dated say so in their own text, through
    `importer_measured`; the wine pages print their own fetch date."""
    for name in ("base.html", "wine.html"):
        template = (TEMPLATE_DIR / name).read_text(encoding="utf-8")
        code = re.sub(r"\{#.*?#\}", "", template, flags=re.DOTALL)
        assert "generated" not in code, name


# --- the back-to-top button (issue #15) --------------------------------------
# What these pin are the choices that are easy to undo by accident: it is
# visible only to a reader who can use it, it costs no work per frame, and it
# respects a reader who asked for less motion.


def _template(name: str) -> str:
    return (TEMPLATE_DIR / name).read_text(encoding="utf-8")


def test_the_back_to_top_label_exists_in_both_languages() -> None:
    """Jinja renders a missing string as nothing, which would leave an unlabelled button."""
    strings = json.loads(_template("strings.json"))
    for lang in ("sv", "en"):
        assert strings[lang]["to_top"].strip(), lang


def test_the_back_to_top_button_is_labelled_and_hidden_until_the_script_runs() -> None:
    base = _template("base.html")
    button = re.search(r'<button[^>]*id="to-top"[^>]*>', base)
    assert button, "no #to-top button"
    assert " hidden" in button.group(0), "without scripting it would be a dead button"
    assert 'aria-label="{{ s.to_top }}"' in button.group(0)
    assert 'type="button"' in button.group(0)


def test_the_back_to_top_icon_is_in_the_sprite() -> None:
    base = _template("base.html")
    assert '<symbol id="i-arrow-up"' in base
    assert 'href="#i-arrow-up"' in base


def test_the_back_to_top_button_watches_a_sentinel_and_listens_to_no_scroll() -> None:
    """Same rule as the header slab: no scroll listener, no work per frame."""
    base = re.sub(r"\{#.*?#\}", "", _template("base.html"), flags=re.DOTALL)
    assert 'class="scroll-sentinel"' in base
    assert "IntersectionObserver" in base
    assert not re.search(r"""addEventListener\(\s*["']scroll["']""", base)
    assert "onscroll" not in base


def test_the_back_to_top_script_respects_reduced_motion() -> None:
    base = _template("base.html")
    assert "prefers-reduced-motion" in base.split('id="to-top"', 1)[1]


def test_the_back_to_top_css_keeps_it_out_of_reach_while_it_is_away() -> None:
    css = _template("site.css")
    away = re.search(r"\.to-top \{[^}]*\}", css).group(0)
    # visibility, not just opacity: opacity alone would leave it in the tab order
    # and the accessibility tree.
    assert "visibility: hidden" in away
    assert "position: fixed" in away
    # An author display beats the hidden attribute unless it is said again.
    assert re.search(r"\.to-top\[hidden\]\s*\{\s*display:\s*none", css)
    assert ".to-top:focus-visible" in css
    assert re.search(r"prefers-reduced-motion: reduce\)\s*\{[^}]*\.to-top", css)
    assert re.search(r"@media print\s*\{[^}]*\.to-top", css)


# --- the additives only one wine declares (issue #31) -------------------------


def sub_of(wines: list[dict]) -> list[dict]:
    return substance_pages(wines)[0]


def test_a_substance_declared_by_one_wine_is_listed_and_by_two_is_not() -> None:
    lysozyme = {"id": "lysozyme", "name": {"sv": "Lysozym", "en": "Lysozyme"}}
    wines = [
        declaring(name="Alone", additives=[SULFITES, lysozyme]),
        declaring(name="Other", additives=[SULFITES]),
    ]
    rows = sole_declarations(sub_of(wines), "en")

    assert [r["id"] for r in rows] == ["lysozyme"]
    assert [w["name"] for w in rows[0]["examples"]] == ["Alone"]


def test_only_additives_count_not_gases_or_raw_materials() -> None:
    wines = [declaring(gases=[CO2], base_ingredients=[{"id": "potato"}])]
    assert sole_declarations(sub_of(wines), "sv") == []


def test_a_looser_threshold_takes_in_more_but_never_more_than_a_page_keeps() -> None:
    lysozyme = {"id": "lysozyme"}
    wines = [
        declaring(name="A", additives=[SULFITES, lysozyme]),
        declaring(name="B", additives=[lysozyme]),
    ]
    pages = sub_of(wines)

    assert {r["id"] for r in sole_declarations(pages, "sv")} == {"sulfites"}
    assert {r["id"] for r in sole_declarations(pages, "sv", at_most=2)} == {
        "sulfites", "lysozyme"
    }
    with pytest.raises(ValueError):
        sole_declarations(pages, "sv", at_most=SUBSTANCE_EXAMPLES + 1)


def test_the_list_is_ordered_by_the_substance_name_in_its_language() -> None:
    """By name and by nothing else: a count would make it a leaderboard."""
    wines = [
        declaring(name="W1", additives=[{"id": "lysozyme"}]),
        declaring(name="W2", additives=[{"id": "chitosan"}]),
        declaring(name="W3", additives=[{"id": "carmine"}]),
    ]
    pages = sub_of(wines)
    en = [r["name"]["en"] for r in sole_declarations(pages, "en")]
    sv = [r["name"]["sv"] for r in sole_declarations(pages, "sv")]
    assert en == sorted(en, key=str.casefold)
    assert sv == sorted(sv, key=str.casefold)


def test_a_partly_read_wine_stays_on_the_list_and_is_still_marked() -> None:
    wines = [declaring(name="P", parse_status="partial", additives=[{"id": "lysozyme"}])]
    rows = sole_declarations(sub_of(wines), "sv")

    assert [r["id"] for r in rows] == ["lysozyme"]
    assert rows[0]["partial_count"] == 1


def test_the_default_threshold_is_exactly_one() -> None:
    assert ONLY_ONE_WINES == 1


def test_the_list_page_says_it_in_both_languages_and_in_neutral_words() -> None:
    """The title, the lede and the caveats describe a list. They do not call a
    substance unusual or a wine special, and they say nothing about harm or
    health (docs/site-plan.md, "What the site must never say")."""
    strings = json.loads(_template("strings.json"))
    banned = {
        "sv": ("ovanlig", "speciell", "särskild", "bättre", "sämre", "farlig",
               "skadlig", "hälsa", "nyttig", "exklusiv", "unik", "sällsynt"),
        "en": ("unusual", "special", "rare", "better", "worse", "harmful",
               "dangerous", "health", "healthy", "exclusive", "unique"),
    }
    for lang in ("sv", "en"):
        keys = [k for k in strings[lang] if k.startswith("only_one_")]
        assert {"only_one_url", "only_one_title", "only_one_lede", "only_one_count",
                "only_one_stock", "only_one_caveat_partial",
                "only_one_caveat_nightly", "only_one_caveat_reason"} <= set(keys), lang
        for key in keys:
            text = strings[lang][key].casefold()
            for word in banned[lang]:
                assert word not in text, f"{lang} {key}: {word!r}"


def test_the_list_page_shows_no_bottle_photographs_and_no_count_ordering() -> None:
    """A filtered list of many wines keeps images on the wine page alone
    (docs/legal-notes.md section 2j, condition 8)."""
    template = re.sub(r"\{#.*?#\}", "", _template("only_one.html"), flags=re.DOTALL)
    assert "<img" not in template
    assert "|sort" not in template and "sort(" not in template


def test_every_category_in_the_dictionary_has_a_label_in_both_languages() -> None:
    """The list prints the function of each substance, and a missing label
    renders as nothing rather than as an error."""
    import yaml

    strings = json.loads(_template("strings.json"))
    categories = {
        e["category"] for e in yaml.safe_load(
            (ROOT / "data" / "additives.yaml").read_text(encoding="utf-8")
        ) if e.get("category")
    }
    for lang in ("sv", "en"):
        missing = {c for c in categories if not strings[lang].get("c_" + c)}
        assert not missing, f"{lang}: {missing}"


# --- the general note under Allergens (issue #33) -----------------------------
# Beside the single allergen almost every page lists (sulfites), a paragraph
# about every wine read as a description of that allergen. These pin the
# separation: a label that names the scope, and an order that puts everything
# about this wine above it.


def _allergen_block() -> str:
    wine_html = re.sub(r"\{#.*?#\}", "", _template("wine.html"), flags=re.DOTALL)
    start = wine_html.index('<section class="allergens')
    return wine_html[start:wine_html.index("</section>", start)]


def test_the_general_note_has_a_label_that_names_its_scope_in_both_languages() -> None:
    strings = json.loads(_template("strings.json"))
    for lang in ("sv", "en"):
        assert strings[lang]["general_note_label"].strip(), lang
    assert "alla" in strings["sv"]["general_note_label"].casefold()
    assert "every" in strings["en"]["general_note_label"].casefold()


def test_the_general_note_sits_in_its_own_labelled_group() -> None:
    block = _allergen_block()
    group = re.search(r'<div class="general">(.*?)</div>', block, re.DOTALL)
    assert group, "the general note is not in its own group"
    inside = group.group(1)
    assert "{{ s.general_note_label }}" in inside
    assert "{{ s.absence_is_not_proof }}" in inside
    assert inside.index("general_note_label") < inside.index("absence_is_not_proof")
    # And nowhere else: the old, unlabelled paragraph is gone.
    assert block.count("absence_is_not_proof") == 1


def test_everything_about_this_wine_comes_before_the_general_note() -> None:
    block = _allergen_block()
    general = block.index('class="general"')
    for about_this_wine in ("p class=\"declared\"", "animal_origin_lead",
                            "animal_origin_explain", "vegan_flagged"):
        assert block.index(about_this_wine) < general, about_this_wine


def test_the_general_note_is_set_apart_by_a_solid_rule() -> None:
    """Solid, not dashed: a dashed edge already means "partly read" here."""
    css = _template("site.css")
    rule = re.search(r"\.allergens \.general \{[^}]*\}", css).group(0)
    assert "border-top: 1px solid" in rule
    assert "dashed" not in rule


def test_the_list_page_says_that_some_wines_may_be_sold_out() -> None:
    """It does not filter on stock, unlike the ready-made lists, so it says so."""
    strings = json.loads(_template("strings.json"))
    assert "slut" in strings["sv"]["only_one_stock"]
    assert "sold out" in strings["en"]["only_one_stock"]
    page = re.sub(r"\{#.*?#\}", "", _template("only_one.html"), flags=re.DOTALL)
    assert "{{ s.only_one_stock }}" in page


def test_the_front_page_lists_it_last_among_the_ready_made_lists() -> None:
    """Last in the list chooser, after every generated list, and followed by
    its own stock note: the chooser says its lists hold only orderable wines,
    and this one does not filter on stock."""
    index = re.sub(r"\{#.*?#\}", "", _template("index.html"), flags=re.DOTALL)
    block = index[index.index('<section class="chooser"'):]
    block = block[:block.index("</section>")]
    grid_end = block.index("</fieldset>")
    entry = block.index("{{ s.only_one_url }}")
    assert grid_end < entry, "it must come after the generated lists"
    assert block.count("{{ s.only_one_url }}") == 1
    assert block.index("{{ s.only_one_stock }}") > entry
    strings = json.loads(_template("strings.json"))
    assert "beställa" in strings["sv"]["chooser_note"]
    assert "ordered" in strings["en"]["chooser_note"]


def _render_front(list_grid: list[dict], lang: str = "sv", stats: dict | None = None) -> str:
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from src.site import TEMPLATE_DIR, pct, strings

    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR),
                      autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True)
    env.filters["pct"] = pct
    env.filters["count"] = count
    env.globals["asset"] = lambda name: "/" + name
    return env.get_template("index.html").render(
        s=strings(lang), lang=lang, lang_root="", base="", section="home",
        stats=stats or {"wines": 10, "read": 3, "partial": 1, "silent": 6,
                        "declared_share": 40.0},
        list_grid=list_grid, list_minimum=100, generated="2026-12-05",
        additive_names={}, alternates=[],
        canonical=None, origin="https://example.org",
    )


def test_the_front_page_chooser_is_built_from_the_slices() -> None:
    """One radio and one row per type that has any list, one cell per price
    band in a fixed order, and a band with no list tonight is an empty cell
    rather than a link to a page that was not built."""
    html = _render_front([
        {"label": "Rött vin", "cells": [{"cap": None, "slug": "rott-vin"},
                                        {"cap": 150, "slug": "rott-vin-under-150-kr"},
                                        {"cap": 100, "slug": "rott-vin-under-100-kr"}]},
        {"label": "Rosévin", "cells": [{"cap": None, "slug": "rosevin"},
                                       {"cap": 150, "slug": "rosevin-under-150-kr"},
                                       {"cap": 100, "slug": None}]},
    ])
    chooser = html[html.index('<section class="chooser"'):]
    chooser = chooser[:chooser.index("</section>")]
    assert chooser.count('type="radio"') == 2
    assert chooser.count('<ul class="prices"') == 2
    assert chooser.count('class="price"') == 5
    assert chooser.count('class="price none"') == 1
    assert "/lista/rosevin-under-100-kr/" not in chooser
    assert "Under 150 kr" in chooser
    assert strings_sv()["chooser_none"].replace("{n}", "100") in chooser
    assert "2026-12-05" in chooser and "{d}" not in chooser
    # The header field points at the hint, which sits right under it here.
    assert 'aria-describedby="hint"' in html


def test_the_front_page_coverage_bar_is_sized_by_attributes() -> None:
    """A future Content-Security-Policy should not have to allow inline style,
    so the bar's widths are SVG attributes taken from the build's figures."""
    html = _render_front([])
    shelf = html[html.index('<svg class="shelf"'):]
    shelf = shelf[:shelf.index("</svg>")]
    assert 'viewBox="0 0 10 10"' in shelf and 'width="3"' in shelf
    # The partly read get their own rect at true width, not the silent's.
    assert 'class="part" x="3" y="0" width="1"' in shelf
    assert "style=" not in shelf


def test_the_english_counts_agree_with_their_number() -> None:
    """"25 declares" read as a typo on the English front page. The Swedish
    verb does not inflect, so only English needs two forms."""
    many = _render_front([], "en", {"wines": 100, "read": 40, "partial": 25,
                                    "silent": 35, "declared_share": 65.0})
    table = many[many.index('<table class="counts">'):many.index("</table>")]
    assert "declare, but not all of the text could be read" in table
    assert "declare no ingredients" in table
    assert "declares" not in table
    one = _render_front([], "en", {"wines": 100, "read": 1, "partial": 1,
                                   "silent": 98, "declared_share": 2.0})
    table = one[one.index('<table class="counts">'):one.index("</table>")]
    assert "declares, and all of the text could be read" in table
    assert "declares, but not all of the text could be read" in table
    start = one.index('<svg class="shelf"')
    label = one[start:one.index("</svg>", start)]
    assert "1 declares, but" in label and "98 declare no ingredients" in label


def strings_sv() -> dict:
    return json.loads(_template("strings.json"))["sv"]


# --- long-lived caching of what the pages load (issue #19) ----------------------
# `immutable` is safe only on a name that changes when the content does. These
# pin that, because a rule that made an unhashed file immutable would be a file
# nobody could ever change.


def _rules() -> list[tuple[str, dict[str, str]]]:
    """The rules in headers_file(): a path, then its indented headers."""
    rules: list[tuple[str, dict[str, str]]] = []
    for line in headers_file().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        if line.startswith(" "):
            name, _, value = line.strip().partition(": ")
            rules[-1][1][name] = value
        else:
            rules.append((line.strip(), {}))
    return rules


def test_a_hashed_name_keeps_its_extension_and_follows_the_content() -> None:
    one = hashed_name("site.css", b"a{}")
    assert re.fullmatch(r"site\.[0-9a-f]{8}\.css", one)
    assert one == hashed_name("site.css", b"a{}")
    assert one != hashed_name("site.css", b"a{ }")
    assert hashed_name("sok.js", b"a").endswith(".js")


def test_every_rule_has_a_header_and_every_hashed_asset_has_an_immutable_one() -> None:
    rules = _rules()
    assert rules and all("Cache-Control" in headers for _, headers in rules)
    immutable = [path for path, h in rules if "immutable" in h["Cache-Control"]]
    for name in HASHED_ASSETS:
        assert any(fnmatch.fnmatch("/" + hashed_name(name, b"x"), p) for p in immutable), name


def test_immutable_never_matches_a_name_that_is_not_hashed() -> None:
    immutable = [p for p, h in _rules() if "immutable" in h["Cache-Control"]]
    unhashed = ["/site.css", "/sok.js", "/hitta.js", "/", "/index.html",
                "/sok-index.json", "/favicon.svg", "/vin/1-x/index.html", "/robots.txt"]
    for path in unhashed:
        for pattern in immutable:
            assert not fnmatch.fnmatch(path, pattern), (path, pattern)


def test_no_rule_names_a_page() -> None:
    """The HTML changes every night, so it is left to the default, which
    revalidates. Only the hashed patterns and the known stable files get a rule."""
    allowed = {
        f"/{n.rpartition('.')[0]}.*.{n.rpartition('.')[2]}" for n in HASHED_ASSETS
    } | set(STABLE_FILES)
    assert {path for path, _ in _rules()} == allowed


def test_a_build_writes_hashed_files_and_pages_that_point_at_them(tmp_path) -> None:
    from src import site as site_module

    if not site_module.WINES_PATH.exists():
        pytest.skip("needs data/wines.json")
    out = tmp_path / "out"
    site_module.build(out, limit=30)

    assert (out / "_headers").read_text(encoding="utf-8") == headers_file()
    names = {p.name for p in out.iterdir()}
    for stem, ext in (("site", "css"), ("sok", "js"), ("hitta", "js")):
        assert f"{stem}.{ext}" not in names, "an unhashed copy would defeat the point"
        assert any(re.fullmatch(rf"{stem}\.[0-9a-f]{{8}}\.{ext}", n) for n in names), stem

    for page in ("index.html", "hitta/index.html", "404.html"):
        html = (out / page).read_text(encoding="utf-8")
        refs = re.findall(r'(?:href|src)="(/(?:site|sok|hitta)\.[^"]+)"', html)
        assert refs, page
        for ref in refs:
            assert re.fullmatch(r"/(site|sok|hitta)\.[0-9a-f]{8}\.(css|js)", ref), ref
            assert (out / ref.lstrip("/")).exists(), ref



def test_a_list_under_150_kr_leaves_out_a_wine_at_150_kr() -> None:
    """The heading and the URL say "under", so the bound is strict. A wine at
    exactly the cap belongs to the next band up, not to this one."""
    from src.site import LIST_MINIMUM, list_slices

    wines = [declaring(price=149.0, additive_count=1) for _ in range(LIST_MINIMUM)]
    wines.append(declaring(price=150.0, additive_count=0, name="At the cap"))
    by_slug = {sl["slug"]: sl for sl in list_slices(wines)}

    under = by_slug["rott-vin-under-150-kr"]
    assert all(w["price"] < 150 for w in under["held"])
    assert "At the cap" not in [w["name"] for w in under["ranked"]]
    assert "At the cap" in [w["name"] for w in by_slug["rott-vin"]["ranked"]]


def test_the_list_table_marks_the_current_list_and_strikes_a_missing_band() -> None:
    """The other lists, on every list page and the filter, as one table built
    from the same slices: the page the reader is on is marked rather than
    offered again, and a band with no list tonight is shown struck, never as a
    link to a page that was not built."""
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from src.site import TEMPLATE_DIR, strings

    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR),
                      autoescape=select_autoescape(["html"]),
                      trim_blocks=True, lstrip_blocks=True)
    macro = env.from_string(
        '{% from "_lists.html" import list_table with context %}'
        '{{ list_table(grid, s, "", current) }}'
    )
    grid = [
        {"label": "Rött vin", "cells": [{"cap": None, "slug": "rott-vin"},
                                        {"cap": 150, "slug": "rott-vin-under-150-kr"},
                                        {"cap": 100, "slug": "rott-vin-under-100-kr"}]},
        {"label": "Rosévin", "cells": [{"cap": None, "slug": "rosevin"},
                                       {"cap": 150, "slug": "rosevin-under-150-kr"},
                                       {"cap": 100, "slug": None}]},
    ]
    html = macro.render(grid=grid, s=strings("sv"), current="rott-vin-under-150-kr",
                        list_minimum=100)

    assert html.count('aria-current="page"') == 1
    current = html[html.index('aria-current="page"') - 120:html.index('aria-current="page"')]
    assert "/lista/rott-vin-under-150-kr/" in current
    assert html.count("<a ") == 5
    assert "/lista/rosevin-under-100-kr/" not in html
    assert "<s>Under 100 kr</s>" in html
    assert "100" in html[html.index("<s>Under 100 kr</s>"):]
