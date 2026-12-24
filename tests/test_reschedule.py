"""Moving, cancelling and changing classes: the three ways a timetable changes after people booked."""
import json
import re
import unittest
from datetime import datetime, timedelta

from studiobook.core import Studio
from studiobook.db import connect

NOW = datetime(2026, 12, 3, 10, 0)  # Thursday


class Base(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.studio = Studio(self.db, now=lambda: NOW)
        self.studio.save_settings("Test studio", cutoff=6, window_days=21, currency="¥")
        self.mid = self.studio.add_member("Ada", "ada@example.com", 0)[0]["id"]
        self.studio.add_credits(self.mid, 10, "test")

    def klass(self, hours=5, title="Yoga", instructor="Ann", capacity=4, type_id=None):
        starts = (NOW + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
        found, status = self.studio.add_class(title, starts, capacity, 60, instructor, type_id)
        self.assertEqual(status, 201, found)
        return found["id"]

    def book(self, class_id, member_id=None):
        result = self.studio.book(member_id or self.mid, class_id)
        self.assertEqual(result[1], 201, result)
        return result[0]["id"]

    def notices(self, kind):
        return [n for n in self.studio.notices(self.mid) if n["kind"] == kind]


class MoveClassTests(Base):
    def test_a_move_onto_the_same_coach_is_refused(self):
        first = self.klass(hours=5, instructor="Ann")
        self.klass(hours=8, title="Spin", instructor="Ann")
        payload, status = self.studio.move_class(first, (NOW + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M"))
        self.assertEqual(status, 409)
        self.assertEqual(payload["code"], "e_conflict")

    def test_a_move_to_a_free_slot_works_and_tells_whoever_booked(self):
        cid = self.klass(hours=5)
        self.book(cid)
        new_time = (NOW + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M")
        payload, status = self.studio.move_class(cid, new_time)
        self.assertEqual(status, 200, payload)
        moved = self.notices("moved")
        self.assertEqual(len(moved), 1)
        self.assertEqual(moved[0]["data"]["at"], new_time)

    def test_a_stale_reminder_is_replaced_not_kept(self):
        cid = self.klass(hours=5)
        self.book(cid)
        self.studio.sweep_all()
        self.assertEqual(len(self.notices("soon")), 1, "no reminder was created to begin with")
        self.studio.move_class(cid, (NOW + timedelta(hours=7)).strftime("%Y-%m-%d %H:%M"))
        self.assertEqual(self.notices("soon"), [], "the reminder for the old time is still there")


class CancelClassTests(Base):
    def test_cancelling_tells_the_booked_members(self):
        cid = self.klass(hours=5)
        self.book(cid)
        self.studio.cancel_class(cid)
        cancelled = self.notices("cancelled")
        self.assertEqual(len(cancelled), 1)
        self.assertIn("Yoga", cancelled[0]["data"]["title"])
        self.assertEqual(self.studio.balances()[self.mid]["credits"], 10, "the credit was not refunded")


class CancelSeriesTests(Base):
    def setUp(self):
        super().setUp()
        start = (NOW + timedelta(days=1)).strftime("%Y-%m-%d %H:%M")  # Friday
        payload, status = self.studio.add_series("Flow", start, 4, 60, "Ann", [4], 3, None)
        self.assertEqual(status, 201, payload)
        self.series_id = payload["series_id"]

    def test_the_remaining_classes_are_cancelled_together(self):
        rows = self.studio.rows("SELECT id FROM classes WHERE series_id = ?", (self.series_id,))
        self.assertEqual(len(rows), 3)
        self.book(rows[0]["id"])
        payload, status = self.studio.cancel_series(self.series_id)
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["classes"], 3)
        self.assertEqual(self.studio.rows("SELECT id FROM classes WHERE series_id = ?", (self.series_id,)), [])
        self.assertEqual(self.studio.balances()[self.mid]["credits"], 10)

    def test_a_series_with_nothing_left_is_a_404(self):
        self.studio.cancel_series(self.series_id)
        self.assertEqual(self.studio.cancel_series(self.series_id)[1], 404)


class RescheduleTests(Base):
    def setUp(self):
        super().setUp()
        self.old = self.klass(hours=10, title="Yoga", capacity=1)
        self.new = self.klass(hours=30, title="Yoga")
        self.booking = self.book(self.old)

    def test_moving_keeps_the_credit_and_the_purchase(self):
        before = self.studio.balances()[self.mid]["credits"]
        payload, status = self.studio.reschedule(self.booking, self.mid, self.new)
        self.assertEqual(status, 200, payload)
        self.assertEqual(self.studio.balances()[self.mid]["credits"], before)
        row = self.studio.row("SELECT class_id, purchase_id FROM bookings WHERE id = ?", (self.booking,))
        self.assertEqual(row["class_id"], self.new)
        self.assertIsNotNone(row["purchase_id"])

    def test_the_freed_seat_goes_to_the_waitlist(self):
        other = self.studio.add_member("Bo", "bo@example.com", 0)[0]["id"]
        self.studio.add_credits(other, 5, "test")
        self.assertEqual(self.studio.join_waitlist(other, self.old)[1], 201, "waitlist needs a full class")
        self.assertEqual(self.studio.reschedule(self.booking, self.mid, self.new)[1], 200)
        self.assertEqual(self.studio.row("SELECT COUNT(*) AS n FROM bookings WHERE class_id = ? AND member_id = ?",
                                         (self.old, other))["n"], 1)

    def test_too_late_is_refused(self):
        late = self.klass(hours=2, title="Yoga")
        booking = self.book(late)
        payload, status = self.studio.reschedule(booking, self.mid, self.new)
        self.assertEqual(status, 409)
        self.assertEqual(payload["code"], "e_late")

    def test_a_full_target_is_refused(self):
        full = self.klass(hours=40, title="Yoga", capacity=1)
        other = self.studio.add_member("Bo", "bo@example.com", 0)[0]["id"]
        self.studio.add_credits(other, 5, "test")
        self.book(full, other)
        payload, status = self.studio.reschedule(self.booking, self.mid, full)
        self.assertEqual(status, 409)
        self.assertEqual(payload["code"], "e_full")

    def test_someone_elses_booking_cannot_be_moved(self):
        other = self.studio.add_member("Bo", "bo@example.com", 0)[0]["id"]
        self.assertEqual(self.studio.reschedule(self.booking, other, self.new)[1], 404)

    def test_options_only_offer_the_same_kind_with_seats(self):
        data = self.studio.reschedule_options(self.mid, self.booking)
        self.assertEqual([c["id"] for c in data["options"]], [self.new])
        other_kind = self.klass(hours=50, title="Pilates")
        self.assertNotIn(other_kind, [c["id"] for c in self.studio.reschedule_options(self.mid, self.booking)["options"]])


class ErrorTextTests(unittest.TestCase):
    def test_placeholders_are_filled_in(self):
        from studiobook.web import error_text
        text = error_text("zh-Hans", {"code": "e_late", "hours": 6, "error": "too late"})
        self.assertIn("6", text)
        self.assertNotIn("{hours}", text)

    def test_an_unknown_code_falls_back_to_the_english_message(self):
        from studiobook.web import error_text
        self.assertEqual(error_text("zh-Hans", {"code": "e_nope", "error": "boom"}), "boom")


class WebFlowTests(unittest.TestCase):
    def setUp(self):
        import os, shutil, tempfile
        from studiobook.app import create_app
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()
        registry = self.app.config["REGISTRY"]
        self.tenant = Studio(connect(registry.tenant_path(registry.first_group())))
        self.tenant.save_settings("Test studio", 0, 21, "¥")
        now = datetime.now()
        self.first = self.tenant.add_class("Yoga", (now + timedelta(days=2)).strftime("%Y-%m-%d %H:%M"),
                                           4, 60, "Ann", None)[0]["id"]
        self.second = self.tenant.add_class("Yoga", (now + timedelta(days=3)).strftime("%Y-%m-%d %H:%M"),
                                            4, 60, "Ann", None)[0]["id"]
        self.mid = self.tenant.add_member("Ada", "ada@example.com", 0)[0]["id"]
        self.tenant.add_credits(self.mid, 5, "test")
        self.booking = self.tenant.book(self.mid, self.first)[0]["id"]

    def test_the_student_sees_the_other_class_and_moves_to_it(self):
        with self.client.session_transaction() as session:
            session["member_id"] = self.mid
        page = self.client.get(f"/me/reschedule/{self.booking}").get_data(as_text=True)
        self.assertIn("Yoga", page)
        html = self.client.get("/me/bookings").get_data(as_text=True)
        token = re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        response = self.client.post(f"/me/reschedule/{self.booking}",
                                    data={"csrf": token, "class_id": self.second})
        self.assertEqual(response.status_code, 302)
        row = self.tenant.row("SELECT class_id FROM bookings WHERE id = ?", (self.booking,))
        self.assertEqual(row["class_id"], self.second)

    def test_dragging_onto_a_clash_is_a_friendly_409_not_a_crash(self):
        now = datetime.now()
        other = self.tenant.add_class("Spin", (now + timedelta(days=2, hours=1)).strftime("%Y-%m-%d %H:%M"),
                                      4, 60, "Ann", None)[0]["id"]
        html = self.client.get("/login?role=teacher").get_data(as_text=True)
        token = re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"role": "teacher", "email": "admin@local",
                                         "password": "secret", "csrf": token})
        response = self.client.post(f"/admin/classes/{other}/move",
                                    data={"csrf": token, "starts_at": (now + timedelta(days=2)).strftime("%Y-%m-%d %H:%M")},
                                    headers={"X-Requested-With": "fetch"})
        self.assertEqual(response.status_code, 409)
        self.assertIn("Ann", response.get_json()["message"])

    def test_the_teacher_can_cancel_the_rest_of_a_series(self):
        start = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
        payload, status = self.tenant.add_series("Flow", start, 4, 60, "Bo", [4], 2, None)
        self.assertEqual(status, 201, payload)
        first = self.tenant.rows("SELECT id FROM classes WHERE series_id = ? ORDER BY starts_at",
                                 (payload["series_id"],))[0]["id"]
        html = self.client.get("/login?role=teacher").get_data(as_text=True)
        token = re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"role": "teacher", "email": "admin@local",
                                         "password": "secret", "csrf": token})
        response = self.client.post(f"/admin/classes/{first}/cancel-series", data={"csrf": token})
        self.assertEqual(response.status_code, 302)
        left = self.tenant.rows("SELECT id FROM classes WHERE series_id = ?", (payload["series_id"],))
        self.assertEqual(left, [])


if __name__ == "__main__":
    unittest.main()
