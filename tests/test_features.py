"""The features added on 2026-12-01: editing a class, waitlist position, notices, audit trail."""
import unittest
from datetime import datetime, timedelta

from studiobook.core import Studio
from studiobook.db import connect

NOW = datetime(2026, 12, 1, 10, 0)


class Base(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        self.studio = Studio(self.db, now=lambda: NOW)
        self.studio.save_settings("Test studio", cutoff=6, window_days=21, currency="¥")

    def member(self, name="Ada", credits=5):
        found, status = self.studio.add_member(name, f"{name.lower()}@example.com", credits)
        self.assertEqual(status, 201)
        return found["id"]

    def klass(self, hours=5, capacity=2, title="Yoga"):
        starts = (NOW + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M")
        found, status = self.studio.add_class(title, starts, capacity, 60, "Ann", None)
        self.assertEqual(status, 201)
        return found["id"]


class EditClassTests(Base):
    def test_edit_changes_fields_and_keeps_bookings(self):
        mid = self.member()
        cid = self.klass()
        self.assertEqual(self.studio.book(mid, cid)[1], 201)

        payload, status = self.studio.update_class(cid, title="Yoga Flow", capacity=6, instructor="Bo")
        self.assertEqual(status, 200)
        detail = self.studio.class_detail(cid)
        self.assertEqual(detail["class"]["title"], "Yoga Flow")
        self.assertEqual(detail["class"]["instructor"], "Bo")
        self.assertEqual(len(detail["bookings"]), 1, "editing must not drop the roster")

    def test_capacity_cannot_drop_below_booked(self):
        mid = self.member()
        cid = self.klass(capacity=3)
        self.studio.book(mid, cid)
        payload, status = self.studio.update_class(cid, capacity=0)
        self.assertEqual(status, 400)
        self.assertEqual(payload["code"], "e_capacity_below_booked")

    def test_raising_capacity_pulls_from_the_waitlist(self):
        first, second = self.member("Ada"), self.member("Bo")
        cid = self.klass(capacity=1)
        self.studio.book(first, cid)
        self.assertEqual(self.studio.join_waitlist(second, cid)[1], 201)

        self.studio.update_class(cid, capacity=2)
        detail = self.studio.class_detail(cid)
        self.assertEqual([b["member_id"] for b in detail["bookings"]], [first, second])
        self.assertEqual(detail["waiting"], [])

    def test_duration_is_validated(self):
        cid = self.klass()
        self.assertEqual(self.studio.update_class(cid, duration=2)[1], 400)
        self.assertEqual(self.studio.update_class(cid, duration=45)[1], 200)

    def test_empty_title_is_refused(self):
        cid = self.klass()
        self.assertEqual(self.studio.update_class(cid, title="  ")[1], 400)


class NoShowTests(Base):
    def test_rest_of_the_roster_can_be_marked_at_once(self):
        a, b = self.member("Ada"), self.member("Bo")
        cid = self.klass()
        self.studio.book(a, cid)
        self.studio.book(b, cid)
        first = self.studio.class_detail(cid)["bookings"][0]["id"]
        self.studio.mark(first, "attended")

        payload, status = self.studio.mark_rest_no_show(cid)
        self.assertEqual(status, 200)
        self.assertEqual(payload["marked"], 1)
        statuses = {b["id"]: b["status"] for b in self.studio.class_detail(cid)["bookings"]}
        self.assertEqual(statuses[first], "attended")
        self.assertEqual(sorted(statuses.values()), ["attended", "no_show"])

    def test_running_it_twice_changes_nothing(self):
        mid = self.member()
        cid = self.klass()
        self.studio.book(mid, cid)
        self.studio.mark_rest_no_show(cid)
        self.assertEqual(self.studio.mark_rest_no_show(cid)[0]["marked"], 0)


class WaitlistPositionTests(Base):
    def test_position_counts_from_the_front(self):
        ids = [self.member(f"P{i}") for i in range(3)]
        cid = self.klass(capacity=1)
        self.studio.book(ids[0], cid)          # takes the only seat
        for mid in ids[1:]:                     # the other two queue up
            self.assertEqual(self.studio.join_waitlist(mid, cid)[1], 201)

        second = self.studio.portal(ids[2])
        entry = next(c for c in second["upcoming"] if c["id"] == cid)
        self.assertEqual((entry["wait_pos"], entry["wait_total"]), (2, 2))

        first = self.studio.portal(ids[1])
        entry = next(c for c in first["upcoming"] if c["id"] == cid)
        self.assertEqual(entry["wait_pos"], 1)

        booked = self.studio.portal(ids[0])
        entry = next(c for c in booked["upcoming"] if c["id"] == cid)
        self.assertIsNone(entry["wait_pos"], "a booked member is not in the queue")


class NoticeTests(Base):
    def test_a_class_within_a_day_leaves_one_notice(self):
        mid = self.member()
        cid = self.klass(hours=5)
        self.studio.book(mid, cid)

        self.studio.portal(mid)
        self.studio.portal(mid)  # looking twice must not duplicate it
        notices = self.studio.notices(mid)
        self.assertEqual([n["kind"] for n in notices], ["soon"])
        self.assertEqual(notices[0]["data"]["title"], "Yoga")

    def test_unread_count_clears_when_read(self):
        mid = self.member()
        cid = self.klass(hours=5)
        self.studio.book(mid, cid)
        self.studio.portal(mid)
        self.assertEqual(self.studio.unread_notices(mid), 1)
        self.studio.mark_notices_read(mid)
        self.assertEqual(self.studio.unread_notices(mid), 0)

    def test_promotion_leaves_a_notice(self):
        a, b = self.member("Ada"), self.member("Bo")
        cid = self.klass(capacity=1)
        self.studio.book(a, cid)
        self.studio.join_waitlist(b, cid)
        booking = self.studio.class_detail(cid)["bookings"][0]["id"]
        self.studio.cancel(booking)

        kinds = [n["kind"] for n in self.studio.notices(b)]
        self.assertIn("promo", kinds)

    def test_expiring_pack_is_flagged(self):
        mid = self.member()
        self.db.execute(
            "UPDATE purchases SET expires_on = ? WHERE member_id = ?",
            ((NOW + timedelta(days=3)).date().isoformat(), mid))
        self.db.commit()
        portal = self.studio.portal(mid)
        self.assertEqual(len(portal["expiring"]), 1)
        self.assertEqual(portal["expiring"][0]["days_left"], 3)


class AuditTests(Base):
    def test_credit_change_is_recorded_with_the_actor(self):
        mid = self.member()
        self.studio.set_actor("teacher@example.com")
        self.studio.add_credits(mid, 3, "birthday gift")

        rows = self.studio.audit_log()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["actor"], "teacher@example.com")
        self.assertEqual(rows[0]["action"], "credit_add")
        self.assertIn("+3", rows[0]["detail"])

    def test_cancelling_a_booking_is_recorded(self):
        mid = self.member()
        cid = self.klass()
        booking = self.studio.book(mid, cid)[0]["id"]
        self.studio.cancel(booking)
        actions = [r["action"] for r in self.studio.audit_log()]
        self.assertIn("booking_cancel", actions)

    def test_filters_and_counts(self):
        mid = self.member()
        self.studio.set_actor("a@example.com")
        self.studio.add_credits(mid, 1)
        self.studio.set_actor("b@example.com")
        self.studio.add_credits(mid, 1)

        self.assertEqual(self.studio.audit_total(), 2)
        self.assertEqual(self.studio.audit_total(actor="a@example.com"), 1)
        self.assertEqual(len(self.studio.audit_log(actor="b@example.com")), 1)
        self.assertEqual(sorted(self.studio.audit_actors()), ["a@example.com", "b@example.com"])

    def test_an_action_without_an_actor_is_marked_system(self):
        mid = self.member()
        self.studio.add_credits(mid, 1)
        self.assertEqual(self.studio.audit_log()[0]["actor"], "system")


class UndoTests(Base):
    def test_credits_added_by_hand_can_be_taken_back(self):
        mid = self.member(credits=0)
        self.studio.add_credits(mid, 3)
        entry = self.studio.audit_log()[0]
        self.assertEqual(entry["action"], "credit_add")
        self.assertEqual(self.studio.balances().get(mid, {}).get("credits", 0), 3)

        payload, status = self.studio.undo_audit(entry["id"])
        self.assertEqual(status, 200)
        self.assertEqual(self.studio.balances().get(mid, {}).get("credits", 0), 0)

    def test_undo_voids_only_the_pack_that_was_added(self):
        mid = self.member(credits=0)
        self.studio.add_credits(mid, 4)
        self.studio.add_credits(mid, 2)
        second = self.studio.audit_log()[0]
        self.studio.undo_audit(second["id"])
        self.assertEqual(self.studio.balances().get(mid, {}).get("credits", 0), 4)

    def test_the_same_entry_cannot_be_undone_twice(self):
        mid = self.member(credits=0)
        self.studio.add_credits(mid, 2)
        entry = self.studio.audit_log()[0]
        self.studio.undo_audit(entry["id"])
        self.assertEqual(self.studio.undo_audit(entry["id"])[1], 409)

    def test_a_sale_can_be_voided_from_the_log(self):
        plan, status = self.studio.save_plan(None, "10 pack", "pack", 10, 0, 1000)
        self.assertIn(status, (200, 201))
        mid = self.member(credits=0)
        sold, status = self.studio.sell_plan(mid, plan["id"], price=1000)
        self.assertEqual(status, 201)
        entry = next(r for r in self.studio.audit_log() if r["action"] == "sale")

        self.assertEqual(self.studio.undo_audit(entry["id"])[1], 200)
        self.assertEqual(self.studio.balances().get(mid, {}).get("credits", 0), 0)


if __name__ == "__main__":
    unittest.main()
