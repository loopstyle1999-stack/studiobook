"""Paying with the studio's own QR code, and pushing notices out by webhook."""
import json
import os
import re
import shutil
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from studiobook.app import create_app
from studiobook.core import Studio
from studiobook.db import connect

NOW = datetime(2026, 12, 3, 10, 0)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200


class Base(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.studio = Studio(self.db, now=lambda: NOW)
        self.studio.save_settings("Test studio", cutoff=6, window_days=21, currency="¥")
        self.mid = self.studio.add_member("Ada", "ada@example.com", 0)[0]["id"]
        self.plan = self.studio.save_plan(None, "10-class card", "pack", 10, 90, 800)[0]

    def klass(self, hours=5):
        starts = (NOW + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
        return self.studio.add_class("Yoga", starts, 4, 60, "Ann", None)[0]["id"]


class PaymentRequestTests(Base):
    def test_a_request_records_the_plan_price(self):
        payload, status = self.studio.request_payment(self.mid, self.plan["id"], "paid as Ada")
        self.assertEqual(status, 201)
        rows = self.studio.payments("pending")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], 800)
        self.assertEqual(rows[0]["member_name"], "Ada")
        self.assertEqual(rows[0]["plan_name"], "10-class card")

    def test_asking_twice_does_not_queue_two(self):
        self.studio.request_payment(self.mid, self.plan["id"])
        payload, status = self.studio.request_payment(self.mid, self.plan["id"])
        self.assertEqual(status, 409)
        self.assertEqual(payload["code"], "e_pay_pending")
        self.assertEqual(len(self.studio.payments("pending")), 1)

    def test_confirming_adds_the_credits_and_closes_the_request(self):
        payload, _ = self.studio.request_payment(self.mid, self.plan["id"])
        result, status = self.studio.confirm_payment(payload["id"], "owner@example.com")
        self.assertEqual(status, 200, result)
        self.assertEqual(len(self.studio.payments("pending")), 0)
        self.assertEqual(self.studio.payments("confirmed")[0]["handled_by"], "owner@example.com")
        self.assertEqual(self.studio.balances()[self.mid]["credits"], 10)

    def test_a_request_cannot_be_confirmed_twice(self):
        payload, _ = self.studio.request_payment(self.mid, self.plan["id"])
        self.studio.confirm_payment(payload["id"])
        again, status = self.studio.confirm_payment(payload["id"])
        self.assertEqual(status, 409)
        self.assertEqual(again["code"], "e_pay_done")

    def test_rejecting_adds_nothing(self):
        payload, _ = self.studio.request_payment(self.mid, self.plan["id"])
        self.assertEqual(self.studio.reject_payment(payload["id"], reason="no transfer found")[1], 200)
        self.assertEqual(self.studio.payments("rejected")[0]["note"], "no transfer found")
        self.assertEqual(self.studio.balances().get(self.mid, {}).get("credits", 0), 0)

    def test_the_dashboard_counts_them(self):
        self.studio.request_payment(self.mid, self.plan["id"])
        self.assertEqual(self.studio.dashboard()["pending_payments"], 1)


class QrImageTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()
        registry = self.app.config["REGISTRY"]
        self.tenant = Studio(connect(registry.tenant_path(registry.first_group())), now=lambda: NOW)
        html = self.client.get("/login?role=teacher").get_data(as_text=True)
        token = re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"role": "teacher", "email": "admin@local",
                                         "password": "secret", "csrf": token})
        self.token = token

    def upload(self, data=PNG, name="code.png", content_type="image/png"):
        import io
        return self.client.post("/admin/pay-qr", data={"csrf": self.token,
                                                       "qr": (io.BytesIO(data), name, content_type)},
                                content_type="multipart/form-data", follow_redirects=True)

    def test_a_png_is_stored_next_to_the_database(self):
        response = self.upload()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(os.path.exists(os.path.join(self.folder, "pay-qr.png")))
        self.assertEqual(self.tenant.pay_qr(), "pay-qr.png")
        self.assertEqual(self.client.get("/pay-qr").status_code, 200)

    def test_something_that_is_not_an_image_is_refused(self):
        response = self.upload(data=b"MZ\x90\x00 not an image", name="evil.png")
        self.assertFalse(os.path.exists(os.path.join(self.folder, "pay-qr.png")))
        self.assertIn("PNG", response.get_data(as_text=True))

    def test_the_code_can_be_removed(self):
        self.upload()
        self.client.post("/admin/pay-qr", data={"csrf": self.token, "remove": "1"}, follow_redirects=True)
        self.assertEqual(self.tenant.pay_qr(), "")
        self.assertEqual(self.client.get("/pay-qr").status_code, 404)

    def test_no_code_yet_is_a_404_not_a_crash(self):
        self.assertEqual(self.client.get("/pay-qr").status_code, 404)


class StudentBuyFlowTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()
        registry = self.app.config["REGISTRY"]
        self.tenant = Studio(connect(registry.tenant_path(registry.first_group())), now=lambda: NOW)
        self.plan = self.tenant.save_plan(None, "10-class card", "pack", 10, 90, 800)[0]
        self.mid = self.tenant.add_member("Ada", "ada@example.com", 0)[0]["id"]

    def test_the_account_page_offers_the_plan(self):
        with self.client.session_transaction() as session:
            session["member_id"] = self.mid
        page = self.client.get("/me/account").get_data(as_text=True)
        self.assertIn("10-class card", page)
        self.assertIn(f"/me/buy/{self.plan['id']}", page)

    def test_the_buy_page_explains_what_happens_without_a_code(self):
        with self.client.session_transaction() as session:
            session["member_id"] = self.mid
        page = self.client.get(f"/me/buy/{self.plan['id']}").get_data(as_text=True)
        self.assertIn("front desk", page.lower())

    def test_saying_i_paid_creates_a_pending_request(self):
        with self.client.session_transaction() as session:
            session["member_id"] = self.mid
        html = self.client.get("/me/account").get_data(as_text=True)
        token = re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        self.client.post("/me/pay-request", data={"csrf": token, "plan_id": self.plan["id"],
                                                  "note": "paid as Ada"})
        self.assertEqual(len(self.tenant.payments("pending")), 1)


class WebhookHarness(Base):
    """A local HTTP server that records whatever the app posts."""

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
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}/hook"

    def book_soon(self):
        self.studio.add_credits(self.mid, 2, "test")
        cid = self.klass(hours=3)
        self.assertEqual(self.studio.book(self.mid, cid)[1], 201)

class OutboxTests(WebhookHarness):
    """The reminder leaves the app by webhook, once."""

    def test_a_class_reminder_is_posted_once(self):
        self.book_soon()
        with mock.patch.dict(os.environ, {"STUDIOBOOK_WEBHOOK_URL": self.url}):
            first = self.studio.sweep_all()["delivered"]
            second = self.studio.deliver_outbox()
        self.assertEqual(first["sent"], 1)
        self.assertEqual(second["sent"], 0)
        self.assertEqual(len(self.received), 1)
        self.assertEqual(self.received[0]["kind"], "soon")
        self.assertIn("Yoga", self.received[0]["text"])

    def test_the_wecom_shape_is_available(self):
        self.book_soon()
        env = {"STUDIOBOOK_WEBHOOK_URL": self.url, "STUDIOBOOK_WEBHOOK_KIND": "wecom"}
        with mock.patch.dict(os.environ, env):
            self.studio.sweep_all()
        self.assertEqual(self.received[0]["msgtype"], "text")
        self.assertIn("content", self.received[0]["text"])

    def test_without_a_channel_nothing_is_marked_sent(self):
        self.book_soon()
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("STUDIOBOOK_WEBHOOK_URL", None)
            os.environ.pop("STUDIOBOOK_SMTP_HOST", None)
            self.studio.sweep_all()
            result = self.studio.deliver_outbox()
        self.assertFalse(result.get("configured", True))
        self.assertEqual(result["sent"], 0)
        self.assertEqual(self.studio.row("SELECT COUNT(*) AS n FROM notices WHERE sent_at = ''")["n"], 1)

    def test_a_dead_webhook_does_not_raise(self):
        self.book_soon()
        with mock.patch.dict(os.environ, {"STUDIOBOOK_WEBHOOK_URL": "http://127.0.0.1:9/nope"}):
            result = self.studio.sweep_all()["delivered"]
        self.assertEqual(result["sent"], 0)
        self.assertEqual(result["failed"], 1)


class WebhookSettingTests(WebhookHarness):
    def test_a_saved_url_is_used_without_any_environment(self):
        self.book_soon()
        self.studio.save_webhook(self.url, "json")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("STUDIOBOOK_WEBHOOK_URL", None)
            result = self.studio.sweep_all()["delivered"]
        self.assertEqual(result["sent"], 1)
        self.assertEqual(len(self.received), 1)

    def test_a_url_without_a_scheme_is_refused(self):
        payload, status = self.studio.save_webhook("qyapi.weixin.qq.com/hook")
        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "e_webhook_url")
        self.assertEqual(self.studio.webhook_config()[0], "")

    def test_the_test_button_sends_one_message(self):
        self.studio.save_webhook(self.url, "wecom")
        self.assertTrue(self.studio.send_test_webhook("hello"))
        self.assertEqual(self.received[0]["msgtype"], "text")
        self.assertIn("hello", self.received[0]["text"]["content"])

    def test_sending_a_test_without_a_url_is_false(self):
        self.assertFalse(self.studio.send_test_webhook("hello"))


if __name__ == "__main__":
    unittest.main()
