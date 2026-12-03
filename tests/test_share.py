"""Desktop launcher helpers and the LAN sharing screen."""
import json
import os
import re
import shutil
import socket
import tempfile
import unittest

from studiobook import desktop, netinfo
from studiobook.app import create_app


class NetInfoTests(unittest.TestCase):
    def test_loopback_and_link_local_are_not_shareable(self):
        for ip in ("127.0.0.1", "169.254.3.4", "0.0.0.0", "", None):
            self.assertFalse(netinfo.is_usable(ip))
        self.assertTrue(netinfo.is_usable("192.168.1.5"))

    def test_share_links_carry_the_port(self):
        for link in netinfo.share_links(5123):
            self.assertTrue(link.startswith("http://"), link)
            self.assertTrue(link.endswith(":5123"), link)


class LauncherTests(unittest.TestCase):
    def test_a_taken_port_is_not_reported_free(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen(1)
            busy = sock.getsockname()[1]
            self.assertFalse(desktop.port_free(busy, "127.0.0.1"))
            self.assertNotEqual(desktop.choose_port(busy, "127.0.0.1", tries=4), busy)


class ShareScreenTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.app = create_app(os.path.join(self.folder, "studio.db"), admin_password="secret")
        self.client = self.app.test_client()
        self.sign_in()

    def sign_in(self):
        html = self.client.get("/login").get_data(as_text=True)
        token = re.search(r'name="csrf"\s+value="([^"]+)"', html).group(1)
        self.client.post("/login", data={"role": "teacher", "email": "admin@local",
                                         "password": "secret", "csrf": token})

    def test_healthz_identifies_the_app(self):
        payload = json.loads(self.client.get("/healthz").get_data(as_text=True))
        self.assertEqual(payload["app"], "studiobook")
        self.assertIn("lan", payload)
        self.assertIn("version", payload)

    def test_local_mode_explains_how_to_switch_on_lan(self):
        page = self.client.get("/admin/settings").get_data(as_text=True)
        self.assertNotIn('class="shareqr"', page)
        self.assertIn("start-lan.bat", page)

    def test_lan_mode_shows_a_scannable_code(self):
        self.app.config["LAN_MODE"] = True
        self.app.config["PORT"] = 5000
        page = self.client.get("/admin/settings").get_data(as_text=True)
        self.assertIn('class="shareqr"', page)
        self.assertIn(":5000/login", page)
        self.assertIn("<svg", page)

    def test_share_page_requires_a_teacher_session(self):
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get("/admin/share").status_code, 302)

    def test_share_page_renders_the_address(self):
        self.app.config["LAN_MODE"] = True
        self.app.config["PORT"] = 5000
        page = self.client.get("/admin/share")
        self.assertEqual(page.status_code, 200)
        body = page.get_data(as_text=True)
        self.assertIn(":5000/login", body)
        self.assertIn("sharepage", body)


if __name__ == "__main__":
    unittest.main()
