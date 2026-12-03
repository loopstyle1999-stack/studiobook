"""Daily snapshots, importing a spreadsheet, and telling the owner money arrived."""
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from studiobook import backup, csvimport
from studiobook.app import create_app
from studiobook.core import Studio
from studiobook.db import connect


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.db_path = os.path.join(self.folder, "studio.db")
        self.db = connect(self.db_path)
        self.db.execute("INSERT INTO members (name, email) VALUES ('Ada', 'ada@example.com')")
        self.db.commit()
        self.snaps = os.path.join(self.folder, "backups")

    def test_one_copy_per_day_and_a_second_call_does_nothing(self):
        first = backup.ensure_snapshot(self.db_path, self.snaps, "ABC123")
        self.assertTrue(os.path.exists(first))
        self.assertIsNone(backup.ensure_snapshot(self.db_path, self.snaps, "ABC123"))

    def test_the_copy_holds_the_data(self):
        path = backup.ensure_snapshot(self.db_path, self.snaps, "ABC123")
        copied = connect(path)
        try:
            self.assertEqual(copied.execute("SELECT COUNT(*) FROM members").fetchone()[0], 1)
        finally:
            copied.close()

    def test_old_snapshots_are_pruned(self):
        for day in range(1, 6):
            backup.ensure_snapshot(self.db_path, self.snaps, "ABC123", day=date(2026, 12, day), keep=2)
        names = [item["name"] for item in backup.snapshots(self.snaps, "ABC123")]
        self.assertEqual(len(names), 2)
        self.assertEqual(names[0], "ABC123-2026-12-05.db")

    def test_another_institution_is_not_listed(self):
        backup.ensure_snapshot(self.db_path, self.snaps, "ABC123")
        self.assertEqual(backup.snapshots(self.snaps, "ZZZ999"), [])


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.db_path = os.path.join(self.folder, "studio.db")
        self.snaps = os.path.join(self.folder, "backups")
        self.db = connect(self.db_path)
        self.studio = Studio(self.db)
        self.studio.save_settings("Test studio", 6, 21, "¥")
        self.studio.add_member("Ada", "ada@example.com", 0)
        self.snapshot = backup.ensure_snapshot(self.db_path, self.snaps, "ABC123")

    def test_a_restore_goes_back_to_what_the_snapshot_held(self):
        self.studio.add_member("Bo", "bo@example.com", 0)
        self.assertEqual(len(self.studio.list_members()), 2)

        result, status = self.studio.restore_snapshot(self.snapshot)
        self.assertEqual(status, 200, result)
        self.assertEqual([m["email"] for m in self.studio.list_members()], ["ada@example.com"])

    def test_the_restore_is_written_into_the_audit_trail(self):
        self.studio.restore_snapshot(self.snapshot)
        row = self.studio.row("SELECT action, detail FROM audit_log ORDER BY id DESC LIMIT 1")
        self.assertEqual(row["action"], "restore")

    def test_a_safety_copy_sits_aside_from_the_daily_list(self):
        path = backup.safety_copy(self.db_path, self.snaps, "ABC123")
        self.assertTrue(os.path.exists(path))
        self.assertEqual(os.path.dirname(path), os.path.join(self.snaps, "safety"))
        self.assertEqual(len(backup.snapshots(self.snaps, "ABC123")), 1, "safety copy leaked into the daily list")

    def test_an_old_snapshot_gets_the_new_columns_back(self):
        old = os.path.join(self.folder, "old.db")
        raw = connect(old)
        raw.execute("DROP TABLE notices")
        raw.execute("ALTER TABLE members DROP COLUMN last_swept")
        raw.commit()
        raw.close()
        self.studio.restore_snapshot(old)
        columns = {r["name"] for r in self.studio.db.execute("PRAGMA table_info(members)")}
        self.assertIn("last_swept", columns)
        self.assertEqual(self.studio.row("SELECT COUNT(*) AS n FROM notices")["n"], 0)


class CsvParseTests(unittest.TestCase):
    def test_chinese_headers(self):
        rows, problems = csvimport.parse("姓名,邮箱,电话\n张三,zhang@example.com,13800000000\n")
        self.assertEqual(problems, [])
        self.assertEqual(rows[0]["name"], "张三")
        self.assertEqual(rows[0]["phone"], "13800000000")

    def test_english_headers_in_any_order(self):
        rows, _ = csvimport.parse("email,name\nb@example.com,Bo\n")
        self.assertEqual(rows[0]["name"], "Bo")
        self.assertEqual(rows[0]["email"], "b@example.com")

    def test_no_header_falls_back_to_position(self):
        rows, _ = csvimport.parse("Cy,cy@example.com,13900000000\n")
        self.assertEqual(rows[0]["name"], "Cy")
        self.assertEqual(rows[0]["phone"], "13900000000")

    def test_bom_and_semicolons(self):
        rows, _ = csvimport.parse("\ufeff姓名;邮箱\nDi;di@example.com\n")
        self.assertEqual(rows[0]["name"], "Di")

    def test_bad_lines_are_reported_not_guessed(self):
        rows, problems = csvimport.parse("name,email\n,no-name@example.com\nEd,not-an-email\n")
        self.assertEqual(rows, [])
        self.assertEqual([reason for _line, reason in problems], ["e_import_no_name", "e_import_bad_email"])

    def test_the_same_email_twice_in_one_file(self):
        rows, problems = csvimport.parse("name,email\nA,a@example.com\nB,a@example.com\n")
        self.assertEqual(len(rows), 1)
        self.assertEqual(problems[0][1], "e_import_duplicate")

    def test_empty_file(self):
        rows, problems = csvimport.parse("   ")
        self.assertEqual(rows, [])
        self.assertEqual(problems[0][1], "e_import_empty")


class AdminPagesTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()
        registry = self.app.config["REGISTRY"]
        self.tenant = Studio(connect(registry.tenant_path(registry.first_group())))
        html = self.client.get("/login?role=teacher").get_data(as_text=True)
        self.token = re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"role": "teacher", "email": "admin@local",
                                         "password": "secret", "csrf": self.token})

    def test_backup_now_writes_a_file_and_the_page_lists_it(self):
        self.client.post("/admin/backup/now", data={"csrf": self.token}, follow_redirects=True)
        folder = os.path.join(self.folder, "backups")
        files = os.listdir(folder)
        self.assertEqual(len(files), 1)
        page = self.client.get("/admin/settings").get_data(as_text=True)
        self.assertIn(files[0][:-3], page)

    def test_a_snapshot_can_be_downloaded_but_only_yours(self):
        self.client.post("/admin/backup/now", data={"csrf": self.token})
        name = os.listdir(os.path.join(self.folder, "backups"))[0]
        self.assertEqual(self.client.get(f"/admin/backup/{name}").status_code, 200)
        self.assertEqual(self.client.get("/admin/backup/OTHER-2026-01-01.db").status_code, 404)

    def test_the_restore_button_puts_the_snapshot_back(self):
        self.client.post("/admin/backup/now", data={"csrf": self.token})
        name = os.listdir(os.path.join(self.folder, "backups"))[0]
        self.tenant.add_member("Bo", "bo@example.com", 0)
        response = self.client.post(f"/admin/backup/{name}/restore", data={"csrf": self.token},
                                    follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("bo@example.com", [m["email"] for m in self.tenant.list_members()])
        self.assertTrue(os.path.isdir(os.path.join(self.folder, "backups", "safety")),
                        "the current data was not kept before restoring")

    def test_restoring_someone_elses_file_is_refused(self):
        self.assertEqual(self.client.post("/admin/backup/OTHER-2026-01-01.db/restore",
                                          data={"csrf": self.token}).status_code, 404)

    def test_the_status_block_names_the_version(self):
        page = self.client.get("/admin/settings").get_data(as_text=True)
        self.assertIn("0.", page)
        self.assertIn("KB", page)

    def test_import_preview_then_confirm(self):
        import io
        data = "姓名,邮箱,电话\n张三,zhang@example.com,13800000000\n李四,li@example.com,\n"
        response = self.client.post("/admin/members/import",
                                    data={"csrf": self.token, "csv": (io.BytesIO(data.encode()), "m.csv")},
                                    content_type="multipart/form-data")
        body = response.get_data(as_text=True)
        self.assertIn("zhang@example.com", body)
        self.assertIn("li@example.com", body)

        self.client.post("/admin/members/import/confirm", data={"csrf": self.token})
        emails = {m["email"] for m in self.tenant.list_members()}
        self.assertIn("zhang@example.com", emails)
        self.assertIn("li@example.com", emails)

    def test_a_member_already_on_the_list_is_not_duplicated(self):
        self.tenant.add_member("Ada", "ada@example.com", 0)
        import io
        data = "name,email\nAda,ada@example.com\nBo,bo@example.com\n"
        body = self.client.post("/admin/members/import",
                                data={"csrf": self.token, "csv": (io.BytesIO(data.encode()), "m.csv")},
                                content_type="multipart/form-data").get_data(as_text=True)
        self.assertIn("1", body)
        self.client.post("/admin/members/import/confirm", data={"csrf": self.token})
        self.assertEqual(len(self.tenant.list_members()), 2)


class PaymentWebhookTests(unittest.TestCase):
    def setUp(self):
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

        self.db = connect(":memory:")
        self.studio = Studio(self.db)
        self.studio.save_settings("Test studio", 6, 21, "¥")
        self.studio.save_webhook(f"http://127.0.0.1:{self.server.server_port}/hook", "json")
        self.mid = self.studio.add_member("Ada", "ada@example.com", 0)[0]["id"]
        self.plan = self.studio.save_plan(None, "10-class card", "pack", 10, 90, 800)[0]

    def test_saying_i_paid_reaches_the_group(self):
        self.studio.request_payment(self.mid, self.plan["id"])
        for _ in range(40):
            if self.received:
                break
            time.sleep(0.05)
        self.assertTrue(self.received, "no webhook arrived")
        self.assertEqual(self.received[0]["kind"], "payment")
        self.assertIn("Ada", self.received[0]["text"])


if __name__ == "__main__":
    unittest.main()
