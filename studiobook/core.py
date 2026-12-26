"""Business logic for studiobook. No web code in here, so it is easy to test."""
import csv
import json
import os
import io
import re
import secrets
import sqlite3
import threading
from datetime import date, datetime, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

FMT = "%Y-%m-%d %H:%M"
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to avoid mix-ups
HASH_METHOD = "pbkdf2:sha256:100000"
STATUSES = ("booked", "attended", "no_show")
KINDS = ("pack", "unlimited", "dropin")
METHODS = ("cash", "transfer", "card", "other")
DEFAULT_COLOR = "#0f766e"
# "leave this field alone" marker for update_* methods — None is a real value (clearing a field)
KEEP = object()
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
MEMBER_COLS = "id, name, email, credits AS legacy_credits, phone, notes, created_at"
COUNTS = """
    (SELECT COUNT(*) FROM bookings b WHERE b.class_id = c.id) AS booked,
    (SELECT COUNT(*) FROM bookings b WHERE b.class_id = c.id AND b.status = 'attended') AS attended,
    (SELECT COUNT(*) FROM bookings b WHERE b.class_id = c.id AND b.status = 'no_show') AS no_show,
    (SELECT COUNT(*) FROM waitlist w WHERE w.class_id = c.id) AS waitlist_size
"""
CLASS_SELECT = f"SELECT c.*, t.color AS color, t.name AS type_name, {COUNTS} FROM classes c LEFT JOIN class_types t ON t.id = c.type_id"


def parse_dt(value):
    """Accept 'YYYY-MM-DD HH:MM' or 'YYYY-MM-DDTHH:MM'; return a datetime or None."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip().replace("T", " ")[:16], FMT)
    except ValueError:
        return None


def err(message, status, code="error", **extra):
    return {"error": message, "code": code, **extra}, status


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


class Studio:
    def __init__(self, db, now=None):
        self.db = db
        self.now = now or datetime.now
        self.lock = threading.RLock()
        self._failed_logins = {}
        # who is acting right now: set per request by the web layer, read by audit()
        self._who = threading.local()

    # ---------------------------------------------------------------- helpers
    def set_actor(self, actor):
        """Name the person behind the next writes, so the audit trail is readable."""
        self._who.actor = (actor or "").strip()

    def audit(self, action, target="", detail="", ref=0, amount=0):
        """Append one line to the audit trail. Safe to call while holding the lock."""
        actor = getattr(self._who, "actor", "") or "system"
        with self.lock:
            self.db.execute(
                "INSERT INTO audit_log (actor, action, target, detail, ref, amount, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (actor, action, str(target), str(detail), int(ref or 0), int(amount or 0), self._stamp()))
            self.db.commit()

    def undo_audit(self, entry_id):
        """Reverse one of the two money-ish actions: a sale, or credits added by hand."""
        entry = self.row("SELECT * FROM audit_log WHERE id = ?", (entry_id,))
        if entry is None:
            return err("entry not found", 404, "e_not_found")
        if self.row("SELECT 1 FROM audit_log WHERE action = 'undo' AND ref = ?", (entry_id,)):
            return err("this entry was already undone", 409, "e_already_undone")
        if entry["action"] in ("sale", "credit_add") and entry["ref"]:
            # both created exactly one pack; voiding it is the honest inverse
            result = self.void_purchase(entry["ref"])
        else:
            return err("this kind of entry cannot be undone", 400, "e_not_undoable")
        if result[1] < 400:
            self.audit("undo", entry["target"], "reversed #%d (%s)" % (entry_id, entry["action"]), ref=entry_id)
        return result

    def audit_log(self, limit=200, offset=0, actor=None, action=None):
        where, params = [], []
        if actor:
            where.append("actor = ?")
            params.append(actor)
        if action:
            where.append("action = ?")
            params.append(action)
        sql = "SELECT * FROM audit_log" + (" WHERE " + " AND ".join(where) if where else "")
        sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
        params += [limit, offset]
        return self.rows(sql, params)

    def audit_total(self, actor=None, action=None):
        where, params = [], []
        if actor:
            where.append("actor = ?")
            params.append(actor)
        if action:
            where.append("action = ?")
            params.append(action)
        sql = "SELECT COUNT(*) AS n FROM audit_log" + (" WHERE " + " AND ".join(where) if where else "")
        row = self.row(sql, params)
        return int(row["n"]) if row else 0

    def audit_actions(self):
        return [r["action"] for r in self.rows("SELECT DISTINCT action FROM audit_log ORDER BY action")]

    def audit_actors(self):
        return [r["actor"] for r in self.rows("SELECT DISTINCT actor FROM audit_log ORDER BY actor")]

    # -------------------------------------------------------------- notices
    def _drop_soon_notices(self, booking_ids):
        """A reminder for a time that no longer holds is worse than no reminder."""
        ids = [int(i) for i in booking_ids if i]
        if not ids:
            return
        marks = ",".join("?" * len(ids))
        self.db.execute(f"DELETE FROM notices WHERE kind = 'soon' AND ref IN ({marks})", tuple(ids))

    def _notice(self, member_id, kind, ref=0, extra=""):
        """Leave a notice for a member. Silently ignores duplicates, so it is safe to call often."""
        member = None
        with self.lock:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO notices (member_id, kind, ref, extra, created_at) VALUES (?, ?, ?, ?, ?)",
                (member_id, kind, int(ref or 0), str(extra), self._stamp()))
            self.db.commit()
            created = cur.rowcount > 0
            if created and kind == "promo":
                member = self.db.execute("SELECT name, email FROM members WHERE id = ?", (member_id,)).fetchone()
        if created and kind == "promo" and member is not None:
            # a freed seat is time-sensitive: post it as well, if a mail server is set up
            try:
                payload = json.loads(extra)
            except (TypeError, ValueError):
                payload = {}
            self.mail(member["email"], f"Seat available: {payload.get('title', '')}",
                      f"{member['name']}, a seat opened up for {payload.get('title', '')} on {payload.get('at', '')}.\n"
                      "You have been moved off the waitlist.")
        return created

    @staticmethod
    def mail(to_addr, subject, body):
        """Send one plain-text mail. Does nothing unless STUDIOBOOK_SMTP_HOST is set."""
        host = os.environ.get("STUDIOBOOK_SMTP_HOST")
        if not host or not to_addr:
            return False
        import smtplib
        from email.message import EmailMessage

        msg = EmailMessage()
        msg["From"] = os.environ.get("STUDIOBOOK_SMTP_FROM", "studio@localhost")
        msg["To"] = to_addr
        msg["Subject"] = subject
        msg.set_content(body)
        try:
            port = int(os.environ.get("STUDIOBOOK_SMTP_PORT", "587"))
            with smtplib.SMTP(host, port, timeout=6) as smtp:
                if os.environ.get("STUDIOBOOK_SMTP_TLS", "1") == "1":
                    smtp.starttls()
                user = os.environ.get("STUDIOBOOK_SMTP_USER")
                if user:
                    smtp.login(user, os.environ.get("STUDIOBOOK_SMTP_PASSWORD", ""))
                smtp.send_message(msg)
            return True
        except Exception:
            return False

    def notices(self, member_id, limit=40):
        rows = self.rows(
            "SELECT * FROM notices WHERE member_id = ? ORDER BY id DESC LIMIT ?", (member_id, limit))
        for n in rows:
            try:
                n["data"] = json.loads(n["extra"]) if n["extra"] else {}
            except (TypeError, ValueError):
                n["data"] = {}
            n["unread"] = not n["read_at"]
        return rows

    def unread_notices(self, member_id):
        row = self.row("SELECT COUNT(*) AS n FROM notices WHERE member_id = ? AND read_at = ''", (member_id,))
        return int(row["n"]) if row else 0

    def mark_notices_read(self, member_id):
        with self.lock:
            self.db.execute("UPDATE notices SET read_at = ? WHERE member_id = ? AND read_at = ''",
                            (self._stamp(), member_id))
            self.db.commit()
        return {"ok": True}, 200

    def _sweep_notices(self, member_id, plans, my_bookings, force=False):
        """Create the notices that follow from the current state. Called whenever a member looks.

        Everything is keyed so a second visit does not pile up duplicates, and the
        per-member date stamp keeps a busy page from writing to the database on
        every single load — the background sweep is what makes it timely.
        """
        today = self.today().isoformat()
        if not force:
            row = self.row("SELECT last_swept FROM members WHERE id = ?", (member_id,))
            if row is not None and row["last_swept"] == today:
                return
        soon = self.now() + timedelta(hours=26)
        for p in plans:
            if p.get("expiring_soon"):
                self._notice(member_id, "expiry", p["id"], json.dumps(
                    {"name": p["name"], "date": p["expires_on"] or "", "days": p["days_left"]},
                    ensure_ascii=False))
        for b in my_bookings:
            start = parse_dt(b["starts_at"])
            if start and self.now() <= start <= soon:
                self._notice(member_id, "soon", b["booking_id"], json.dumps(
                    {"title": b["title"], "at": b["starts_at"]}, ensure_ascii=False))
        with self.lock:
            self.db.execute("UPDATE members SET last_swept = ? WHERE id = ?", (today, member_id))
            self.db.commit()

    def sweep_all(self):
        """Walk every member's upcoming classes and expiring packs. Run on a timer.

        This is what makes the notices actually timely: without it they only appear
        when a member happens to open the app.
        """
        now = self.now()
        today = self.today()
        horizon = (now + timedelta(hours=26)).strftime(FMT)
        limit = (today + timedelta(days=self.expiry_notice_days())).isoformat()
        upcoming = self.rows(
            """SELECT b.id AS booking_id, b.member_id, c.title, c.starts_at
               FROM bookings b JOIN classes c ON c.id = b.class_id
               WHERE c.starts_at >= ? AND c.starts_at <= ?""",
            (now.strftime(FMT), horizon))
        for b in upcoming:
            self._notice(b["member_id"], "soon", b["booking_id"], json.dumps(
                {"title": b["title"], "at": b["starts_at"]}, ensure_ascii=False))
        expiring = self.rows(
            """SELECT id, member_id, name, expires_on, kind, credits_left FROM purchases
               WHERE status = 'active' AND expires_on IS NOT NULL
                 AND expires_on >= ? AND expires_on <= ?""",
            (today.isoformat(), limit))
        for p in expiring:
            if p["kind"] != "unlimited" and (p["credits_left"] or 0) <= 0:
                continue
            days = (date.fromisoformat(p["expires_on"]) - today).days
            self._notice(p["member_id"], "expiry", p["id"], json.dumps(
                {"name": p["name"] or "", "date": p["expires_on"], "days": days}, ensure_ascii=False))
        delivered = self.deliver_outbox()
        # once a month, on the first sweep after the month turns, post the summary
        digest = False
        last_month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        if self.setting("digest_sent", "") != last_month and self.webhook_config()[0]:
            try:
                # a month where nothing happened is not worth a message
                quiet = self.report(last_month)
                if quiet["classes"] or quiet["sales_count"]:
                    digest, _month = self.send_monthly_digest(last_month)
                else:
                    self._set_setting("digest_sent", last_month)
            except Exception:
                digest = False
        return {"upcoming": len(upcoming), "expiring": len(expiring), "delivered": delivered, "digest": digest}

    # ----------------------------------------------------------- outbound
    # The bell only works while someone is looking. A studio wants the reminder
    # on the phone, so the same notices can also leave by mail or by webhook
    # (WeCom / DingTalk / Feishu bots and most SMS gateways accept one).
    def webhook_config(self):
        """Where reminders leave by webhook. Settings first, environment as the fallback."""
        url = (self.setting("notify_webhook", "") or os.environ.get("STUDIOBOOK_WEBHOOK_URL", "")).strip()
        kind = (self.setting("notify_kind", "") or os.environ.get("STUDIOBOOK_WEBHOOK_KIND", "json")).strip()
        return url, (kind or "json").lower()

    def save_webhook(self, url, kind="json"):
        url = (url or "").strip()[:400]
        if url and not (url.startswith("http://") or url.startswith("https://")):
            return err("a webhook must start with http:// or https://", 400, "e_webhook_url")
        kind = (kind or "json").strip().lower()
        if kind not in ("json", "wecom"):
            kind = "json"
        with self.lock:
            for key, value in (("notify_webhook", url), ("notify_kind", kind)):
                self.db.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value))
            self.db.commit()
        return {"notify_webhook": url, "notify_kind": kind}, 200

    def send_test_webhook(self, text="StudioBook test"):
        """One message, so the owner can see it land in the group before trusting it."""
        url, kind = self.webhook_config()
        if not url:
            return False
        return self._post_webhook(url, kind, {"kind": "test", "member_name": "", "member_email": "",
                                              "member_phone": ""}, text)

    def _notice_text(self, notice, lang):
        from .i18n import translate

        try:
            extra = json.loads(notice["extra"] or "{}")
        except (TypeError, ValueError):
            extra = {}
        studio = self.studio_name()
        if notice["kind"] == "soon":
            when = extra.get("at", "")
            subject = translate(lang, "mail_soon_subject", title=extra.get("title", ""), when=when[5:16])
            body = translate(lang, "mail_soon_body", studio=studio, title=extra.get("title", ""),
                             when=when[5:16])
        elif notice["kind"] == "expiry":
            subject = translate(lang, "mail_expiry_subject", name=extra.get("name", ""), days=extra.get("days", 0))
            body = translate(lang, "mail_expiry_body", studio=studio, name=extra.get("name", ""),
                             days=extra.get("days", 0), date=extra.get("date", ""))
        elif notice["kind"] == "moved":
            subject = translate(lang, "mail_moved_subject", title=extra.get("title", ""),
                                when=(extra.get("at") or "")[5:16])
            body = translate(lang, "mail_moved_body", studio=studio, title=extra.get("title", ""),
                             old=(extra.get("old") or "")[5:16], when=(extra.get("at") or "")[5:16])
        elif notice["kind"] == "cancelled":
            subject = translate(lang, "mail_cancelled_subject", title=extra.get("title", ""))
            body = translate(lang, "mail_cancelled_body", studio=studio, title=extra.get("title", ""),
                             when=(extra.get("at") or "")[5:16])
        elif notice["kind"] == "promoted":
            subject = translate(lang, "mail_promoted_subject", title=extra.get("title", ""))
            body = translate(lang, "mail_promoted_body", studio=studio, title=extra.get("title", ""),
                             when=(extra.get("at") or "")[5:16])
        else:
            subject = studio
            body = studio
        return subject, body

    def _post_webhook(self, url, kind, notice, text):
        """POST one notice. ``kind="wecom"`` speaks the WeCom group-bot shape."""
        import urllib.request

        if kind == "wecom":
            payload = {"msgtype": "text", "text": {"content": text}}
        else:
            payload = {"app": "studiobook", "event": "notice", "kind": notice["kind"],
                       "studio": self.studio_name(), "member": notice.get("member_name", ""),
                       "email": notice.get("member_email", ""), "phone": notice.get("member_phone", ""),
                       "text": text}
        request = urllib.request.Request(
            url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=4) as response:
                return 200 <= response.status < 300
        except Exception:
            return False

    def deliver_outbox(self, limit=20, max_age_days=3):
        """Send notices that have not left yet. Best effort: a dead webhook never breaks a page."""
        since = (self.now() - timedelta(days=max_age_days)).strftime("%Y-%m-%d %H:%M:%S")
        rows = self.rows(
            """SELECT n.id, n.kind, n.extra, n.member_id, m.name AS member_name,
                      m.email AS member_email, m.phone AS member_phone
               FROM notices n JOIN members m ON m.id = n.member_id
               WHERE n.sent_at = '' AND n.created_at >= ? ORDER BY n.id LIMIT ?""", (since, limit))
        if not rows:
            return {"sent": 0, "failed": 0}
        smtp = bool(os.environ.get("STUDIOBOOK_SMTP_HOST"))
        hook, hook_kind = self.webhook_config()
        if not smtp and not hook:
            return {"sent": 0, "failed": 0, "configured": False}
        lang = os.environ.get("STUDIOBOOK_OUTBOX_LANG", "zh-Hans")
        sent = failed = 0
        for row in rows:
            subject, text = self._notice_text(row, lang)
            ok = False
            if smtp and row["member_email"]:
                ok = mail(row["member_email"], subject, text) or ok
            if hook:
                ok = self._post_webhook(hook, hook_kind, row, text) or ok
            if ok:
                with self.lock:
                    self.db.execute("UPDATE notices SET sent_at = ? WHERE id = ?", (self._stamp(), row["id"]))
                    self.db.commit()
                sent += 1
            else:
                failed += 1
        return {"sent": sent, "failed": failed, "configured": True}


    def rows(self, sql, params=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, params).fetchall()]

    def row(self, sql, params=()):
        found = self.rows(sql, params)
        return found[0] if found else None

    def today(self):
        return self.now().date()

    def _stamp(self):
        return self.now().strftime("%Y-%m-%d %H:%M:%S")

    def _log(self, member_id, delta, reason, note=""):
        self.db.execute(
            "INSERT INTO credit_log (member_id, delta, reason, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (member_id, delta, reason, note, self._stamp()),
        )

    def _taken(self, class_id):
        return self.db.execute("SELECT COUNT(*) FROM bookings WHERE class_id = ?", (class_id,)).fetchone()[0]

    def _started(self, cls):
        start = parse_dt(cls["starts_at"])
        return start is not None and start <= self.now()

    # --------------------------------------------------------------- settings
    def setting(self, key, default=""):
        found = self.row("SELECT value FROM settings WHERE key = ?", (key,))
        return found["value"] if found else default

    def _set_setting(self, key, value):
        with self.lock:
            self.db.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)))
            self.db.commit()

    def _int_setting(self, key, default):
        try:
            return max(0, int(self.setting(key, str(default))))
        except ValueError:
            return default

    def cutoff_hours(self):
        return self._int_setting("cancel_cutoff_hours", 0)

    def promote_cutoff_hours(self):
        """Stop pulling people off the waitlist this close to the start; the desk can still add by hand."""
        return self._int_setting("promote_cutoff_hours", 0)

    def window_days(self):
        return self._int_setting("booking_window_days", 30) or 30

    def studio_name(self):
        return self.setting("studio_name", "") or "studiobook"

    def currency(self):
        return self.setting("currency", "$")

    def save_settings(self, studio_name, cutoff, window_days=None, currency=None, address=None,
                      promote_cutoff=None, festival_decor=None):
        window_days = self.window_days() if window_days is None else window_days
        if not is_int(cutoff) or not 0 <= cutoff <= 168:
            return err("cancel cutoff must be between 0 and 168 hours", 400, "e_cutoff")
        if not is_int(window_days) or not 1 <= window_days <= 365:
            return err("booking window must be between 1 and 365 days", 400, "e_window_setting")
        values = (("studio_name", (studio_name or "").strip()[:60]), ("cancel_cutoff_hours", str(cutoff)),
                  ("booking_window_days", str(window_days)),
                  ("currency", (self.currency() if currency is None else currency).strip()[:6]),
                  ("studio_address", (self.setting("studio_address", "") if address is None
                                      else address).strip()[:120]),
                  ("promote_cutoff_hours", str(self.promote_cutoff_hours() if promote_cutoff is None
                                               else promote_cutoff)),
                  ("festival_decor", "1" if (festival_decor if festival_decor is not None
                                             else self.setting("festival_decor", "1") != "0") else "0"))
        with self.lock:
            for key, value in values:
                self.db.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, value),
                )
            self.db.commit()
        return {k: v for k, v in values}, 200

    # --------------------------------------------------- credits and purchases
    def balances(self, on=None):
        """member_id -> {credits, unlimited, until, expires}: what each member can use on a given day."""
        on = on or self.today().isoformat()
        out = {}
        with self.lock:
            found = self.db.execute(
                """SELECT member_id, kind, credits_left, expires_on FROM purchases
                   WHERE status = 'active' AND starts_on <= ? AND (expires_on IS NULL OR expires_on >= ?)""",
                (on, on),
            ).fetchall()
        for r in found:
            b = out.setdefault(r["member_id"], {"credits": 0, "unlimited": False, "until": None, "expires": None})
            if r["kind"] == "unlimited":
                b["unlimited"] = True
                if r["expires_on"] and (b["until"] is None or r["expires_on"] > b["until"]):
                    b["until"] = r["expires_on"]
            elif r["credits_left"] > 0:
                b["credits"] += r["credits_left"]
                if r["expires_on"] and (b["expires"] is None or r["expires_on"] < b["expires"]):
                    b["expires"] = r["expires_on"]
        return out

    @staticmethod
    def _with_balance(member, balance):
        member.update(balance or {"credits": 0, "unlimited": False, "until": None, "expires": None})
        return member

    def _pick_purchase(self, member_id, day):
        """The purchase a booking on `day` is paid with: memberships first, then the pack that expires soonest."""
        return self.db.execute(
            """SELECT * FROM purchases WHERE member_id = ? AND status = 'active' AND starts_on <= ?
                 AND (expires_on IS NULL OR expires_on >= ?) AND (kind = 'unlimited' OR credits_left > 0)
               ORDER BY CASE kind WHEN 'unlimited' THEN 0 ELSE 1 END, expires_on IS NULL, expires_on, id""",
            (member_id, day, day),
        ).fetchone()

    def _charge(self, member_id, day):
        """Use one credit (or a membership day). Returns the purchase row, or None if the member has nothing to pay with."""
        purchase = self._pick_purchase(member_id, day)
        if purchase is None:
            return None
        if purchase["kind"] != "unlimited":
            self.db.execute("UPDATE purchases SET credits_left = credits_left - 1 WHERE id = ?", (purchase["id"],))
        return purchase

    def preview_charge(self, member_id, day):
        """What a booking on `day` would spend, without spending anything.

        Same rule as _charge: memberships first, then the pack that expires soonest.
        """
        purchase = self._pick_purchase(member_id, day)
        if purchase is None:
            return None
        return {"name": purchase["name"] or "", "kind": purchase["kind"],
                "credits_left": purchase["credits_left"], "expires_on": purchase["expires_on"] or ""}

    def _refund(self, member_id, purchase_id, reason):
        purchase = self.db.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone() if purchase_id else None
        if purchase is not None and purchase["kind"] == "unlimited":
            self._log(member_id, 0, reason, purchase["name"])
        elif purchase is not None:
            self.db.execute("UPDATE purchases SET credits_left = credits_left + 1 WHERE id = ?", (purchase_id,))
            self._log(member_id, 1, reason)
        else:  # booked before purchases existed: hand the credit back as a small pack
            self.db.execute(
                "INSERT INTO purchases (member_id, name, kind, credits_total, credits_left, starts_on, method, created_at) "
                "VALUES (?, 'Refund', 'pack', 1, 1, '2000-01-01', 'adjust', ?)", (member_id, self._stamp()))
            self._log(member_id, 1, reason)

    def _grant(self, member_id, name, kind, credits, price, start, expires, method, note, plan_id=None):
        cur = self.db.execute(
            "INSERT INTO purchases (member_id, plan_id, name, kind, price, credits_total, credits_left, starts_on, "
            "expires_on, method, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (member_id, plan_id, name, kind, price, credits, credits, start, expires, method, note, self._stamp()),
        )
        return cur.lastrowid

    # ------------------------------------------------------------------ plans
    def list_plans(self, active_only=False):
        return self.rows("SELECT * FROM plans" + (" WHERE active = 1" if active_only else "") + " ORDER BY active DESC, price, id")

    def save_plan(self, plan_id, name, kind, credits, valid_days, price, active=True):
        name = name.strip() if isinstance(name, str) else ""
        if kind == "dropin":
            credits = 1
        if kind == "unlimited":
            credits = 0
        if (not name or kind not in KINDS or not is_int(credits) or not is_int(valid_days) or not is_int(price)
                or price < 0 or valid_days < 0 or (kind == "pack" and credits < 1)
                or (kind == "unlimited" and valid_days < 1)):
            return err("plan needs a name, a type, a price and, for memberships, a length in days", 400, "e_plan_invalid")
        with self.lock:
            if plan_id:
                cur = self.db.execute("UPDATE plans SET name=?, kind=?, credits=?, valid_days=?, price=?, active=? WHERE id=?",
                                      (name, kind, credits, valid_days, price, 1 if active else 0, plan_id))
                if cur.rowcount == 0:
                    return err("plan not found", 404, "e_not_found")
            else:
                cur = self.db.execute("INSERT INTO plans (name, kind, credits, valid_days, price, active) VALUES (?, ?, ?, ?, ?, ?)",
                                      (name, kind, credits, valid_days, price, 1 if active else 0))
                plan_id = cur.lastrowid
            self.db.commit()
        return self.row("SELECT * FROM plans WHERE id = ?", (plan_id,)), 200

    def sell_plan(self, member_id, plan_id, method="cash", price=None, note="", start=None):
        plan = self.row("SELECT * FROM plans WHERE id = ?", (plan_id,))
        if plan is None or self.member(member_id) is None:
            return err("member or plan not found", 404, "e_not_found")
        if method not in METHODS or (price is not None and (not is_int(price) or price < 0)):
            return err("choose a payment method and a price of 0 or more", 400, "e_sale_invalid")
        start_day = parse_dt(f"{start} 00:00").date() if start else self.today()
        expires = (start_day + timedelta(days=plan["valid_days"])).isoformat() if plan["valid_days"] else None
        with self.lock:
            purchase_id = self._grant(member_id, plan["name"], plan["kind"], plan["credits"],
                                      plan["price"] if price is None else price, start_day.isoformat(), expires,
                                      method, str(note or "").strip(), plan["id"])
            self._log(member_id, plan["credits"] if plan["kind"] != "unlimited" else 0, "purchase", plan["name"])
            self.db.commit()
        self.audit("sale", f"member {member_id}",
                   f"{plan['name']} · {plan['price'] if price is None else price} · {method}",
                   ref=purchase_id, amount=plan["price"] if price is None else price)
        return {"id": purchase_id, "name": plan["name"], "expires_on": expires}, 201

    def void_purchase(self, purchase_id):
        """Cancel a sale (for example a mistake or a refund). The remaining credits are removed."""
        with self.lock:
            found = self.db.execute("SELECT * FROM purchases WHERE id = ? AND status = 'active'", (purchase_id,)).fetchone()
            if found is None:
                return err("sale not found", 404, "e_not_found")
            self.db.execute("UPDATE purchases SET status = 'void', credits_left = 0 WHERE id = ?", (purchase_id,))
            if found["credits_left"]:
                self._log(found["member_id"], -found["credits_left"], "sale_voided", found["name"])
            self.db.commit()
        self.audit("sale_void", f"member {found['member_id']}", f"{found['name']} · left {found['credits_left']}",
                   ref=purchase_id)
        return {"id": purchase_id}, 200

    def list_purchases(self, member_id):
        return self.rows("SELECT * FROM purchases WHERE member_id = ? ORDER BY id DESC", (member_id,))

    # ------------------------------------------------------- pay at the desk
    # Most small studios take money on a personal WeChat/Alipay QR code, not
    # through a merchant API. So the app shows the code, the member says "paid",
    # and the teacher confirms — no credentials, no gateway, no reconciliation.
    def set_pay_qr(self, filename):
        with self.lock:
            self.db.execute(
                "INSERT INTO settings (key, value) VALUES ('pay_qr', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ((filename or "").strip(),))
            self.db.commit()
        return {"pay_qr": (filename or "").strip()}, 200

    def pay_qr(self):
        return self.setting("pay_qr", "")

    def request_payment(self, member_id, plan_id, note=""):
        plan = self.row("SELECT * FROM plans WHERE id = ? AND active = 1", (plan_id,))
        if plan is None:
            return err("plan not found", 404, "e_not_found")
        if self.member(member_id) is None:
            return err("member not found", 404, "e_not_found")
        waiting = self.row(
            "SELECT * FROM payment_requests WHERE member_id = ? AND plan_id = ? AND status = 'pending'",
            (member_id, plan_id))
        if waiting:
            return err("you already have a request waiting for confirmation", 409, "e_pay_pending")
        with self.lock:
            cur = self.db.execute(
                "INSERT INTO payment_requests (member_id, plan_id, amount, note, status, created_at) "
                "VALUES (?, ?, ?, ?, 'pending', ?)",
                (member_id, plan_id, plan["price"], str(note or "").strip()[:200], self._stamp()))
            self.db.commit()
        self.audit("pay_request", f"member {member_id}", f"{plan['name']} · {plan['price']}", ref=cur.lastrowid,
                   amount=plan["price"])
        self._notify_payment(plan, self.member(member_id)["name"])
        return {"id": cur.lastrowid, "plan": plan["name"], "amount": plan["price"]}, 201

    def _notify_payment(self, plan, member_name):
        """Tell the owner's phone, not just the dashboard, that money is waiting.

        Fire and forget: the student's page must not wait for a group bot.
        """
        url, kind = self.webhook_config()
        if not url:
            return
        from .i18n import translate

        lang = os.environ.get("STUDIOBOOK_OUTBOX_LANG", "zh-Hans")
        text = translate(lang, "notify_pay_text", studio=self.studio_name(), member=member_name,
                         plan=plan["name"], amount=plan["price"])
        payload = {"kind": "payment", "member_name": member_name, "member_email": "", "member_phone": ""}
        threading.Thread(target=self._post_webhook, args=(url, kind, payload, text), daemon=True).start()

    def payments(self, status=None):
        sql = """SELECT r.*, m.name AS member_name, m.email AS member_email, m.phone AS member_phone,
                        p.name AS plan_name, p.kind AS plan_kind
                 FROM payment_requests r
                 JOIN members m ON m.id = r.member_id
                 JOIN plans p ON p.id = r.plan_id"""
        params = ()
        if status:
            sql += " WHERE r.status = ?"
            params = (status,)
        return self.rows(sql + " ORDER BY r.id DESC", params)

    def my_payments(self, member_id):
        return self.rows("SELECT * FROM payment_requests WHERE member_id = ? ORDER BY id DESC LIMIT 10",
                         (member_id,))

    def restore_snapshot(self, path):
        """Put a snapshot back into the live database.

        Copies page by page through SQLite's own API instead of swapping the file,
        so the connection the app is already using stays valid. The caller is
        responsible for taking a safety copy first.
        """
        from .db import ensure_schema

        if not os.path.exists(path):
            return err("snapshot not found", 404, "e_not_found")
        with self.lock:
            source = sqlite3.connect(path)
            try:
                source.backup(self.db)
            finally:
                source.close()
            # an old snapshot is missing whatever columns were added since
            ensure_schema(self.db)
        self.audit("restore", "database", os.path.basename(path))
        return {"restored": os.path.basename(path)}, 200

    def db_size(self):
        """Bytes on disk, for the status line in Settings."""
        found = self.row("PRAGMA database_list")
        path = (found or {}).get("file", "")
        try:
            return os.path.getsize(path) if path else 0
        except OSError:
            return 0

    def pending_payment_count(self):
        return self.row("SELECT COUNT(*) AS n FROM payment_requests WHERE status = 'pending'")["n"]

    def confirm_payment(self, request_id, actor="teacher"):
        """Money arrived: sell the plan and close the request in one go."""
        found = self.row("SELECT * FROM payment_requests WHERE id = ?", (request_id,))
        if found is None:
            return err("request not found", 404, "e_not_found")
        if found["status"] != "pending":
            return err("this request was already handled", 409, "e_pay_done")
        result = self.sell_plan(found["member_id"], found["plan_id"], method="transfer",
                                note=f"online #{request_id}")
        if result[1] >= 400:
            return result
        with self.lock:
            self.db.execute(
                "UPDATE payment_requests SET status = 'confirmed', handled_at = ?, handled_by = ? WHERE id = ?",
                (self._stamp(), actor, request_id))
            self.db.commit()
        self.audit("pay_confirm", f"member {found['member_id']}", f"request {request_id} · {found['amount']}",
                   ref=request_id, amount=found["amount"])
        return {"id": request_id, "purchase": result[0]["id"]}, 200

    def reject_payment(self, request_id, actor="teacher", reason=""):
        found = self.row("SELECT * FROM payment_requests WHERE id = ?", (request_id,))
        if found is None:
            return err("request not found", 404, "e_not_found")
        if found["status"] != "pending":
            return err("this request was already handled", 409, "e_pay_done")
        with self.lock:
            self.db.execute(
                "UPDATE payment_requests SET status = 'rejected', handled_at = ?, handled_by = ?, note = ? WHERE id = ?",
                (self._stamp(), actor, str(reason or "").strip()[:200], request_id))
            self.db.commit()
        self.audit("pay_reject", f"member {found['member_id']}", f"request {request_id}", ref=request_id)
        return {"id": request_id}, 200

    # ---------------------------------------------------------------- members
    def _new_code(self):
        return "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))

    def add_member(self, name, email, credits=0, phone="", notes=""):
        name = name.strip() if isinstance(name, str) else name
        email = email.strip().lower() if isinstance(email, str) else email
        if (not isinstance(name, str) or not name or not isinstance(email, str) or "@" not in email
                or not is_int(credits) or credits < 0):
            return err("name, a valid email and a non-negative integer credits are required", 400, "e_member_invalid")
        code = self._new_code()
        with self.lock:
            try:
                cur = self.db.execute(
                    "INSERT INTO members (name, email, credits, phone, notes, code_hash, created_at) "
                    "VALUES (?, ?, 0, ?, ?, ?, ?)",
                    (name, email, str(phone or "").strip(), str(notes or "").strip(),
                     generate_password_hash(code, method=HASH_METHOD), self._stamp()),
                )
            except sqlite3.IntegrityError:
                self.db.rollback()
                return err("email already registered", 409, "e_email_taken")
            if credits:
                self._grant(cur.lastrowid, "Starting credits", "pack", credits, 0, "2000-01-01", None, "adjust", "")
                self._log(cur.lastrowid, credits, "initial")
            self.db.commit()
        return {"id": cur.lastrowid, "name": name, "email": email, "credits": credits, "access_code": code}, 201

    def member(self, member_id):
        found = self.row(f"SELECT {MEMBER_COLS} FROM members WHERE id = ?", (member_id,))
        if found is None:
            return None
        return self._with_balance(found, self.balances().get(member_id))

    def update_member(self, member_id, name, phone, notes):
        name = name.strip() if isinstance(name, str) else ""
        if not name:
            return err("name is required", 400, "e_name")
        with self.lock:
            cur = self.db.execute("UPDATE members SET name = ?, phone = ?, notes = ? WHERE id = ?",
                                  (name, str(phone or "").strip(), str(notes or "").strip(), member_id))
            self.db.commit()
        if cur.rowcount == 0:
            return err("member not found", 404, "e_not_found")
        return self.member(member_id), 200

    def update_profile(self, member_id, name, phone):
        """What a member may change about themselves (not the studio's private notes)."""
        current = self.member(member_id)
        if current is None:
            return err("member not found", 404, "e_not_found")
        return self.update_member(member_id, name, phone, current["notes"])

    def add_credits(self, member_id, amount, note=""):
        """Give a member extra credits by hand (a gift, a correction). Sell a plan to record a payment."""
        if not is_int(amount) or amount <= 0:
            return err("amount must be a positive integer", 400, "e_amount")
        if self.member(member_id) is None:
            return err("member not found", 404, "e_not_found")
        with self.lock:
            # no name: the card renders a translated label instead of a log reason
            purchase_id = self._grant(member_id, "", "pack", amount, 0, "2000-01-01", None, "adjust", note)
            self._log(member_id, amount, "admin_add", note)
            self.db.commit()
        # ref points at the pack it created, so undoing it voids exactly that pack
        self.audit("credit_add", f"member {member_id}", f"+{amount} {note}".strip(),
                   ref=purchase_id, amount=amount)
        return self.member(member_id), 200

    def reset_code(self, member_id):
        code = self._new_code()
        with self.lock:
            cur = self.db.execute("UPDATE members SET code_hash = ? WHERE id = ?",
                                  (generate_password_hash(code, method=HASH_METHOD), member_id))
            self.db.commit()
        if cur.rowcount == 0:
            return err("member not found", 404, "e_not_found")
        return {"access_code": code}, 200

    def set_password(self, member_id, new_password):
        if not isinstance(new_password, str) or len(new_password) < 6:
            return err("password must have at least 6 characters", 400, "e_password")
        with self.lock:
            cur = self.db.execute("UPDATE members SET code_hash = ? WHERE id = ?",
                                  (generate_password_hash(new_password, method=HASH_METHOD), member_id))
            self.db.commit()
        if cur.rowcount == 0:
            return err("member not found", 404, "e_not_found")
        return {}, 200

    def login_member(self, email, code):
        """Return (member_id or None, 'ok' | 'bad' | 'locked'). Five wrong tries lock an email for 10 minutes."""
        key = (email or "").strip().lower()
        now = self.now()
        typed = (code or "").strip()
        with self.lock:
            recent = [t for t in self._failed_logins.get(key, []) if now - t < timedelta(minutes=10)]
            if len(recent) >= 5:
                return None, "locked"
            found = self.db.execute("SELECT id, code_hash FROM members WHERE email = ?", (key,)).fetchone()
            if found and found["code_hash"] and (check_password_hash(found["code_hash"], typed)
                                                 or check_password_hash(found["code_hash"], typed.upper())):
                self._failed_logins.pop(key, None)
                return found["id"], "ok"
            recent.append(now)
            self._failed_logins[key] = recent
        return None, "bad"

    def list_members(self, search="", flt="all"):
        like = f"%{search.strip()}%"
        today = self.today()
        now_s = self.now().strftime(FMT)
        found = self.rows(
            """SELECT m.id, m.name, m.email, m.phone, m.created_at,
                      (SELECT COUNT(*) FROM bookings b JOIN classes c ON c.id = b.class_id
                       WHERE b.member_id = m.id AND c.starts_at >= ?) AS upcoming,
                      (SELECT MAX(c.starts_at) FROM bookings b JOIN classes c ON c.id = b.class_id
                       WHERE b.member_id = m.id AND b.status = 'attended') AS last_visit,
                      (SELECT COUNT(*) FROM bookings b WHERE b.member_id = m.id AND b.status = 'attended') AS visits
               FROM members m WHERE m.name LIKE ? OR m.email LIKE ? OR m.phone LIKE ? ORDER BY m.name""",
            (now_s, like, like, like),
        )
        balances = self.balances()
        out = []
        for m in found:
            self._with_balance(m, balances.get(m["id"]))
            recent = m["last_visit"] or m["created_at"][:10] or "0000-00-00"
            if flt == "low" and (m["unlimited"] or m["credits"] > 1):
                continue
            if flt == "expiring" and not ((m["expires"] and m["expires"] <= (today + timedelta(days=14)).isoformat())
                                          or (m["until"] and m["until"] <= (today + timedelta(days=14)).isoformat())):
                continue
            if flt == "inactive" and recent[:10] >= (today - timedelta(days=30)).isoformat():
                continue
            if flt == "new" and m["created_at"][:10] < (today - timedelta(days=30)).isoformat():
                continue
            out.append(m)
        return out

    def member_detail(self, member_id):
        member = self.member(member_id)
        if member is None:
            return None
        bookings = self.rows(
            """SELECT b.id, b.status, c.id AS class_id, c.title, c.starts_at FROM bookings b
               JOIN classes c ON c.id = b.class_id WHERE b.member_id = ? ORDER BY c.starts_at DESC""", (member_id,))
        waiting = self.rows(
            """SELECT w.id, c.id AS class_id, c.title, c.starts_at FROM waitlist w
               JOIN classes c ON c.id = w.class_id WHERE w.member_id = ? ORDER BY c.starts_at""", (member_id,))
        log = self.rows("SELECT * FROM credit_log WHERE member_id = ? ORDER BY id DESC LIMIT 100", (member_id,))
        stats = {s: sum(1 for b in bookings if b["status"] == s) for s in STATUSES}
        today = self.today().isoformat()
        purchases = self.list_purchases(member_id)
        for p in purchases:
            p["active_now"] = (p["status"] == "active" and p["starts_on"] <= today and (not p["expires_on"] or p["expires_on"] >= today)
                               and (p["kind"] == "unlimited" or p["credits_left"] > 0))
        return {"member": member, "bookings": bookings, "waiting": waiting, "log": log, "stats": stats, "purchases": purchases}

    # ----------------------------------------------- class types, instructors
    def list_types(self, active_only=False):
        return self.rows("SELECT * FROM class_types" + (" WHERE active = 1" if active_only else "") + " ORDER BY active DESC, name")

    def save_type(self, type_id, name, color, duration, capacity, active=True):
        name = name.strip() if isinstance(name, str) else ""
        if (not name or not isinstance(color, str) or not COLOR_RE.match(color) or not is_int(duration)
                or not 5 <= duration <= 600 or not is_int(capacity) or capacity < 1):
            return err("class type needs a name, a colour, a length and a capacity", 400, "e_type_invalid")
        with self.lock:
            try:
                if type_id:
                    cur = self.db.execute("UPDATE class_types SET name=?, color=?, duration_min=?, capacity=?, active=? WHERE id=?",
                                          (name, color, duration, capacity, 1 if active else 0, type_id))
                    if cur.rowcount == 0:
                        return err("class type not found", 404, "e_not_found")
                else:
                    cur = self.db.execute("INSERT INTO class_types (name, color, duration_min, capacity, active) VALUES (?, ?, ?, ?, ?)",
                                          (name, color, duration, capacity, 1 if active else 0))
                    type_id = cur.lastrowid
                self.db.commit()
            except sqlite3.IntegrityError:
                self.db.rollback()
                return err("a class type with this name already exists", 409, "e_type_exists")
        return self.row("SELECT * FROM class_types WHERE id = ?", (type_id,)), 200

    def list_instructors(self, active_only=False):
        return self.rows("SELECT * FROM instructors" + (" WHERE active = 1" if active_only else "") + " ORDER BY active DESC, name")

    def add_instructor(self, name):
        name = name.strip() if isinstance(name, str) else ""
        if not name:
            return err("name is required", 400, "e_name")
        with self.lock:
            try:
                cur = self.db.execute("INSERT INTO instructors (name) VALUES (?)", (name,))
                self.db.commit()
            except sqlite3.IntegrityError:
                self.db.rollback()
                return err("this instructor already exists", 409, "e_instructor_exists")
        return {"id": cur.lastrowid, "name": name}, 201

    def toggle_instructor(self, instructor_id):
        with self.lock:
            cur = self.db.execute("UPDATE instructors SET active = 1 - active WHERE id = ?", (instructor_id,))
            self.db.commit()
        return ({}, 200) if cur.rowcount else err("instructor not found", 404, "e_not_found")

    # ---------------------------------------------------------------- classes
    @staticmethod
    def _class_problem(title, capacity, duration):
        return (not title or not is_int(capacity) or capacity < 1 or not is_int(duration) or not 5 <= duration <= 600)

    def _type_defaults(self, type_id, title, capacity, duration):
        if type_id:
            t = self.row("SELECT * FROM class_types WHERE id = ?", (type_id,))
            if t:
                return title or t["name"], capacity or t["capacity"], duration or t["duration_min"]
        return title, capacity, duration

    def _conflict(self, starts_at, duration, instructor, exclude_id=None):
        """A class this coach already teaches that overlaps, or None.

        Two classes in different rooms can run at the same time, but one person
        cannot be in two places — that is the mistake worth catching, because it
        only shows up when students arrive.
        """
        coach = (instructor or "").strip()
        start = parse_dt(starts_at)
        if not coach or start is None:
            return None
        end = start + timedelta(minutes=int(duration or 60))
        rows = self.rows(
            "SELECT id, title, starts_at, duration_min FROM classes "
            "WHERE substr(starts_at, 1, 10) = ? AND lower(trim(instructor)) = ?",
            (start.strftime("%Y-%m-%d"), coach.lower()))
        for row in rows:
            if exclude_id and row["id"] == exclude_id:
                continue
            other = parse_dt(row["starts_at"])
            if other is None:
                continue
            if other < end and start < other + timedelta(minutes=int(row["duration_min"] or 60)):
                return row
        return None

    def add_class(self, title, starts_at, capacity, duration=60, instructor="", type_id=None):
        title = title.strip() if isinstance(title, str) else title
        title, capacity, duration = self._type_defaults(type_id, title, capacity, duration)
        start = parse_dt(starts_at)
        if start is None or self._class_problem(title, capacity, duration):
            return err("title, a valid starts_at (YYYY-MM-DD HH:MM) and a positive integer capacity are required",
                       400, "e_class_invalid")
        clash = self._conflict(start.strftime(FMT), duration, instructor)
        if clash:
            return err(f"{instructor} already teaches {clash['title']} at {clash['starts_at'][5:16]}",
                       409, "e_conflict", coach=(instructor or "").strip(),
                       title=clash["title"], when=clash["starts_at"][5:16])
        with self.lock:
            cur = self.db.execute(
                "INSERT INTO classes (title, starts_at, capacity, duration_min, instructor, type_id) VALUES (?, ?, ?, ?, ?, ?)",
                (title, start.strftime(FMT), capacity, duration, str(instructor or "").strip(), type_id or None))
            self.db.commit()
        return {"id": cur.lastrowid, "title": title, "starts_at": start.strftime(FMT), "capacity": capacity,
                "duration_min": duration, "instructor": str(instructor or "").strip()}, 201

    def add_series(self, title, starts_at, capacity, duration, instructor, weekdays, weeks, type_id=None):
        """Create weekly repeating classes: the given weekdays (Mon=0) for `weeks` weeks from the start date."""
        title = title.strip() if isinstance(title, str) else title
        title, capacity, duration = self._type_defaults(type_id, title, capacity, duration)
        start = parse_dt(starts_at)
        if start is None or self._class_problem(title, capacity, duration):
            return err("title, a valid starts_at (YYYY-MM-DD HH:MM) and a positive integer capacity are required",
                       400, "e_class_invalid")
        days = {d for d in weekdays if is_int(d) and 0 <= d <= 6}
        if not days or not is_int(weeks) or not 1 <= weeks <= 52:
            return err("pick at least one weekday and 1 to 52 weeks", 400, "e_series_invalid")
        dates = [start + timedelta(days=i) for i in range(weeks * 7) if (start + timedelta(days=i)).weekday() in days]
        for d in dates:
            clash = self._conflict(d.strftime(FMT), duration, instructor)
            if clash:
                return err(f"{instructor} already teaches {clash['title']} at {clash['starts_at'][5:16]}",
                           409, "e_conflict", coach=(instructor or "").strip(),
                           title=clash["title"], when=clash["starts_at"][5:16])
        with self.lock:
            series_id = self.db.execute("SELECT COALESCE(MAX(series_id), 0) + 1 FROM classes").fetchone()[0]
            for d in dates:
                self.db.execute(
                    "INSERT INTO classes (title, starts_at, capacity, duration_min, instructor, series_id, type_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (title, d.strftime(FMT), capacity, duration, str(instructor or "").strip(), series_id, type_id or None))
            self.db.commit()
        return {"series_id": series_id, "created": len(dates)}, 201

    def copy_week(self, week_start):
        """Repeat last week's timetable on the given week, skipping what is already there.

        Studios run the same timetable most weeks; rebuilding it by hand is the
        single most tedious job in the admin. Duplicates and coach clashes are
        skipped rather than inserted, so running it twice is harmless.
        """
        start = parse_dt(f"{str(week_start)[:10]} 00:00")
        if start is None:
            return err("pick a week first", 400, "e_week")
        monday = start - timedelta(days=start.weekday())
        source = monday - timedelta(days=7)
        rows = self.rows("SELECT * FROM classes WHERE starts_at >= ? AND starts_at < ? ORDER BY starts_at",
                         (source.strftime(FMT), monday.strftime(FMT)))
        created = skipped = 0
        with self.lock:
            for row in rows:
                target = parse_dt(row["starts_at"]) + timedelta(days=7)
                when = target.strftime(FMT)
                if self.db.execute(
                        "SELECT 1 FROM classes WHERE starts_at = ? AND title = ? AND trim(instructor) = ?",
                        (when, row["title"], (row["instructor"] or "").strip())).fetchone():
                    skipped += 1
                    continue
                if self._conflict(when, row["duration_min"], row["instructor"]):
                    skipped += 1
                    continue
                self.db.execute(
                    "INSERT INTO classes (title, starts_at, capacity, duration_min, instructor, type_id) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (row["title"], when, row["capacity"], row["duration_min"], row["instructor"], row["type_id"]))
                created += 1
            self.db.commit()
        if created:
            self.audit("class_copy_week", f"week {monday.isoformat()}", f"copied {created}, skipped {skipped}")
        return {"created": created, "skipped": skipped, "week": monday.isoformat()}, 200

    def cancel_class(self, class_id):
        """Cancel a whole class: every booked member gets their credit back and a notice."""
        with self.lock:
            found = self.db.execute("SELECT title, starts_at FROM classes WHERE id = ?", (class_id,)).fetchone()
            if found is None:
                return err("class not found", 404, "e_not_found")
            booked = self.db.execute("SELECT id, member_id, purchase_id FROM bookings WHERE class_id = ?",
                                     (class_id,)).fetchall()
            for b in booked:
                self._refund(b["member_id"], b["purchase_id"], "class_cancelled")
            self._drop_soon_notices([b["id"] for b in booked])
            self.db.execute("DELETE FROM waitlist WHERE class_id = ?", (class_id,))
            self.db.execute("DELETE FROM bookings WHERE class_id = ?", (class_id,))
            self.db.execute("DELETE FROM classes WHERE id = ?", (class_id,))
            self.db.commit()
        for b in booked:
            self._notice(b["member_id"], "cancelled", class_id, json.dumps(
                {"title": found["title"], "at": found["starts_at"]}, ensure_ascii=False))
        self.audit("class_cancel", f"class {class_id}", f"refunded {len(booked)}")
        return {"refunded": len(booked)}, 200

    def cancel_series(self, series_id):
        """Cancel what is left of a weekly series in one go."""
        if not is_int(series_id):
            return err("series not found", 404, "e_not_found")
        rows = self.rows("SELECT id FROM classes WHERE series_id = ? AND starts_at >= ? ORDER BY starts_at",
                         (series_id, self.now().strftime(FMT)))
        if not rows:
            return err("nothing left in this series", 404, "e_not_found")
        refunded = 0
        for row in rows:
            result, status = self.cancel_class(row["id"])
            if status < 400:
                refunded += result.get("refunded", 0)
        self.audit("series_cancel", f"series {series_id}", f"{len(rows)} classes · refunded {refunded}")
        return {"classes": len(rows), "refunded": refunded}, 200

    def move_class(self, class_id, starts_at):
        """Move a class to another day and time (drag and drop on the week grid).

        The same rules as editing apply — one coach cannot be in two rooms — and
        everyone booked is told, because they arranged their day around the old time.
        """
        start = parse_dt(starts_at)
        if start is None:
            return err("a valid starts_at (YYYY-MM-DD HH:MM) is required", 400, "e_class_invalid")
        with self.lock:
            found = self.db.execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
            if found is None:
                return err("class not found", 404, "e_not_found")
            when = start.strftime(FMT)
            if when == found["starts_at"]:
                return {"id": class_id, "starts_at": when}, 200
            clash = self._conflict(when, found["duration_min"], found["instructor"], exclude_id=class_id)
            if clash:
                return err(f"{found['instructor']} already teaches {clash['title']} at {clash['starts_at'][5:16]}",
                           409, "e_conflict", coach=(found["instructor"] or "").strip(),
                           title=clash["title"], when=clash["starts_at"][5:16])
            old = found["starts_at"]
            booked = self.db.execute("SELECT id, member_id FROM bookings WHERE class_id = ?",
                                     (class_id,)).fetchall()
            self.db.execute("UPDATE classes SET starts_at = ? WHERE id = ?", (when, class_id))
            self._drop_soon_notices([b["id"] for b in booked])
            self.db.commit()
        for b in booked:
            self._notice(b["member_id"], "moved", class_id, json.dumps(
                {"title": found["title"], "old": old, "at": when}, ensure_ascii=False))
        self.audit("class_move", f"class {class_id}", f"{old} -> {when}")
        return {"id": class_id, "starts_at": when}, 200

    def update_class(self, class_id, title=KEEP, capacity=KEEP, duration=KEEP, instructor=KEEP, type_id=KEEP):
        """Edit a class in place. Anything left as KEEP stays as it is.

        Raising the capacity pulls people off the waitlist straight away — that is
        the whole reason someone bumps the seats.
        """
        with self.lock:
            found = self.db.execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
            if found is None:
                return err("class not found", 404, "e_not_found")

            new_title = found["title"] if title is KEEP else str(title or "").strip()
            new_cap = found["capacity"] if capacity is KEEP else capacity
            new_dur = found["duration_min"] if duration is KEEP else duration
            new_inst = found["instructor"] if instructor is KEEP else str(instructor or "").strip()
            new_type = found["type_id"] if type_id is KEEP else (type_id or None)

            if not new_title or not is_int(new_cap) or not is_int(new_dur) or not 5 <= new_dur <= 600:
                return err("title, a positive capacity and a duration of 5-600 minutes are required",
                           400, "e_class_invalid")
            taken = self._taken(class_id)
            if new_cap < taken:
                return err(f"{taken} people are already booked into this class", 400, "e_capacity_below_booked")
            clash = self._conflict(found["starts_at"], new_dur, new_inst, exclude_id=class_id)
            if clash:
                return err(f"{new_inst} already teaches {clash['title']} at {clash['starts_at'][5:16]}",
                           409, "e_conflict", coach=new_inst, title=clash["title"],
                           when=clash["starts_at"][5:16])

            self.db.execute(
                "UPDATE classes SET title = ?, capacity = ?, duration_min = ?, instructor = ?, type_id = ? WHERE id = ?",
                (new_title, new_cap, new_dur, new_inst, new_type, class_id))
            self.db.commit()
            promoted = self._promote(class_id) if new_cap > found["capacity"] else []

        self.audit("class_edit", f"class {class_id}",
                   f"{found['title']} -> {new_title} · seats {found['capacity']} -> {new_cap}"
                   + (f" · promoted {len(promoted)}" if promoted else ""))
        return {"id": class_id, "title": new_title, "capacity": new_cap, "duration_min": new_dur,
                "instructor": new_inst, "type_id": new_type, "promoted": len(promoted)}, 200

    def resize_class(self, class_id, duration_min):
        """Change how long a class runs (drag the bottom edge on the week grid)."""
        if not is_int(duration_min) or not 5 <= duration_min <= 600:
            return err("duration must be 5 to 600 minutes", 400, "e_duration")
        with self.lock:
            if self.db.execute("SELECT 1 FROM classes WHERE id = ?", (class_id,)).fetchone() is None:
                return err("class not found", 404, "e_not_found")
            self.db.execute("UPDATE classes SET duration_min = ? WHERE id = ?", (duration_min, class_id))
            self.db.commit()
        self.audit("class_edit", f"class {class_id}", f"duration {duration_min} min")
        return {"id": class_id, "duration_min": duration_min}, 200

    def list_classes(self, start=None, end=None, type_id=None, instructor=None):
        """Classes with counts. `start`/`end` are 'YYYY-MM-DD HH:MM' strings (end is exclusive)."""
        where, params = [], []
        if start:
            where.append("c.starts_at >= ?")
            params.append(start)
        if end:
            where.append("c.starts_at < ?")
            params.append(end)
        if type_id:
            where.append("c.type_id = ?")
            params.append(type_id)
        if instructor:
            where.append("c.instructor = ?")
            params.append(instructor)
        sql = CLASS_SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY c.starts_at, c.id"
        classes = self.rows(sql, params)
        for c in classes:
            c["seats_left"] = c["capacity"] - c["booked"]
            c["color"] = c["color"] or DEFAULT_COLOR
        return classes

    def booking_calendar(self, booking_id, member_id=None):
        """One booking with just enough class detail to put it in a phone calendar."""
        row = self.row(
            """SELECT b.id, b.member_id, c.title, c.starts_at, c.duration_min, c.instructor
               FROM bookings b JOIN classes c ON c.id = b.class_id WHERE b.id = ?""", (booking_id,))
        if row is None or (member_id is not None and row["member_id"] != member_id):
            return None
        return row

    def class_detail(self, class_id):
        found = self.row(CLASS_SELECT + " WHERE c.id = ?", (class_id,))
        if found is None:
            return None
        found["seats_left"] = found["capacity"] - found["booked"]
        found["color"] = found["color"] or DEFAULT_COLOR
        found["started"] = self._started(found)
        found["series_left"] = (self.row(
            "SELECT COUNT(*) AS n FROM classes WHERE series_id = ? AND starts_at >= ?",
            (found["series_id"], self.now().strftime(FMT)))["n"] if found["series_id"] else 0)
        bookings = self.rows(
            """SELECT b.id, b.status, b.member_id, m.name, m.email, m.phone FROM bookings b
               JOIN members m ON m.id = b.member_id WHERE b.class_id = ? ORDER BY b.id""", (class_id,))
        balances = self.balances(found["starts_at"][:10])
        waiting = self.waitlist_for_class(class_id)
        for w in waiting:
            w["credits"] = balances.get(w["member_id"], {}).get("credits", 0)
            w["unlimited"] = balances.get(w["member_id"], {}).get("unlimited", False)
        return {"class": found, "bookings": bookings, "waiting": waiting,
                "feedback": self.class_feedback(class_id)}

    # --------------------------------------------------------------- bookings
    def _promote(self, class_id):
        """Fill free seats from the waitlist, first come first served. Members who cannot pay keep their place."""
        promoted = []
        cls = self.db.execute("SELECT capacity, starts_at, title FROM classes WHERE id = ?", (class_id,)).fetchone()
        start = parse_dt(cls["starts_at"])
        if start is not None and (start - self.now()).total_seconds() / 3600 < self.promote_cutoff_hours():
            return []
        title, starts_at = cls["title"], cls["starts_at"]
        taken = self._taken(class_id)
        waiting = self.db.execute("SELECT id, member_id FROM waitlist WHERE class_id = ? ORDER BY id", (class_id,)).fetchall()
        for w in waiting:
            if taken >= cls["capacity"]:
                break
            purchase = self._charge(w["member_id"], cls["starts_at"][:10])
            if purchase is None:
                continue
            stamp = self._stamp()
            self.db.execute("INSERT INTO bookings (member_id, class_id, created_at, purchase_id, promoted_at) VALUES (?, ?, ?, ?, ?)",
                            (w["member_id"], class_id, stamp, purchase["id"], stamp))
            self._log(w["member_id"], 0 if purchase["kind"] == "unlimited" else -1, "promoted")
            self.db.execute("DELETE FROM waitlist WHERE id = ?", (w["id"],))
            taken += 1
            promoted.append(w["member_id"])
            self._notice(w["member_id"], "promo", self.db.execute(
                "SELECT id FROM bookings WHERE member_id = ? AND class_id = ?",
                (w["member_id"], class_id)).fetchone()["id"],
                json.dumps({"title": title, "at": starts_at}, ensure_ascii=False))
        return promoted

    def _too_far(self, cls, member_self):
        start = parse_dt(cls["starts_at"])
        return member_self and start is not None and start > self.now() + timedelta(days=self.window_days())

    def book(self, member_id, class_id, member_self=False):
        with self.lock:
            member = self.db.execute("SELECT id FROM members WHERE id = ?", (member_id,)).fetchone()
            cls = self.db.execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
            if member is None or cls is None:
                return err("member or class not found", 404, "e_not_found")
            if self._started(cls):
                return err("class already started", 409, "e_started")
            if self._too_far(cls, member_self):
                return err("this class is not open for booking yet", 409, "e_window", days=self.window_days())
            if self.db.execute("SELECT 1 FROM bookings WHERE member_id = ? AND class_id = ?", (member_id, class_id)).fetchone():
                return err("already booked", 409, "e_already_booked")
            if self._taken(class_id) >= cls["capacity"]:
                return err("class is full: join the waitlist", 409, "e_full")
            purchase = self._charge(member_id, cls["starts_at"][:10])
            if purchase is None:
                return err("not enough credits", 402, "e_credits")
            cur = self.db.execute("INSERT INTO bookings (member_id, class_id, created_at, purchase_id) VALUES (?, ?, ?, ?)",
                                  (member_id, class_id, self._stamp(), purchase["id"]))
            self._log(member_id, 0 if purchase["kind"] == "unlimited" else -1, "book", purchase["name"] if purchase["kind"] == "unlimited" else "")
            self.db.commit()
        return {"id": cur.lastrowid, "member_id": member_id, "class_id": class_id}, 201

    def cancel(self, booking_id, member_id=None, refund=None):
        """Cancel a booking.

        Inside the cancellation window (at least `cancel_cutoff_hours` before the start) the credit is refunded.
        Members cannot cancel late. Admins can; the credit is kept unless `refund=True`.
        """
        with self.lock:
            booking = self.db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
            if booking is None or (member_id is not None and booking["member_id"] != member_id):
                return err("booking not found", 404, "e_not_found")
            cls = self.db.execute("SELECT * FROM classes WHERE id = ?", (booking["class_id"],)).fetchone()
            start = parse_dt(cls["starts_at"])
            hours_left = (start - self.now()).total_seconds() / 3600 if start else 0
            in_time = hours_left > 0 and hours_left >= self.cutoff_hours()
            if member_id is not None and not in_time:
                return err(f"too late to cancel: classes can be cancelled up to {self.cutoff_hours()} hours before they start",
                           409, "e_late", hours=self.cutoff_hours())
            give_back = in_time if refund is None else bool(refund)
            self.db.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
            if give_back:
                self._refund(booking["member_id"], booking["purchase_id"], "cancel_refund")
            else:
                self._log(booking["member_id"], 0, "late_cancel")
            promoted = self._promote(booking["class_id"]) if hours_left > 0 else []
            self.db.commit()
        self.audit("booking_cancel", f"booking {booking_id}",
                   f"member {booking['member_id']} · class {booking['class_id']} · refund={'yes' if give_back else 'no'}")
        return {"refunded": give_back, "promoted_member_ids": promoted, "class_id": booking["class_id"]}, 200

    def reschedule(self, booking_id, member_id, target_class_id):
        """Move a booking to another class of the same kind, keeping the credit already spent.

        Deliberately not cancel-then-book: that would refund one credit and charge
        another, which can fail halfway (pack expired in between, seat taken by
        someone else) and leaves the member with nothing.
        """
        with self.lock:
            booking = self.db.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
            if booking is None or booking["member_id"] != member_id:
                return err("booking not found", 404, "e_not_found")
            if booking["class_id"] == target_class_id:
                return err("already in that class", 409, "e_same_class")
            old = self.db.execute("SELECT * FROM classes WHERE id = ?", (booking["class_id"],)).fetchone()
            new = self.db.execute("SELECT * FROM classes WHERE id = ?", (target_class_id,)).fetchone()
            if old is None or new is None:
                return err("class not found", 404, "e_not_found")
            start = parse_dt(old["starts_at"])
            hours_left = (start - self.now()).total_seconds() / 3600 if start else 0
            if hours_left <= 0 or hours_left < self.cutoff_hours():
                return err(f"too late to change: classes can be changed up to {self.cutoff_hours()} hours before they start",
                           409, "e_late", hours=self.cutoff_hours())
            if self._started(new):
                return err("class already started", 409, "e_started")
            if self._too_far(new, True):
                return err("this class is not open for booking yet", 409, "e_window", days=self.window_days())
            if self.db.execute("SELECT 1 FROM bookings WHERE member_id = ? AND class_id = ?",
                               (member_id, target_class_id)).fetchone():
                return err("already booked", 409, "e_already_booked")
            if self._taken(target_class_id) >= new["capacity"]:
                return err("class is full: join the waitlist", 409, "e_full")
            self.db.execute(
                "UPDATE bookings SET class_id = ?, status = 'booked', promoted_at = '', promotion_seen = 0 WHERE id = ?",
                (target_class_id, booking_id))
            self._drop_soon_notices([booking_id])
            promoted = self._promote(booking["class_id"])
            self.db.commit()
        self.audit("booking_move", f"booking {booking_id}",
                   f"class {booking['class_id']} -> {target_class_id}")
        return {"id": booking_id, "class_id": target_class_id, "promoted": len(promoted)}, 200

    def reschedule_options(self, member_id, booking_id):
        """Classes the member could move this booking to: same type (or title), seats free, not started."""
        booking = self.row(
            """SELECT b.id, b.class_id, c.title, c.starts_at, c.type_id
               FROM bookings b JOIN classes c ON c.id = b.class_id
               WHERE b.id = ? AND b.member_id = ?""", (booking_id, member_id))
        if booking is None:
            return None
        rows = self.rows(
            """SELECT c.id, c.title, c.starts_at, c.duration_min, c.instructor, c.type_id, c.capacity,
                      (SELECT COUNT(*) FROM bookings b WHERE b.class_id = c.id) AS booked
               FROM classes c
               WHERE c.starts_at > ? AND c.starts_at <= ? AND c.id != ?
               ORDER BY c.starts_at""",
            (self.now().strftime(FMT), (self.now() + timedelta(days=self.window_days())).strftime(FMT),
             booking["class_id"]))
        mine = {r["class_id"] for r in self.rows("SELECT class_id FROM bookings WHERE member_id = ?", (member_id,))}
        out = []
        for c in rows:
            if booking["type_id"]:
                if c["type_id"] != booking["type_id"]:
                    continue
            elif c["title"] != booking["title"]:
                continue
            if c["booked"] >= c["capacity"] or c["id"] in mine:
                continue
            c["seats_left"] = c["capacity"] - c["booked"]
            out.append(c)
        return {"booking": booking, "options": out}

    def mark(self, booking_id, status):
        if status not in STATUSES:
            return err("status must be booked, attended or no_show", 400, "e_status")
        with self.lock:
            cur = self.db.execute("UPDATE bookings SET status = ? WHERE id = ?", (status, booking_id))
            self.db.commit()
        if cur.rowcount == 0:
            return err("booking not found", 404, "e_not_found")
        self.audit("mark", f"booking {booking_id}", status)
        return {"id": booking_id, "status": status}, 200

    def mark_rest_no_show(self, class_id):
        """After a class has run: everyone still marked `booked` did not turn up."""
        with self.lock:
            if self.db.execute("SELECT 1 FROM classes WHERE id = ?", (class_id,)).fetchone() is None:
                return err("class not found", 404, "e_not_found")
            cur = self.db.execute(
                "UPDATE bookings SET status = 'no_show' WHERE class_id = ? AND status = 'booked'", (class_id,))
            self.db.commit()
        self.audit("mark_rest", f"class {class_id}", f"{cur.rowcount} no-show")
        return {"class_id": class_id, "marked": cur.rowcount}, 200

    # --------------------------------------------------------------- waitlist
    def join_waitlist(self, member_id, class_id, member_self=False):
        with self.lock:
            member = self.db.execute("SELECT id FROM members WHERE id = ?", (member_id,)).fetchone()
            cls = self.db.execute("SELECT * FROM classes WHERE id = ?", (class_id,)).fetchone()
            if member is None or cls is None:
                return err("member or class not found", 404, "e_not_found")
            if self._started(cls):
                return err("class already started", 409, "e_started")
            if self._too_far(cls, member_self):
                return err("this class is not open for booking yet", 409, "e_window", days=self.window_days())
            if self.db.execute("SELECT 1 FROM bookings WHERE member_id = ? AND class_id = ?", (member_id, class_id)).fetchone():
                return err("already booked", 409, "e_already_booked")
            if self.db.execute("SELECT 1 FROM waitlist WHERE member_id = ? AND class_id = ?", (member_id, class_id)).fetchone():
                return err("already on the waitlist", 409, "e_already_waiting")
            if self._taken(class_id) < cls["capacity"]:
                return err("class has free seats: book directly", 409, "e_free_seats")
            cur = self.db.execute("INSERT INTO waitlist (member_id, class_id) VALUES (?, ?)", (member_id, class_id))
            self.db.commit()
            position = self.db.execute("SELECT COUNT(*) FROM waitlist WHERE class_id = ? AND id <= ?",
                                       (class_id, cur.lastrowid)).fetchone()[0]
        return {"id": cur.lastrowid, "member_id": member_id, "class_id": class_id, "position": position}, 201

    def leave_waitlist(self, entry_id, member_id=None):
        sql, params = "DELETE FROM waitlist WHERE id = ?", [entry_id]
        if member_id is not None:
            sql += " AND member_id = ?"
            params.append(member_id)
        with self.lock:
            cur = self.db.execute(sql, params)
            self.db.commit()
        if cur.rowcount == 0:
            return err("waitlist entry not found", 404, "e_not_found")
        return {}, 204

    def waitlist_for_class(self, class_id):
        return self.rows(
            """SELECT w.id, w.member_id, m.name FROM waitlist w
               JOIN members m ON m.id = w.member_id WHERE w.class_id = ? ORDER BY w.id""", (class_id,))

    # ------------------------------------------------------------- feedback
    def leave_feedback(self, member_id, class_id, rating, note=""):
        """Only someone who actually came can rate a class; one rating per class, editable."""
        if not is_int(rating) or not 1 <= rating <= 5:
            return err("rating must be 1 to 5", 400, "e_rating")
        row = self.row("SELECT status FROM bookings WHERE member_id = ? AND class_id = ?", (member_id, class_id))
        if row is None:
            return err("booking not found", 404, "e_not_found")
        if row["status"] != "attended":
            return err("you can rate a class after you attended it", 409, "e_not_attended")
        with self.lock:
            self.db.execute(
                "INSERT INTO feedback (member_id, class_id, rating, note, created_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(member_id, class_id) DO UPDATE SET rating = excluded.rating, note = excluded.note, "
                "created_at = excluded.created_at",
                (member_id, class_id, rating, str(note or "").strip()[:300], self._stamp()))
            self.db.commit()
        return {"class_id": class_id, "rating": rating}, 201

    def class_feedback(self, class_id):
        items = self.rows(
            """SELECT f.rating, f.note, f.created_at, m.name FROM feedback f
               JOIN members m ON m.id = f.member_id WHERE f.class_id = ? ORDER BY f.id DESC""", (class_id,))
        avg = round(sum(i["rating"] for i in items) / len(items), 1) if items else 0
        return {"items": items, "count": len(items), "avg": avg}

    def my_feedback(self, member_id):
        return {r["class_id"]: r for r in self.rows("SELECT * FROM feedback WHERE member_id = ?", (member_id,))}

    # -------------------------------------------------------- monthly digest
    def monthly_digest(self, month=None):
        """One month in a few lines, ready to drop into a group chat."""
        from .i18n import translate

        today = self.today()
        if month is None:
            month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        r = self.report(month)
        lang = os.environ.get("STUDIOBOOK_OUTBOX_LANG", "zh-Hans")
        money = lambda value: f"{self.currency()}{value:,}"
        lines = [
            translate(lang, "digest_title", studio=self.studio_name(), month=month),
            translate(lang, "digest_revenue", amount=money(r["revenue"]), sales=r["sales_count"]),
            translate(lang, "digest_classes", classes=r["classes"], booked=r["booked"], fill=r["fill"]),
            translate(lang, "digest_attendance", attended=r["attended"], no_show=r["no_show"], rate=r["no_show_rate"]),
            translate(lang, "digest_new", n=r["new_members"]),
        ]
        if r["by_plan"]:
            top = r["by_plan"][0]
            lines.append(translate(lang, "digest_top_plan", name=top["name"], count=top["count"],
                                   revenue=money(top["revenue"])))
        if r.get("rating_count"):
            lines.append(translate(lang, "digest_rating", avg=r["rating"], n=r["rating_count"]))
        return {"month": month, "text": "\n".join(lines), "report": r}

    def send_monthly_digest(self, month=None):
        """Post the summary to the reminder webhook and remember which month went out."""
        url, kind = self.webhook_config()
        if not url:
            return False, None
        digest = self.monthly_digest(month)
        ok = self._post_webhook(url, kind, {"kind": "digest", "member_name": "", "member_email": "",
                                            "member_phone": ""}, digest["text"])
        if ok:
            self._set_setting("digest_sent", digest["month"])
        return ok, digest["month"]

    # ------------------------------------------------- dashboards and schedule
    def dashboard(self):
        today = self.today()
        day = lambda d: f"{d.isoformat()} 00:00"
        today_classes = self.list_classes(day(today), day(today + timedelta(days=1)))
        week = self.list_classes(day(today), day(today + timedelta(days=7)))
        capacity = sum(c["capacity"] for c in week)
        booked = sum(c["booked"] for c in week)
        month = today.strftime("%Y-%m")
        members = self.list_members()
        soon = (today + timedelta(days=7)).isoformat()
        stamp = self.now().strftime(FMT)
        pending = self.row(
            """SELECT COUNT(DISTINCT c.id) AS n FROM classes c JOIN bookings b ON b.class_id = c.id
               WHERE substr(c.starts_at, 1, 10) = ? AND c.starts_at <= ? AND b.status = 'booked'""",
            (today.isoformat(), stamp))["n"]
        expiring_today = self.row(
            """SELECT COUNT(*) AS n FROM purchases WHERE status = 'active' AND kind != 'unlimited'
               AND expires_on = ? AND credits_left > 0""", (today.isoformat(),))["n"]
        waiting_today = self.row(
            """SELECT COUNT(*) AS n FROM waitlist w JOIN classes c ON c.id = w.class_id
               WHERE substr(c.starts_at, 1, 10) = ?""", (today.isoformat(),))["n"]
        return {
            "today": today,
            "class_total": self.row("SELECT COUNT(*) AS n FROM classes")["n"],
            "pending_checkin": pending,
            "expiring_today": expiring_today,
            "waiting_today": waiting_today,
            "pending_payments": self.pending_payment_count(),
            "today_classes": today_classes,
            "today_bookings": sum(c["booked"] for c in today_classes),
            "week_classes": len(week),
            "week_fill": round(100 * booked / capacity) if capacity else 0,
            "member_count": len(members),
            "waiting_total": sum(c["waitlist_size"] for c in week),
            "waitlisted_classes": [c for c in week if c["waitlist_size"] > 0],
            "low_credit": sorted([m for m in members if not m["unlimited"] and m["credits"] <= 1],
                                 key=lambda m: (m["credits"], m["name"]))[:8],
            "expiring": sorted([m for m in members if (m["expires"] and m["expires"] <= soon) or (m["until"] and m["until"] <= soon)],
                               key=lambda m: m["expires"] or m["until"])[:8],
            "revenue_month": self.row("SELECT COALESCE(SUM(price), 0) AS n FROM purchases WHERE status = 'active' AND method != 'adjust' AND substr(created_at, 1, 7) = ?", (month,))["n"],
        }

    def week_schedule(self, week_start, type_id=None, instructor=None):
        end = week_start + timedelta(days=7)
        classes = self.list_classes(f"{week_start.isoformat()} 00:00", f"{end.isoformat()} 00:00", type_id, instructor)
        days = []
        for i in range(7):
            d = week_start + timedelta(days=i)
            days.append({"date": d, "classes": [c for c in classes if c["starts_at"][:10] == d.isoformat()]})
        return days

    def portal(self, member_id, days=None):
        """Everything a member sees on their own pages."""
        member = self.member(member_id)
        if member is None:
            return None
        now = self.now()
        days = min(days or 14, self.window_days())
        mine = {r["class_id"]: r["id"] for r in self.rows("SELECT id, class_id FROM bookings WHERE member_id = ?", (member_id,))}
        # the queue position is the whole point of the waitlist, so count it here
        waiting_rows = self.rows(
            """SELECT w.id, w.class_id,
                      (SELECT COUNT(*) FROM waitlist o WHERE o.class_id = w.class_id AND o.id <= w.id) AS pos,
                      (SELECT COUNT(*) FROM waitlist o WHERE o.class_id = w.class_id) AS total
               FROM waitlist w WHERE w.member_id = ?""", (member_id,))
        waiting = {r["class_id"]: r["id"] for r in waiting_rows}
        waiting_pos = {r["class_id"]: (r["pos"], r["total"]) for r in waiting_rows}
        cutoff = self.cutoff_hours()
        upcoming = self.list_classes(now.strftime(FMT), (now + timedelta(days=days)).strftime(FMT))
        charge_by_day = {}
        for c in upcoming:
            c["my_booking"] = mine.get(c["id"])
            c["my_waitlist"] = waiting.get(c["id"])
            c["wait_pos"], c["wait_total"] = waiting_pos.get(c["id"], (None, None))
            hours = (parse_dt(c["starts_at"]) - now).total_seconds() / 3600
            c["hours_left"] = round(hours, 1)
            c["can_cancel"] = hours >= cutoff
            # what this booking would spend: shown before the button, not after
            day = c["starts_at"][:10]
            if day not in charge_by_day:
                charge_by_day[day] = self.preview_charge(member_id, day)
            c["pay_with"] = charge_by_day[day]
        history = self.rows(
            """SELECT b.status, c.id AS class_id, c.title, c.starts_at FROM bookings b JOIN classes c ON c.id = b.class_id
               WHERE b.member_id = ? AND c.starts_at < ? ORDER BY c.starts_at DESC LIMIT 40""",
            (member_id, now.strftime(FMT)))
        history_months = []
        for h in history:
            month = h["starts_at"][:7]
            if not history_months or history_months[-1]["month"] != month:
                history_months.append({"month": month, "items": []})
            history_months[-1]["items"].append(h)
        log = self.rows("SELECT * FROM credit_log WHERE member_id = ? ORDER BY id DESC LIMIT 15", (member_id,))
        my_bookings = self.rows(
            """SELECT b.id AS booking_id, b.promoted_at, c.id, c.title, c.starts_at, c.duration_min, c.instructor, t.color
               FROM bookings b JOIN classes c ON c.id = b.class_id LEFT JOIN class_types t ON t.id = c.type_id
               WHERE b.member_id = ? AND c.starts_at >= ? ORDER BY c.starts_at""", (member_id, now.strftime(FMT)))
        for b in my_bookings:
            hours = (parse_dt(b["starts_at"]) - now).total_seconds() / 3600
            b["hours_left"] = round(hours, 1)
            b["can_cancel"] = hours >= cutoff
            b["color"] = b["color"] or DEFAULT_COLOR
        # the one thing a member opens the app for: when is my next class
        next_class = None
        if my_bookings:
            first = my_bookings[0]
            next_class = dict(first)
            next_class["is_today"] = first["starts_at"][:10] == now.strftime("%Y-%m-%d")
        promotions = self.rows(
            """SELECT b.id AS booking_id, b.promoted_at, c.id AS class_id, c.title, c.starts_at
               FROM bookings b JOIN classes c ON c.id = b.class_id
               WHERE b.member_id = ? AND b.promoted_at != '' AND b.promotion_seen = 0 AND c.starts_at >= ?
               ORDER BY c.starts_at""",
            (member_id, now.strftime(FMT)))
        plans = [p for p in self.list_purchases(member_id) if p["status"] == "active"]
        today = self.today().isoformat()
        soon = self.today() + timedelta(days=self.expiry_notice_days())
        for p in plans:
            p["active_now"] = (p["starts_on"] <= today and (not p["expires_on"] or p["expires_on"] >= today)
                               and (p["kind"] == "unlimited" or p["credits_left"] > 0))
            p["days_left"] = None
            if p["expires_on"] and p["expires_on"] >= today:
                p["days_left"] = (date.fromisoformat(p["expires_on"]) - self.today()).days
            # only worth nagging about when there is something left to lose
            p["expiring_soon"] = bool(p["active_now"] and p["days_left"] is not None
                                      and p["days_left"] <= self.expiry_notice_days()
                                      and (p["kind"] == "unlimited" or p["credits_left"] > 0))
            p["expiry_date"] = p["expires_on"] or ""
        self._sweep_notices(member_id, plans, my_bookings)
        return {"member": member, "upcoming": upcoming, "my_bookings": my_bookings, "promotions": promotions,
                "unread": self.unread_notices(member_id),
                "history": history, "history_months": history_months, "log": log,
                "cutoff": cutoff, "window_days": self.window_days(),
                "plans": plans, "types": self.list_types(active_only=True),
                "stats": self.attendance_stats(member_id),
                "address": self.setting("studio_address", ""),
                "shop": self.list_plans(active_only=True),
                "pay_pending": [p for p in self.my_payments(member_id) if p["status"] == "pending"],
                "my_feedback": self.my_feedback(member_id),
                "next_class": next_class,
                "expiring": [p for p in plans if p["expiring_soon"]]}

    def attendance_stats(self, member_id):
        """The little "you have been here 24 times" panel on the member's own page."""
        now = self.now().strftime(FMT)
        row = self.row(
            """SELECT COUNT(*) AS visits,
                      SUM(CASE WHEN b.status = 'no_show' THEN 1 ELSE 0 END) AS no_shows,
                      MAX(CASE WHEN b.status = 'attended' THEN c.starts_at END) AS last_visit
               FROM bookings b JOIN classes c ON c.id = b.class_id
               WHERE b.member_id = ? AND c.starts_at < ?""", (member_id, now))
        fav = self.row(
            """SELECT COALESCE(t.name, c.title) AS name, COUNT(*) AS n
               FROM bookings b JOIN classes c ON c.id = b.class_id
               LEFT JOIN class_types t ON t.id = c.type_id
               WHERE b.member_id = ? AND b.status = 'attended'
               GROUP BY COALESCE(t.name, c.title) ORDER BY n DESC, name LIMIT 1""", (member_id,))
        visits = int(row["visits"] or 0) if row else 0
        attended = self.row(
            "SELECT COUNT(*) AS n FROM bookings WHERE member_id = ? AND status = 'attended'", (member_id,))
        return {"visits": int(attended["n"] or 0) if attended else 0,
                "no_shows": int(row["no_shows"] or 0) if row else 0,
                "last_visit": (row["last_visit"] if row else None),
                "favourite": fav["name"] if fav else "",
                "favourite_n": int(fav["n"] or 0) if fav else 0}

    def expiry_notice_days(self):
        """How far ahead to warn that a pack is about to run out."""
        raw = self.db.execute("SELECT value FROM settings WHERE key = 'expiry_notice_days'").fetchone()
        try:
            days = int(raw["value"]) if raw else 14
        except (TypeError, ValueError):
            days = 14
        return days if 1 <= days <= 90 else 14

    def dismiss_promotion(self, booking_id, member_id):
        """Mark a waitlist-promotion notification banner as seen by the member."""
        with self.lock:
            cur = self.db.execute(
                "UPDATE bookings SET promotion_seen = 1 WHERE id = ? AND member_id = ?",
                (booking_id, member_id))
            self.db.commit()
        if cur.rowcount == 0:
            return err("booking not found", 404, "e_not_found")
        return {"id": booking_id}, 200

    # ------------------------------------------------------------------- pet
    PET_XP_PER_LEVEL = 40
    PET_MAX_LEVEL = 9

    def _pet_row(self, member_id):
        row = self.row("SELECT * FROM pets WHERE member_id = ?", (member_id,))
        if row is None:
            self.db.execute("INSERT INTO pets (member_id, created_at) VALUES (?, ?)", (member_id, self._stamp()))
            self.db.commit()
            row = self.row("SELECT * FROM pets WHERE member_id = ?", (member_id,))
        return row

    def pet(self, member_id):
        """The member's studio companion: level, streak, treats. Created on first look."""
        with self.lock:
            row = self._pet_row(member_id)
        xp = int(row["xp"] or 0)
        level = min(self.PET_MAX_LEVEL, 1 + xp // self.PET_XP_PER_LEVEL)
        into = xp % self.PET_XP_PER_LEVEL
        today = self.today().isoformat()
        return {
            "level": level,
            "xp": xp,
            "xp_into": into,
            "xp_need": self.PET_XP_PER_LEVEL,
            "treats": int(row["treats"] or 0),
            "streak": int(row["streak"] or 0),
            "checked_today": row["last_checkin"] == today,
            "fed_today": row["last_fed"] == today,
            "max_level": level >= self.PET_MAX_LEVEL,
        }

    def pet_checkin(self, member_id):
        """Once a day: one treat, a little xp, and the streak keeps counting."""
        today = self.today()
        with self.lock:
            row = self._pet_row(member_id)
            if row["last_checkin"] == today.isoformat():
                return err("already checked in today", 409, "e_pet_checked")
            yesterday = (today - timedelta(days=1)).isoformat()
            streak = (int(row["streak"] or 0) + 1) if row["last_checkin"] == yesterday else 1
            self.db.execute(
                "UPDATE pets SET xp = xp + 6, treats = treats + 1, streak = ?, last_checkin = ? WHERE member_id = ?",
                (streak, today.isoformat(), member_id))
            self.db.commit()
            # every full week of check-ins pays for a class
            reward = 0
            if streak % 7 == 0:
                self.add_credits(member_id, 1, note="pet_streak")
                reward = 1
            state = self.pet(member_id)
        return {"pet": state, "gained": 1, "streak": streak, "reward": reward}, 200

    def pet_feed(self, member_id):
        """Spend a treat: the fastest way to level up."""
        with self.lock:
            row = self._pet_row(member_id)
            if int(row["treats"] or 0) < 1:
                return err("no treats left: check in to earn one", 409, "e_pet_no_treats")
            self.db.execute(
                "UPDATE pets SET treats = treats - 1, xp = xp + 10, last_fed = ? WHERE member_id = ?",
                (self.today().isoformat(), member_id))
            self.db.commit()
            state = self.pet(member_id)
        return {"pet": state}, 200

    # ---------------------------------------------------------------- reports
    def report(self, month):
        """Numbers for one month ('YYYY-MM')."""
        try:
            first = datetime.strptime(month + "-01", "%Y-%m-%d").date()
        except ValueError:
            first = self.today().replace(day=1)
        span = ((first.replace(day=28) + timedelta(days=4)).replace(day=1) - first).days
        last = first + timedelta(days=span - 1)
        r = self.report_between(first, last)
        r.update(period="month", month=first.strftime("%Y-%m"),
                 prev=(first - timedelta(days=1)).strftime("%Y-%m"),
                 next=(first + timedelta(days=span)).strftime("%Y-%m"))
        return r

    def report_period(self, period="month", anchor=None):
        """Same numbers, but for a week or last month as well. `period` is week|month|last_month."""
        today = anchor or self.today()
        if period == "week":
            start = today - timedelta(days=today.weekday())
            end = start + timedelta(days=6)
        elif period == "last_month":
            end = today.replace(day=1) - timedelta(days=1)
            start = end.replace(day=1)
        else:
            period = "month"
            start = today.replace(day=1)
            span = ((start.replace(day=28) + timedelta(days=4)).replace(day=1) - start).days
            end = start + timedelta(days=span - 1)
        r = self.report_between(start, end)
        r.update(period=period, start=start.isoformat(), end=end.isoformat())
        return r

    def report_between(self, start, end):
        """Everything the reports page shows, for an inclusive date range."""
        lo, hi = start.isoformat(), end.isoformat()
        sales = self.rows(
            "SELECT * FROM purchases WHERE status = 'active' AND method != 'adjust' "
            "AND substr(created_at, 1, 10) BETWEEN ? AND ? ORDER BY id DESC", (lo, hi))
        by_plan, daily = {}, {}
        day = start
        while day <= end:
            daily[day.isoformat()] = 0
            day += timedelta(days=1)
        for s in sales:
            name = s["name"] or "-"
            entry = by_plan.setdefault(name, {"name": name, "count": 0, "revenue": 0})
            entry["count"] += 1
            entry["revenue"] += s["price"]
            key = s["created_at"][:10]
            if key in daily:
                daily[key] += s["price"]
        classes = self.rows(
            f"SELECT c.id, c.title, c.starts_at, c.capacity, c.instructor, t.name AS type_name, {COUNTS} "
            "FROM classes c LEFT JOIN class_types t ON t.id = c.type_id "
            "WHERE substr(c.starts_at, 1, 10) BETWEEN ? AND ?", (lo, hi))

        def group(key):
            out = {}
            for c in classes:
                name = key(c) or "-"
                g = out.setdefault(name, {"name": name, "classes": 0, "booked": 0, "capacity": 0, "attended": 0, "no_show": 0})
                g["classes"] += 1
                g["booked"] += c["booked"]
                g["capacity"] += c["capacity"]
                g["attended"] += c["attended"]
                g["no_show"] += c["no_show"]
            rows = sorted(out.values(), key=lambda g: -g["booked"])
            for g in rows:
                g["fill"] = round(100 * g["booked"] / g["capacity"]) if g["capacity"] else 0
            return rows

        weekdays = [0] * 7
        for c in classes:
            weekdays[parse_dt(c["starts_at"]).weekday()] += c["booked"]
        booked = sum(c["booked"] for c in classes)
        capacity = sum(c["capacity"] for c in classes)
        marked = sum(c["attended"] + c["no_show"] for c in classes)
        top = self.rows(
            """SELECT m.id, m.name, COUNT(*) AS visits FROM bookings b JOIN classes c ON c.id = b.class_id
               JOIN members m ON m.id = b.member_id WHERE b.status = 'attended'
                 AND substr(c.starts_at, 1, 10) BETWEEN ? AND ?
               GROUP BY m.id ORDER BY visits DESC, m.name LIMIT 5""", (lo, hi))
        coach_rows = self.rows(
            """SELECT c.instructor AS name, AVG(f.rating) AS avg, COUNT(*) AS n
               FROM feedback f JOIN classes c ON c.id = f.class_id
               WHERE substr(c.starts_at, 1, 10) BETWEEN ? AND ? GROUP BY c.instructor""", (lo, hi))
        coach_rating = {((r["name"] or "").strip()): (round(r["avg"], 1), r["n"]) for r in coach_rows}
        rated = sum(n for _avg, n in coach_rating.values())
        avg_rating = round(sum(avg * n for avg, n in coach_rating.values()) / rated, 1) if rated else 0
        by_instructor = group(lambda c: c["instructor"])
        for g in by_instructor:
            found = coach_rating.get((g["name"] or "").strip())
            g["rating"], g["rating_count"] = (found[0], found[1]) if found else (0, 0)
        return {
            "start": lo, "end": hi, "period": "range",
            "revenue": sum(s["price"] for s in sales), "sales": sales, "sales_count": len(sales),
            "by_plan": sorted(by_plan.values(), key=lambda e: -e["revenue"]),
            "daily": [{"day": int(k[8:10]), "date": k, "amount": v} for k, v in daily.items()],
            "classes": len(classes), "booked": booked, "attended": sum(c["attended"] for c in classes),
            "no_show": sum(c["no_show"] for c in classes),
            "fill": round(100 * booked / capacity) if capacity else 0,
            "no_show_rate": round(100 * sum(c["no_show"] for c in classes) / marked) if marked else 0,
            "by_type": group(lambda c: c["type_name"] or c["title"]), "by_instructor": by_instructor,
            "rating": avg_rating, "rating_count": rated,
            "weekdays": weekdays, "top_members": top,
            "new_members": self.row(
                "SELECT COUNT(*) AS n FROM members WHERE substr(created_at, 1, 10) BETWEEN ? AND ?",
                (lo, hi))["n"],
        }

    # ---------------------------------------------------------------- exports
    @staticmethod
    def _csv(header, rows):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(header)
        writer.writerows(rows)
        return buffer.getvalue()

    def export_members(self):
        return self._csv(["id", "name", "email", "phone", "credits", "unlimited", "upcoming", "visits", "last_visit", "joined"],
                         [[m["id"], m["name"], m["email"], m["phone"], m["credits"], "yes" if m["unlimited"] else "",
                           m["upcoming"], m["visits"], (m["last_visit"] or "")[:10], m["created_at"][:10]] for m in self.list_members()])

    def export_sales(self, month=None, start=None, end=None):
        lo, hi = (start, end) if start and end else (f"{month}-01", f"{month}-31")
        rows = self.rows("""SELECT p.id, p.created_at, m.name, p.name AS plan, p.kind, p.price, p.method, p.starts_on, p.expires_on, p.status, p.note
                            FROM purchases p JOIN members m ON m.id = p.member_id WHERE p.method != 'adjust'
                              AND substr(p.created_at, 1, 10) BETWEEN ? AND ? ORDER BY p.id""", (lo, hi))
        return self._csv(["id", "date", "member", "plan", "type", "price", "method", "starts", "expires", "status", "note"],
                         [[r["id"], r["created_at"], r["name"], r["plan"], r["kind"], r["price"], r["method"], r["starts_on"],
                           r["expires_on"] or "", r["status"], r["note"]] for r in rows])

    def export_bookings(self, month=None, start=None, end=None):
        lo, hi = (start, end) if start and end else (f"{month}-01", f"{month}-31")
        rows = self.rows("""SELECT c.starts_at, c.title, c.instructor, m.name, m.email, b.status FROM bookings b
                            JOIN classes c ON c.id = b.class_id JOIN members m ON m.id = b.member_id
                            WHERE substr(c.starts_at, 1, 10) BETWEEN ? AND ? ORDER BY c.starts_at, m.name""", (lo, hi))
        return self._csv(["class_start", "class", "instructor", "member", "email", "status"],
                         [[r["starts_at"], r["title"], r["instructor"], r["name"], r["email"], r["status"]] for r in rows])
