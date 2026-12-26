"""Which festival decorates which day, and that the page actually paints it."""
import os
import re
import shutil
import tempfile
import unittest
from datetime import date
from unittest import mock

from studiobook import festivals
from studiobook.app import create_app
from studiobook.core import Studio
from studiobook.db import connect


class CalendarTests(unittest.TestCase):
    def test_fixed_dates(self):
        self.assertEqual(festivals.festival_for(date(2026, 12, 25)), "christmas")
        self.assertEqual(festivals.festival_for(date(2027, 1, 1)), "newyear")
        self.assertEqual(festivals.festival_for(date(2026, 10, 31)), "halloween")
        self.assertEqual(festivals.festival_for(date(2026, 6, 1)), "children")
        self.assertEqual(festivals.festival_for(date(2026, 9, 10)), "teachers")
        self.assertEqual(festivals.festival_for(date(2026, 2, 14)), "valentine")
        self.assertEqual(festivals.festival_for(date(2026, 5, 1)), "labour")
        self.assertEqual(festivals.festival_for(date(2026, 10, 1)), "national")
        self.assertEqual(festivals.festival_for(date(2026, 3, 8)), "womens")

    def test_lunar_dates(self):
        self.assertEqual(festivals.festival_for(date(2026, 2, 17)), "spring")       # 正月初一
        self.assertEqual(festivals.festival_for(date(2026, 3, 3)), "lantern")       # 正月十五
        self.assertEqual(festivals.festival_for(date(2026, 6, 19)), "dragonboat")   # 五月初五
        self.assertEqual(festivals.festival_for(date(2026, 9, 25)), "midautumn")    # 八月十五
        self.assertEqual(festivals.festival_for(date(2027, 2, 6)), "spring")
        self.assertEqual(festivals.festival_for(date(2028, 1, 26)), "spring")

    def test_the_window_starts_before_and_ends_after(self):
        self.assertEqual(festivals.festival_for(date(2026, 12, 20)), "christmas")   # five days before
        self.assertIsNone(festivals.festival_for(date(2026, 12, 19)))
        self.assertEqual(festivals.festival_for(date(2026, 12, 26)), "christmas")   # one day after
        self.assertIsNone(festivals.festival_for(date(2026, 12, 27)))

    def test_a_year_boundary_window_works(self):
        self.assertEqual(festivals.festival_for(date(2026, 12, 31)), "newyear")
        self.assertEqual(festivals.festival_for(date(2027, 1, 2)), "newyear")
        self.assertIsNone(festivals.festival_for(date(2027, 1, 3)))

    def test_the_exact_day_wins_when_windows_overlap(self):
        self.assertEqual(festivals.festival_for(date(2026, 2, 14)), "valentine")
        self.assertEqual(festivals.festival_for(date(2026, 2, 17)), "spring")
        # the day between belongs to Spring Festival's longer window
        self.assertEqual(festivals.festival_for(date(2026, 2, 15)), "spring")

    def test_ordinary_days_have_nothing(self):
        self.assertIsNone(festivals.festival_for(date(2026, 4, 15)))
        self.assertIsNone(festivals.festival_for(date(2028, 2, 29)))

    def test_names_in_three_languages(self):
        self.assertEqual(festivals.name_of("christmas", "zh-Hans"), "圣诞节")
        self.assertEqual(festivals.name_of("spring", "zh-Hant"), "春節")
        self.assertEqual(festivals.name_of("midautumn", "en"), "Mid-Autumn Festival")


class PageTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()
        registry = self.app.config["REGISTRY"]
        self.tenant = Studio(connect(registry.tenant_path(registry.first_group())))

    def test_a_festival_day_paints_the_layer(self):
        with mock.patch.object(festivals, "festival_for", return_value="christmas"):
            page = self.client.get("/login").get_data(as_text=True)
        self.assertIn('id="festival"', page)
        self.assertIn('data-festival="christmas"', page)
        self.assertIn("fest-fall flake", page)
        self.assertIn("fest-sway", page)

    def test_an_ordinary_day_paints_nothing(self):
        with mock.patch.object(festivals, "festival_for", return_value=None):
            page = self.client.get("/login").get_data(as_text=True)
        self.assertNotIn('id="festival"', page)

    def test_the_switch_in_settings_turns_it_off(self):
        self.tenant.save_settings("Test studio", 6, 21, "¥", festival_decor=False)
        with mock.patch.object(festivals, "festival_for", return_value="christmas"):
            page = self.client.get("/login").get_data(as_text=True)
        self.assertNotIn('id="festival"', page)


if __name__ == "__main__":
    unittest.main()
