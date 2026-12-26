"""Rating a class, stopping waitlist promotion near the start, and the monthly summary."""
import json
import os
import threading
import unittest
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

from studiobook.core import Studio
from studiobook.db import connect

NOW = datetime(2026, 12, 3, 10, 0)


class Base(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.studio = Studio(self.db, now=lambda: NOW)
        self.studio.save_settings("Test studio", cutoff=0, window_days=21, currency="¥")

    def member(self, name="Ada", credits=5):
        mid = self.studio.add_member(name, f"{name.lower()}@example.com", 0)[0]["id"]
        self.studio.add_credits(mid, credits, "test")
        return mid

    def klass(self, hours=5, title="Yoga", capacity=4, instructor="Ann"):
        starts = (NOW + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
        return self.studio.add_class(title, starts, capacity, 60, instructor, None)[0]["id"]


class FeedbackTests(Base):
    def setUp(self):
        super().setUp()
        self.mid = self.member()
        self.cid = self.klass()
        self.booking = self.studio.book(self.mid, self.cid)[0]["id"]

    def test_only_attended_classes_can_be_rated(self):
        payload, status = self.studio.leave_feedback(self.mid, self.cid, 5)
        self.assertEqual(status, 409)
        self.assertEqual(payload["code"], "e_not_attended")
        self.studio.mark(self.booking, "attended")
        self.assertEqual(self.studio.leave_feedback(self.mid, self.cid, 5)[1], 201)

    def test_a_rating_must_be_one_to_five(self):
        self.studio.mark(self.booking, "attended")
        payload, status = self.studio.leave_feedback(self.mid, self.cid, 9)
        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "e_rating")

    def test_rating_again_replaces_the_old_one(self):
        self.studio.mark(self.booking, "attended")
        self.studio.leave_feedback(self.mid, self.cid, 3, "fine")
        self.studio.leave_feedback(self.mid, self.cid, 5, "better")
        summary = self.studio.class_feedback(self.cid)
        self.assertEqual(summary["count"], 1)
        self.assertEqual(summary["avg"], 5)
        self.assertEqual(summary["items"][0]["note"], "better")

    def test_the_average_shows_on_the_class_page(self):
        other = self.member("Bo")
        other_booking = self.studio.book(other, self.cid)[0]["id"]
        self.studio.mark(self.booking, "attended")
        self.studio.mark(other_booking, "attended")
        self.studio.leave_feedback(self.mid, self.cid, 5)
        self.studio.leave_feedback(other, self.cid, 4)
        detail = self.studio.class_detail(self.cid)
        self.assertEqual(detail["feedback"]["avg"], 4.5)
        self.assertEqual(detail["feedback"]["count"], 2)


class RatingInReportTests(Base):
    def test_the_report_and_the_digest_carry_the_rating(self):
        mid = self.member()
        cid = self.klass(hours=5, instructor="Ann")
        booking = self.studio.book(mid, cid)[0]["id"]
        self.studio.mark(booking, "attended")
        self.studio.leave_feedback(mid, cid, 5)

        report = self.studio.report("2026-12")
        self.assertEqual(report["rating"], 5)
        self.assertEqual(report["rating_count"], 1)
        self.assertEqual(report["by_instructor"][0]["rating"], 5)

        digest = self.studio.monthly_digest("2026-12")
        self.assertIn("5", digest["text"])
        self.assertIn("/ 5", digest["text"])


class HistoryGroupingTests(Base):
    def test_past_classes_are_grouped_by_month(self):
        mid = self.member()
        now = self.studio.now()
        for title, when in (("Nov class", "2026-11-10 10:00"), ("Dec class", "2026-12-01 10:00")):
            cid = self.studio.add_class(title, when, 4, 60, "Ann", None)[0]["id"]
            self.studio.db.execute(
                "INSERT INTO bookings (member_id, class_id, status, created_at) VALUES (?, ?, 'attended', ?)",
                (mid, cid, now.strftime("%Y-%m-%d %H:%M:%S")))
        self.studio.db.commit()
        months = self.studio.portal(mid)["history_months"]
        self.assertEqual([m["month"] for m in months], ["2026-12", "2026-11"])
        self.assertEqual(months[0]["items"][0]["title"], "Dec class")


class PromoteCutoffTests(Base):
    def test_a_late_cancellation_leaves_the_seat_alone(self):
        self.studio.save_settings("Test studio", cutoff=0, window_days=21, currency="¥", promote_cutoff=2)
        ada, bo = self.member("Ada"), self.member("Bo")
        cid = self.klass(hours=1, capacity=1)
        booking = self.studio.book(ada, cid)[0]["id"]
        self.assertEqual(self.studio.join_waitlist(bo, cid)[1], 201)
        self.studio.cancel(booking)
        self.assertEqual(self.studio._taken(cid), 0, "someone was promoted inside the cutoff")

    def test_without_a_cutoff_the_waitlist_still_moves(self):
        ada, bo = self.member("Ada"), self.member("Bo")
        cid = self.klass(hours=1, capacity=1)
        booking = self.studio.book(ada, cid)[0]["id"]
        self.studio.join_waitlist(bo, cid)
        self.studio.cancel(booking)
        self.assertEqual(self.studio._taken(cid), 1)

    def test_the_setting_round_trips(self):
        self.studio.save_settings("Test studio", cutoff=6, window_days=21, currency="¥", promote_cutoff=3)
        self.assertEqual(self.studio.promote_cutoff_hours(), 3)


class DigestTests(Base):
    def setUp(self):
        super().setUp()
        self.received = []
        received = self.received

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                received.append(json.loads(self.rfile.read(length).decode("utf-8")))
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.studio.save_webhook(f"http://127.0.0.1:{self.server.server_port}/hook", "json")

    def test_the_summary_reads_like_a_message(self):
        digest = self.studio.monthly_digest("2026-11")
        self.assertIn("2026-11", digest["text"])
        self.assertIn("¥", digest["text"])
        self.assertIn("Test studio", digest["text"])

    def test_posting_remembers_which_month_went_out(self):
        ok, month = self.studio.send_monthly_digest("2026-11")
        self.assertTrue(ok)
        self.assertEqual(month, "2026-11")
        self.assertEqual(self.studio.setting("digest_sent"), "2026-11")
        self.assertEqual(self.received[-1]["kind"], "digest")
        self.assertIn("2026-11", self.received[-1]["text"])

    def test_the_sweep_posts_last_month_once_when_it_had_business(self):
        # a class and a sale in November
        self.studio.add_class("Yoga", "2026-11-20 10:00", 4, 60, "Ann", None)
        mid = self.studio.add_member("Ada", "ada@example.com", 0)[0]["id"]
        plan = self.studio.save_plan(None, "10-class card", "pack", 10, 90, 800)[0]
        self.studio.sell_plan(mid, plan["id"])

        december = Studio(self.db, now=lambda: datetime(2026, 12, 2, 9, 0))
        first = december.sweep_all()
        self.assertTrue(first["digest"])
        self.assertEqual([m["kind"] for m in self.received].count("digest"), 1)

        second = december.sweep_all()
        self.assertFalse(second["digest"])
        self.assertEqual([m["kind"] for m in self.received].count("digest"), 1)

    def test_a_quiet_month_is_not_announced(self):
        december = Studio(self.db, now=lambda: datetime(2026, 12, 2, 9, 0))
        result = december.sweep_all()
        self.assertFalse(result["digest"])
        self.assertEqual(self.received, [])


class WebTests(unittest.TestCase):
    def setUp(self):
        import re, shutil, tempfile
        from studiobook.app import create_app
        self.re = re
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()
        registry = self.app.config["REGISTRY"]
        self.tenant = Studio(connect(registry.tenant_path(registry.first_group())))
        self.tenant.save_settings("Test studio", 0, 21, "¥")
        now = datetime.now()
        self.cid = self.tenant.add_class("Yoga", (now + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M"),
                                         4, 60, "Ann", None)[0]["id"]
        self.mid = self.tenant.add_member("Ada", "ada@example.com", 0)[0]["id"]
        self.tenant.add_credits(self.mid, 2, "test")
        self.booking = self.tenant.book(self.mid, self.cid)[0]["id"]
        self.tenant.mark(self.booking, "attended")

    def test_the_student_rates_a_class(self):
        with self.client.session_transaction() as session:
            session["member_id"] = self.mid
        page = self.client.get(f"/me/feedback/{self.cid}").get_data(as_text=True)
        self.assertIn("star", page)
        token = self.re.search(r'name="csrf"\s+value="([^"]+)"', page).group(1)
        response = self.client.post(f"/me/feedback/{self.cid}",
                                    data={"csrf": token, "rating": "4", "note": "good class"})
        self.assertEqual(response.status_code, 302)
        row = self.tenant.row("SELECT rating, note FROM feedback WHERE member_id = ? AND class_id = ?",
                              (self.mid, self.cid))
        self.assertEqual(row["rating"], 4)
        self.assertEqual(row["note"], "good class")

    def test_the_reports_page_offers_the_digest_button(self):
        html = self.client.get("/login?role=teacher").get_data(as_text=True)
        token = self.re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"role": "teacher", "email": "admin@local",
                                         "password": "secret", "csrf": token})
        page = self.client.get("/admin/reports").get_data(as_text=True)
        self.assertIn("/admin/reports/digest", page)
        response = self.client.post("/admin/reports/digest", data={"csrf": token}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
