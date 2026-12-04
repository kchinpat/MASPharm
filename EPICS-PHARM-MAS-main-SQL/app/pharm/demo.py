"""Demo mode's sample stock, for showing the cabinet without scanning anything.

Each sample is a catalog package whose label photo ships in UI/images, so a demo
drawer shows its photo with no download. Every lot starts with DEMO, so demo
boxes stand out in box records and the exported audit. They are not real stock.
"""
from datetime import date, timedelta

from .catalog import identifier

# Product fields, days until the sample expires, and how many boxes
# "Add demo medication" puts in a drawer. Every expiry is past the 31-day
# warning, so a demo starts without an expiry notice.
SAMPLES = (
    (dict(generic_name="alprazolam", brand_name="Alprazolam", labeler_name="Mylan Pharmaceuticals Inc.",
          ndc="59762-3719-1", description="100 TABLET in 1 BOTTLE (59762-3719-1)", unit="bottle", lot="DEMO-ALP1"), 420, 12),
    (dict(generic_name="Warfarin Sodium", brand_name="Warfarin Sodium", labeler_name="Golden State Medical Supply, Inc.",
          ndc="51407-784-01", description="100 TABLET in 1 BOTTLE (51407-784-01)", unit="bottle", lot="DEMO-WAR1"), 300, 8),
    (dict(generic_name="oxycodone hydrochloride and acetaminophen", brand_name="OXYCODONE AND ACETAMINOPHEN",
          labeler_name="SpecGx LLC", ndc="0406-0512-01", description="100 TABLET in 1 BOTTLE (0406-0512-01)",
          unit="bottle", lot="DEMO-OXY1"), 180, 20),
    (dict(generic_name="Sildenafil Citrate", brand_name="Sildenafil Citrate", labeler_name="Ascend Laboratories, LLC",
          ndc="67877-648-11", description="1 BOTTLE, GLASS in 1 CARTON (67877-648-11)  / 112 mL in 1 BOTTLE, GLASS",
          unit="carton", lot="DEMO-SIL1"), 90, 6),
)


def product(sample, today=None):
    fields, days, _count = sample
    return {**fields, "expiry_date": ((today or date.today()) + timedelta(days=days)).isoformat()}


def _order(compartments):
    """The samples no drawer holds yet, then the rest, so demo drawers differ while they can."""
    held = {identifier(d["product"]["ndc"]) for d in compartments if d["product"].get("ndc")}
    fresh = [s for s in SAMPLES if identifier(s[0]["ndc"]) not in held]
    return fresh + [s for s in SAMPLES if s not in fresh]


def next_product(compartments, today=None):
    """The sample the load form fills in."""
    return product(_order(compartments)[0], today)


def stock(compartments, today=None):
    """(drawer, product, count) for every empty drawer."""
    samples = _order(compartments)
    empty = [d["id"] for d in compartments if not d["product"]]
    return [(number, product(samples[i % len(samples)], today), samples[i % len(samples)][2])
            for i, number in enumerate(empty)]
