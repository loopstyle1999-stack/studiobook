"""Improvements borrowed from the mature booking tools: coach clashes, copying a
week, knowing what a booking costs, calendar files, and honest error pages."""
import os
import re
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta

from studiobook.app import create_app
from studiobook.core import Studio
from studiobook.db import connect
from studiobook.i18n import STRINGS

NOW = datetime(2026, 12, 1, 10, 0)  # a Tuesday


class Base(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.studio = Studio(self.db, now=lambda: NOW)
        self.studio.save_settings("Test studio", cutoff=6, window_days=21, currency="¥")

    def member(self, name="Ada", credits=3):
        found, status = self.studio.add_member(name, f"{name.lower()}@example.com", credits)
        self.assertEqual(status, 201)
        return found["id"]

    def klass(self, hours=5, capacity=4, title="Yoga", instructor="Ann", duration=60):
        starts = (NOW + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
        found, status = self.studio.add_class(title, starts, capacity, duration, instructor, None)
        self.assertEqual(status, 201, found)
        return found["id"]


class CoachClashTests(Base):
    def test_same_coach_cannot_be_in_two_rooms_at_once(self):
        self.klass(hours=5, title="Yoga", instructor="Ann")
        payload, status = self.studio.add_class(
            "Pilates", (NOW + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d %H:%M"), 4, 60, "Ann", None)
        self.assertEqual(status, 409)
        self.assertEqual(payload["code"], "e_conflict")
        self.assertEqual(payload["title"], "Yoga")

    def test_back_to_back_classes_are_fine(self):
        self.klass(hours=5, instructor="Ann")
        payload, status = self.studio.add_class(
            "Pilates", (NOW + timedelta(hours=6)).strftime("%Y-%m-%d %H:%M"), 4, 60, "Ann", None)
        self.assertEqual(status, 201, payload)

    def test_two_coaches_can_teach_at_the_same_time(self):
        self.klass(hours=5, instructor="Ann")
        payload, status = self.studio.add_class(
            "Pilates", (NOW + timedelta(hours=5)).strftime("%Y-%m-%d %H:%M"), 4, 60, "Bo", None)
        self.assertEqual(status, 201, payload)

    def test_moving_a_class_onto_its_own_coach_is_refused(self):
        first = self.klass(hours=5, instructor="Ann")
        self.klass(hours=8, title="Spin", instructor="Ann")
        payload, status = self.studio.update_class(first, duration=240)
        self.assertEqual(status, 409)
        self.assertEqual(payload["code"], "e_conflict")

    def test_editing_a_class_does_not_clash_with_itself(self):
        cid = self.klass(hours=5, instructor="Ann")
        payload, status = self.studio.update_class(cid, duration=90)
        self.assertEqual(status, 200, payload)

    def test_a_series_is_refused_when_any_week_clashes(self):
        self.studio.add_class("Spin", "2026-12-08 10:00", 4, 60, "Ann", None)
        payload, status = self.studio.add_series("Yoga", "2026-12-01 10:00", 4, 60, "Ann", [1], 3, None)
        self.assertEqual(status, 409)
        self.assertEqual(payload["code"], "e_conflict")


class CopyWeekTests(Base):
    def test_last_weeks_timetable_can_be_repeated(self):
        self.studio.add_class("Yoga", "2026-11-24 09:00", 4, 60, "Ann", None)
        self.studio.add_class("Spin", "2026-11-26 18:00", 4, 45, "Bo", None)
        payload, status = self.studio.copy_week("2026-12-01")
        self.assertEqual(status, 200)
        self.assertEqual(payload["created"], 2)
        titles = [r["title"] for r in self.studio.list_classes("2026-12-01 00:00", "2026-12-08 00:00")]
        self.assertEqual(sorted(titles), ["Spin", "Yoga"])

    def test_running_it_twice_does_not_duplicate(self):
        self.studio.add_class("Yoga", "2026-11-24 09:00", 4, 60, "Ann", None)
        self.studio.copy_week("2026-12-01")
        payload, status = self.studio.copy_week("2026-12-01")
        self.assertEqual(status, 200)
        self.assertEqual(payload["created"], 0)
        self.assertEqual(payload["skipped"], 1)

    def test_a_clashing_class_is_skipped_not_dropped_in(self):
        self.studio.add_class("Yoga", "2026-11-24 09:00", 4, 60, "Ann", None)
        self.studio.add_class("Guest workshop", "2026-12-01 09:00", 4, 120, "Ann", None)
        payload, _ = self.studio.copy_week("2026-12-01")
        self.assertEqual(payload["created"], 0)
        self.assertEqual(payload["skipped"], 1)


class ChargePreviewTests(Base):
    def test_preview_names_the_pack_a_booking_would_spend(self):
        mid = self.member(credits=0)
        self.studio.sell_plan(mid, self._plan("10-class card", 10))
        preview = self.studio.preview_charge(mid, "2026-12-01")
        self.assertEqual(preview["name"], "10-class card")
        self.assertEqual(preview["credits_left"], 10)

    def test_preview_is_none_without_credits(self):
        mid = self.member(credits=0)
        self.assertIsNone(self.studio.preview_charge(mid, "2026-12-01"))

    def test_portal_attaches_the_preview_and_the_next_class(self):
        mid = self.member(credits=5)
        cid = self.klass(hours=5)
        self.studio.book(mid, cid)
        data = self.studio.portal(mid)
        self.assertEqual(data["next_class"]["id"], cid)
        self.assertTrue(data["next_class"]["is_today"])
        shown = [c for c in data["upcoming"] if c["id"] == cid][0]
        self.assertIsNotNone(shown["pay_with"])
        self.assertAlmostEqual(shown["hours_left"], 5, places=1)

    def _plan(self, name, credits):
        payload, status = self.studio.save_plan(None, name, "pack", credits, 0, 800)
        self.assertEqual(status, 200, payload)
        return payload["id"]


class CalendarTests(Base):
    def setUp(self):
        super().setUp()
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()
        self.registry = self.app.config["REGISTRY"]
        group = self.registry.first_group()
        self.tenant = Studio(connect(self.registry.tenant_path(group)), now=lambda: NOW)
        self.tenant.save_settings("Yoga Corner", 6, 21, "¥", "2F, 88 Zhongshan Rd")
        self.cid = self.tenant.add_class("Morning flow", (NOW + timedelta(hours=5)).strftime("%Y-%m-%d %H:%M"),
                                         6, 60, "Ann", None)[0]["id"]
        self.mid = self.tenant.add_member("Ada", "ada@example.com", 5)[0]["id"]
        self.bid = self.tenant.book(self.mid, self.cid)[0]["id"]

    def sign_in(self, email="ada@example.com", code=None):
        html = self.client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"role": "student", "email": email, "code": "pass1234",
                                         "password": "pass1234", "csrf": token})

    def test_the_address_reaches_the_student_pages(self):
        self.assertEqual(self.tenant.setting("studio_address"), "2F, 88 Zhongshan Rd")
        self.assertEqual(self.tenant.portal(self.mid)["address"], "2F, 88 Zhongshan Rd")

    def test_a_booking_can_be_downloaded_as_a_calendar_file(self):
        with self.client.session_transaction() as session:
            session["member_id"] = self.mid
        response = self.client.get(f"/me/booking/{self.bid}.ics")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/calendar", response.headers["Content-Type"])
        body = response.get_data(as_text=True)
        self.assertIn("BEGIN:VEVENT", body)
        self.assertIn("SUMMARY:Morning flow", body)
        self.assertIn("LOCATION:2F\\, 88 Zhongshan Rd", body)
        self.assertIn("DTSTART:20261201T150000", body)

    def test_someone_elses_booking_is_not_readable(self):
        other = self.tenant.add_member("Bo", "bo@example.com", 5)[0]["id"]
        with self.client.session_transaction() as session:
            session["member_id"] = other
        self.assertEqual(self.client.get(f"/me/booking/{self.bid}.ics").status_code, 404)


class DashboardTodoTests(Base):
    def test_it_counts_classes_that_started_but_were_not_marked(self):
        mid = self.member(credits=5)
        cid = self.klass(hours=2)
        self.studio.book(mid, cid)
        later = Studio(self.db, now=lambda: NOW + timedelta(hours=3))
        d = later.dashboard()
        self.assertEqual(d["pending_checkin"], 1)

    def test_nothing_pending_before_the_class_starts(self):
        mid = self.member(credits=5)
        self.studio.book(mid, self.klass(hours=2))
        self.assertEqual(self.studio.dashboard()["pending_checkin"], 0)


class SignInSheetTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()
        registry = self.app.config["REGISTRY"]
        self.tenant = Studio(connect(registry.tenant_path(registry.first_group())), now=lambda: NOW)
        self.cid = self.tenant.add_class("Morning flow", (NOW + timedelta(hours=5)).strftime("%Y-%m-%d %H:%M"),
                                         6, 60, "Ann", None)[0]["id"]
        mid = self.tenant.add_member("Ada", "ada@example.com", 5)[0]["id"]
        self.tenant.book(mid, self.cid)
        html = self.client.get("/login?role=teacher").get_data(as_text=True)
        token = re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"role": "teacher", "email": "admin@local",
                                         "password": "secret", "csrf": token})

    def test_the_sheet_lists_who_is_coming(self):
        response = self.client.get(f"/admin/classes/{self.cid}/sheet")
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn("Morning flow", body)
        self.assertIn("Ada", body)
        self.assertIn("sheet-table", body)


class ErrorPageTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()

    def test_a_missing_page_looks_like_the_app(self):
        response = self.client.get("/no-such-page")
        self.assertEqual(response.status_code, 404)
        body = response.get_data(as_text=True)
        self.assertIn("404", body)
        self.assertIn("errpage", body)

    def test_a_crash_is_written_next_to_the_database(self):
        @self.app.route("/boom")
        def boom():
            raise RuntimeError("kaboom")
        response = self.client.get("/boom")
        self.assertEqual(response.status_code, 500)
        path = os.path.join(self.folder, "error.log")
        self.assertTrue(os.path.exists(path), "no error.log was written")
        with open(path, encoding="utf-8") as handle:
            self.assertIn("kaboom", handle.read())
        self.assertIn("error.log", response.get_data(as_text=True))


class TranslationTests(unittest.TestCase):
    def test_every_language_keeps_the_placeholders(self):
        placeholders = re.compile(r"\{(\w+)\}")
        for key, english in STRINGS["en"].items():
            expected = set(placeholders.findall(english))
            for lang in ("zh-Hant", "zh-Hans"):
                found = set(placeholders.findall(STRINGS[lang][key]))
                self.assertEqual(found, expected, f"{lang} / {key}")

    def test_no_value_is_left_empty(self):
        for lang, table in STRINGS.items():
            empty = [k for k, v in table.items() if not str(v).strip()]
            self.assertEqual(empty, [], lang)


if __name__ == "__main__":
    unittest.main()
