"""First run: no dead-end login, no duplicate empty studio, a checklist to follow."""
import os
import re
import shutil
import tempfile
import unittest

from studiobook.app import create_app
from studiobook.core import Studio
from studiobook.db import connect


class FirstRunTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.db = os.path.join(self.folder, "studio.db")
        # no admin password: exactly what a fresh clone looks like
        self.app = create_app(self.db)
        self.client = self.app.test_client()
        self.registry = self.app.config["REGISTRY"]

    def csrf(self, url):
        html = self.client.get(url).get_data(as_text=True)
        found = re.search(r'name="csrf"\s+value="([^"]+)"', html)
        return found.group(1) if found else ""

    def create_studio(self, name="Yoga Corner", email="owner@example.com"):
        token = self.csrf("/org/new")
        return self.client.post("/org/new", data={"org_name": name, "email": email,
                                                  "password": "pass1234", "csrf": token})

    def test_teacher_login_goes_straight_to_the_studio_form(self):
        response = self.client.get("/login?role=teacher")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/org/new"))

    def test_student_login_still_works_without_an_admin(self):
        self.assertEqual(self.client.get("/login?role=student").status_code, 200)

    def test_language_choice_survives_the_redirect(self):
        response = self.client.get("/login?role=teacher&lang=zh-Hans")
        self.assertIn("lang=zh-Hans", response.headers["Location"])

    def test_first_studio_reuses_the_seeded_empty_one(self):
        before = len(self.registry.groups())
        self.assertEqual(before, 1)
        self.assertEqual(self.create_studio().status_code, 302)
        groups = self.registry.groups()
        self.assertEqual(len(groups), 1, "a second empty institution was created")
        self.assertEqual(groups[0]["name"], "Yoga Corner")
        self.assertEqual(self.registry.admin_count(), 1)

    def test_a_second_studio_is_a_real_second_institution(self):
        self.create_studio()
        self.create_studio("Pilates Loft", "second@example.com")
        self.assertEqual(len(self.registry.groups()), 2)

    def test_teacher_login_works_once_an_admin_exists(self):
        self.create_studio()
        self.client.post("/logout")
        self.assertEqual(self.client.get("/login?role=teacher").status_code, 200)

    def test_checklist_shows_until_the_first_class_exists(self):
        self.create_studio()
        page = self.client.get("/admin").get_data(as_text=True)
        self.assertIn('class="card onboard"', page)

        group = self.registry.first_group()
        studio = Studio(connect(self.registry.tenant_path(group)))
        try:
            studio.add_class("Morning flow", "2030-01-05 09:00", 6, 60, "Ann", None)
        finally:
            studio.db.close()

        page = self.client.get("/admin").get_data(as_text=True)
        self.assertNotIn('class="card onboard"', page)


if __name__ == "__main__":
    unittest.main()
