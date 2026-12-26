"""Which festival, if any, is on today — the small automatic bit behind the decorations.

Fixed-date festivals plus the four lunar ones. The lunar dates come from a
lookup table (2024-2036) instead of a calendar library: four dates a year is
less code, no dependency, and it is exact.

Each festival has a window (a few days before, sometimes a day after) so the
decorations do not appear and vanish on a single midnight.
"""
from datetime import date, timedelta

# (id, month, day, days before, days after)
SOLAR = (
    ("newyear", 1, 1, 1, 1),
    ("valentine", 2, 14, 2, 0),
    ("womens", 3, 8, 1, 0),
    ("labour", 5, 1, 1, 4),
    ("children", 6, 1, 1, 0),
    ("teachers", 9, 10, 1, 0),
    ("national", 10, 1, 1, 6),
    ("halloween", 10, 31, 3, 1),
    ("christmas", 12, 25, 5, 1),
)

# (id, days before, days after) for the lunar festivals
LUNAR_WINDOWS = {
    "spring": (3, 7),
    "lantern": (1, 1),
    "dragonboat": (1, 1),
    "midautumn": (2, 1),
}

# Lunar dates per year: Spring Festival (正月初一), Lantern (正月十五),
# Dragon Boat (五月初五), Mid-Autumn (八月十五).
LUNAR_DATES = {
    2024: {"spring": "2024-02-10", "lantern": "2024-02-24", "dragonboat": "2024-06-10", "midautumn": "2024-09-17"},
    2025: {"spring": "2025-01-29", "lantern": "2025-02-12", "dragonboat": "2025-05-31", "midautumn": "2025-10-06"},
    2026: {"spring": "2026-02-17", "lantern": "2026-03-03", "dragonboat": "2026-06-19", "midautumn": "2026-09-25"},
    2027: {"spring": "2027-02-06", "lantern": "2027-02-20", "dragonboat": "2027-06-09", "midautumn": "2027-09-15"},
    2028: {"spring": "2028-01-26", "lantern": "2028-02-09", "dragonboat": "2028-05-28", "midautumn": "2028-10-03"},
    2029: {"spring": "2029-02-13", "lantern": "2029-02-27", "dragonboat": "2029-06-16", "midautumn": "2029-09-22"},
    2030: {"spring": "2030-02-03", "lantern": "2030-02-17", "dragonboat": "2030-06-05", "midautumn": "2030-09-12"},
    2031: {"spring": "2031-01-23", "lantern": "2031-02-06", "dragonboat": "2031-06-24", "midautumn": "2031-10-01"},
    2032: {"spring": "2032-02-11", "lantern": "2032-02-25", "dragonboat": "2032-06-12", "midautumn": "2032-09-19"},
    2033: {"spring": "2033-01-31", "lantern": "2033-02-14", "dragonboat": "2033-06-02", "midautumn": "2033-09-08"},
    2034: {"spring": "2034-02-19", "lantern": "2034-03-05", "dragonboat": "2034-06-20", "midautumn": "2034-09-27"},
    2035: {"spring": "2035-02-08", "lantern": "2035-02-22", "dragonboat": "2035-06-10", "midautumn": "2035-09-16"},
    2036: {"spring": "2036-01-28", "lantern": "2036-02-11", "dragonboat": "2036-05-31", "midautumn": "2036-10-04"},
}

NAMES = {
    "newyear": {"en": "New Year's Day", "zh-Hans": "元旦", "zh-Hant": "元旦"},
    "valentine": {"en": "Valentine's Day", "zh-Hans": "情人节", "zh-Hant": "情人節"},
    "womens": {"en": "Women's Day", "zh-Hans": "妇女节", "zh-Hant": "婦女節"},
    "labour": {"en": "Labour Day", "zh-Hans": "劳动节", "zh-Hant": "勞動節"},
    "children": {"en": "Children's Day", "zh-Hans": "儿童节", "zh-Hant": "兒童節"},
    "teachers": {"en": "Teachers' Day", "zh-Hans": "教师节", "zh-Hant": "教師節"},
    "national": {"en": "National Day", "zh-Hans": "国庆节", "zh-Hant": "國慶節"},
    "halloween": {"en": "Halloween", "zh-Hans": "万圣节", "zh-Hant": "萬聖節"},
    "christmas": {"en": "Christmas", "zh-Hans": "圣诞节", "zh-Hant": "聖誕節"},
    "spring": {"en": "Spring Festival", "zh-Hans": "春节", "zh-Hant": "春節"},
    "lantern": {"en": "Lantern Festival", "zh-Hans": "元宵节", "zh-Hant": "元宵節"},
    "dragonboat": {"en": "Dragon Boat Festival", "zh-Hans": "端午节", "zh-Hant": "端午節"},
    "midautumn": {"en": "Mid-Autumn Festival", "zh-Hans": "中秋节", "zh-Hant": "中秋節"},
}


def _solar_for(year):
    out = []
    for fid, month, day, before, after in SOLAR:
        try:
            when = date(year, month, day)
        except ValueError:  # 29 Feb and similar never appear in the table, but be safe
            continue
        out.append((fid, when, before, after))
    return out


def _lunar_for(year):
    table = LUNAR_DATES.get(year)
    if not table:
        return []
    out = []
    for fid, stamp in table.items():
        before, after = LUNAR_WINDOWS[fid]
        out.append((fid, date.fromisoformat(stamp), before, after))
    return out


def festival_for(day):
    """The festival id whose window covers `day`, or None.

    When two windows overlap (Spring Festival and Valentine's can), the one whose
    day is today wins; otherwise the shorter window (the more specific festival).
    """
    best = None
    for year in (day.year - 1, day.year, day.year + 1):
        for fid, when, before, after in _solar_for(year) + _lunar_for(year):
            start, end = when - timedelta(days=before), when + timedelta(days=after)
            if not (start <= day <= end):
                continue
            score = (0 if day == when else 1, (end - start).days)
            if best is None or score < best[0]:
                best = (score, fid)
    return best[1] if best else None


def name_of(fid, lang):
    return NAMES.get(fid, {}).get(lang) or NAMES.get(fid, {}).get("en") or ""
