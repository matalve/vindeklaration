---
version: 1
slug: "templates-index-html"
primary_target: "templates/index.html"
related_targets: []
---

# Front page

Scope: `/` and `/en/`. Visitor mode: Operate. Primary visitor: someone planning
a purchase (type and price band, as little declared as possible). Secondary:
the bottle-in-hand shopper, served by the header search.

Job: reach the right ready-made list (type × price, in stock) or the full
filter in one tap, with the denominator visible before anything is ranked.

Constraints: the honesty rules in PRODUCT.md and docs/site-plan.md; the
ready-made lists work without JavaScript, so the type selector must too.
Every coverage figure (share, total, the three counts, the bar's segment
widths) comes from the build's stats each night; the numbers in the mockup
are a dated snapshot and must never be copied into the template.

## Direction contract

THESIS: A public-service tool, not a landing page. The page refuses the
category's scattered doors and link walls: one task block answers "which list
do I want", and the shelf's coverage is shown as data with its denominator.

OWN-WORLD: The category canon played straight at GOV.UK and Our World in Data
craft. Neutral near-white ground, slate ink, wine red #6B2737 as the only
brand colour (header band, primary links, selection). The system sans stack,
real type scale, tabular figures, 8px radius, hairline borders, no shadows
beyond a soft offset on raised controls.

STORY: The visitor learns what the site reports (declarations, not contents),
picks a type and a price band, and lands on a list of wines in stock. On the
way they see that three wines in four declare nothing.

FIRST VIEWPORT: Phone: wine header with search and its hint beside the field,
H1 and a two-line intro, then the list chooser (type segmented control, three
price links, "Fler val i Hitta ett vin"). Variant B puts the coverage chart
(one proportion bar of 15 700 wines, states by fill pattern, one ink) before
the chooser. Decided 2026-11-30: variant A, chooser before coverage, in the
reader's system fonts. Reference build: `docs/mockups/front-page.html`.

FORM: canon (standing exit), chosen over the dealt hand; seed:7f080a10f41c1367

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
