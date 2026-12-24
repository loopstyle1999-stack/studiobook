"""Pages for members: log in, browse the schedule, book and cancel, see plans. Works as an installable web app."""
import os
from datetime import date, datetime, timedelta, timezone
from functools import wraps

from flask import (Response, abort, flash, jsonify, redirect, render_template, request, send_from_directory,
                   session, url_for)

from .i18n import translate
from .web import current_lang, error_text, flash_result, redirect_back, to_int


def _ics_text(value):
    """Escape a calendar field: commas, semicolons and newlines end the line early."""
    return (str(value or "").replace("\\", "\\\\").replace(",", "\\,")
            .replace(";", "\\;").replace("\n", "\\n"))


def _ics(booking, studio_name, address, lang):
    """A one-event calendar file, so a booking can land in the phone's calendar."""
    start = datetime.strptime(booking["starts_at"], "%Y-%m-%d %H:%M")
    end = start + timedelta(minutes=int(booking["duration_min"] or 60))
    stamp = "%Y%m%dT%H%M%S"
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//StudioBook//EN", "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT",
        f"UID:booking-{booking['id']}@studiobook",
        f"DTSTAMP:{datetime.now(timezone.utc).strftime(stamp)}Z",
        f"DTSTART:{start.strftime(stamp)}",
        f"DTEND:{end.strftime(stamp)}",
        f"SUMMARY:{_ics_text(booking['title'])}",
        f"LOCATION:{_ics_text(address or studio_name)}",
        f"DESCRIPTION:{_ics_text(studio_name + (' · ' + booking['instructor'] if booking['instructor'] else ''))}",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def register(app, studio, set_user_password=None):
    def member_page(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            member_id = session.get("member_id")
            if not member_id or studio.member(member_id) is None:
                session.pop("member_id", None)
                return redirect(url_for("member_login"))
            who = studio.member(member_id)
            studio.set_actor(f"member: {who['name']}")
            return view(member_id, *args, **kwargs)

        return wrapper

    @app.route("/me/login", methods=["GET", "POST"])
    def member_login():
        """Kept for old links; renders the same unified sign-in page, student tab preselected."""
        error = None
        if request.method == "POST":
            member_id, outcome = studio.login_member(request.form.get("email"), request.form.get("code"))
            if outcome == "ok":
                session["member_id"] = member_id
                session.pop("admin", None)
                return redirect(url_for("member_home"))
            error = "e_locked" if outcome == "locked" else "bad_login"
        return render_template("login.html", role="student", error=error, admin_ready=True)

    @app.post("/me/logout")
    def member_logout():
        # clear the account too, not just the membership, or /join still thinks we are signed in
        for key in ("member_id", "user_id", "group_id", "admin", "admin_id", "admin_group"):
            session.pop(key, None)
        return redirect(url_for("index"))

    @app.get("/me")
    @member_page
    def member_home(member_id):
        data = studio.portal(member_id)
        today = studio.today()
        # 预约窗口
        span = max(int(data["window_days"] or 14), 14)
        chosen = request.args.get("day", today.isoformat())
        try:
            chosen_d0 = date.fromisoformat(chosen)
        except (TypeError, ValueError):
            chosen_d0 = today
        if not (today <= chosen_d0 <= today + timedelta(days=span - 1)):
            chosen_d0 = today
        # always keep the canonical form on hand — every comparison below uses it,
        # and a bad ?day= must not blow up further down
        chosen = chosen_d0.isoformat()
        type_id = to_int(request.args.get("type"))
        classes = [c for c in data["upcoming"] if c["starts_at"][:10] == chosen and (not type_id or c["type_id"] == type_id)]

        # 给每节课补上结束时间、满座比例，并按上午/下午/晚上分组
        def enrich(c):
            hh, mm = int(c["starts_at"][11:13]), int(c["starts_at"][14:16])
            end_min = hh * 60 + mm + int(c["duration_min"] or 0)
            c = dict(c)
            c["ends_at"] = f"{(end_min // 60) % 24:02d}:{end_min % 60:02d}"
            taken = (c["capacity"] or 0) - (c["seats_left"] or 0)
            c["fill_pct"] = round(100 * taken / c["capacity"]) if c["capacity"] else 0
            return c

        classes = [enrich(c) for c in classes]
        parts = [("morning", "上午", 0, 12), ("afternoon", "下午", 12, 17), ("evening", "晚上", 17, 24)]
        groups = []
        for key, label, lo, hi in parts:
            sel = [c for c in classes if lo <= int(c["starts_at"][11:13]) < hi]
            if sel:
                groups.append({"key": key, "label": label, "label_key": f"part_{key}", "classes": sel})

        counts = {}
        for c in data["upcoming"]:
            counts[c["starts_at"][:10]] = counts.get(c["starts_at"][:10], 0) + 1
        # 下一个有课的日子（空状态时给个"去看看"）
        next_day = next((k for k in sorted(counts) if k > chosen), None)

        # ---- 月历：可翻月，窗口外的日子灰掉不可点 ----
        window_end = today + timedelta(days=span - 1)
        chosen_d = date.fromisoformat(chosen)
        first = chosen_d.replace(day=1)
        grid_start = first - timedelta(days=first.weekday())
        cells = []
        for i in range(42):
            d = grid_start + timedelta(days=i)
            iso = d.isoformat()
            cells.append({
                "iso": iso, "day": d.day,
                "in_month": d.month == first.month,
                "in_window": today <= d <= window_end,
                "count": counts.get(iso, 0),
                "is_today": d == today,
                "is_on": iso == chosen,
            })
        weeks = [cells[i:i + 7] for i in range(0, 42, 7)]
        while len(weeks) > 4 and all(not c["in_month"] for c in weeks[-1]):
            weeks.pop()
        prev_m = (first - timedelta(days=1)).replace(day=1)
        next_m = (first + timedelta(days=32)).replace(day=1)
        lang = current_lang()
        month_title = (f"{first.year} 年 {first.month} 月" if str(lang).startswith("zh")
                       else first.strftime("%B %Y"))
        wd_zh = ["一", "二", "三", "四", "五", "六", "日"]
        chosen_label = (f"{chosen_d.month} 月 {chosen_d.day} 日 · 周{wd_zh[chosen_d.weekday()]}"
                        if str(lang).startswith("zh") else chosen_d.strftime("%a, %b %d"))
        cal = {
            "title": month_title,
            "chosen_label": chosen_label,
            "chosen_count": counts.get(chosen, 0),
            "weeks": weeks,
            "prev": prev_m.isoformat() if (prev_m + timedelta(days=31)).replace(day=1) > today else None,
            "next": next_m.isoformat() if next_m <= window_end else None,
            "today": today.isoformat(),
        }
        return render_template("me_home.html", d=data, cal=cal, chosen=chosen, classes=classes, groups=groups,
                               counts=counts, next_day=next_day, today_iso=today.isoformat(),
                               type_id=type_id, tab="schedule")

    @app.get("/me/bookings")
    @member_page
    def member_bookings(member_id):
        return render_template("me_bookings.html", d=studio.portal(member_id), tab="bookings")

    @app.get("/me/account")
    @member_page
    def member_account(member_id):
        return render_template("me_account.html", d=studio.portal(member_id), tab="account")

    # ------------------------------------------------- buying a pack at the desk
    @app.get("/pay-qr")
    def pay_qr_image():
        """The studio's own WeChat/Alipay code. Public on purpose: it is meant to be scanned."""
        name = os.path.basename(studio.pay_qr() or "")
        if not name:
            abort(404)
        return send_from_directory(app.config["DATA_DIR"], name, max_age=60)

    @app.get("/me/buy/<int:plan_id>")
    @member_page
    def member_buy(member_id, plan_id):
        plan = studio.row("SELECT * FROM plans WHERE id = ? AND active = 1", (plan_id,))
        if plan is None:
            abort(404)
        return render_template("me_buy.html", plan=plan, qr=studio.pay_qr(), tab="account",
                               payments=[p for p in studio.my_payments(member_id) if p["status"] == "pending"],
                               address=studio.setting("studio_address", ""))

    @app.post("/me/pay-request")
    @member_page
    def member_pay_request(member_id):
        plan_id = to_int(request.form.get("plan_id"))
        flash_result(studio.request_payment(member_id, plan_id, request.form.get("note", "")), "pay_requested")
        return redirect(url_for("member_account"))

    @app.get("/me/notices")
    @member_page
    def member_notices(member_id):
        items = studio.notices(member_id)
        # paint the unread ones, then clear the badge — opening the list counts as reading it
        studio.mark_notices_read(member_id)
        return render_template("me_notices.html", items=items, tab="account")

    @app.get("/me/booking/<int:booking_id>.ics")
    @member_page
    def member_ics(member_id, booking_id):
        booking = studio.booking_calendar(booking_id, member_id)
        if booking is None:
            abort(404)
        body = _ics(booking, studio.studio_name(), studio.setting("studio_address", ""), current_lang())
        return Response(body, mimetype="text/calendar; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename=class-{booking_id}.ics"})

    @app.get("/me/feedback/<int:class_id>")
    @member_page
    def member_feedback(member_id, class_id):
        booking = studio.row(
            """SELECT b.status, c.title, c.starts_at FROM bookings b JOIN classes c ON c.id = b.class_id
               WHERE b.member_id = ? AND b.class_id = ?""", (member_id, class_id))
        if booking is None:
            abort(404)
        return render_template("me_feedback.html", booking=booking, class_id=class_id,
                               mine=studio.my_feedback(member_id).get(class_id), tab="bookings")

    @app.post("/me/feedback/<int:class_id>")
    @member_page
    def member_feedback_save(member_id, class_id):
        result = studio.leave_feedback(member_id, class_id, to_int(request.form.get("rating")),
                                       request.form.get("note", ""))
        flash_result(result, "feedback_saved")
        return redirect(url_for("member_bookings"))

    @app.get("/me/reschedule/<int:booking_id>")
    @member_page
    def member_reschedule(member_id, booking_id):
        data = studio.reschedule_options(member_id, booking_id)
        if data is None:
            abort(404)
        return render_template("me_reschedule.html", booking=data["booking"], options=data["options"], tab="bookings")

    @app.post("/me/reschedule/<int:booking_id>")
    @member_page
    def member_reschedule_do(member_id, booking_id):
        target = to_int(request.form.get("class_id"))
        result = studio.reschedule(booking_id, member_id, target)
        if result[1] >= 400:
            flash_result(result, "rescheduled", title="", when="")
            return redirect(url_for("member_reschedule", booking_id=booking_id))
        row = studio.row("SELECT title, starts_at FROM classes WHERE id = ?", (target,))
        flash(translate(current_lang(), "rescheduled", title=row["title"], when=row["starts_at"][5:16]), "ok")
        return redirect(url_for("member_bookings"))

    @app.post("/me/book")
    @member_page
    def member_book(member_id):
        class_id = to_int(request.form.get("class_id"))
        if request.form.get("do") == "waitlist":
            result = studio.join_waitlist(member_id, class_id, member_self=True)
            flash_result(result, "waitlisted_ok", n=result[0].get("position"))
        else:
            flash_result(studio.book(member_id, class_id, member_self=True), "booked_ok")
        return redirect_back("member_home")

    @app.post("/me/cancel/<int:booking_id>")
    @member_page
    def member_cancel(member_id, booking_id):
        flash_result(studio.cancel(booking_id, member_id=member_id), "cancelled_ok")
        return redirect_back("member_home")

    @app.post("/me/leave/<int:entry_id>")
    @member_page
    def member_leave(member_id, entry_id):
        flash_result(studio.leave_waitlist(entry_id, member_id=member_id), "removed_ok")
        return redirect_back("member_home")

    @app.post("/me/promotions/<int:booking_id>/dismiss")
    @member_page
    def member_dismiss_promotion(member_id, booking_id):
        studio.dismiss_promotion(booking_id, member_id)
        return redirect_back("member_home")

    # ------------------------------------------------------------- pet
    @app.get("/me/pet")
    @member_page
    def member_pet(member_id):
        state = studio.pet(member_id)
        lang = current_lang()
        state["title"] = translate(lang, "pet_name_%d" % (1 if state["level"] < 3 else (2 if state["level"] < 5 else 3)))
        state["labels"] = {
            "level": translate(lang, "pet_level", n=state["level"]),
            "streak": translate(lang, "pet_streak", n=state["streak"]),
            "treats": translate(lang, "pet_treats", n=state["treats"]),
            "checkin": translate(lang, "pet_checkin"),
            "checked": translate(lang, "pet_checked_today"),
            "feed": translate(lang, "pet_feed"),
        }
        return jsonify(state)

    @app.post("/me/pet/checkin")
    @member_page
    def member_pet_checkin(member_id):
        payload, status = studio.pet_checkin(member_id)
        if status >= 400:
            return jsonify(ok=False, message=error_text(current_lang(), payload)), status
        lang = current_lang()
        message = translate(lang, "pet_checked_ok")
        if payload.get("reward"):
            message = message + " " + translate(lang, "pet_streak_reward")
        return jsonify(ok=True, message=message, **payload)

    @app.post("/me/pet/feed")
    @member_page
    def member_pet_feed(member_id):
        payload, status = studio.pet_feed(member_id)
        if status >= 400:
            return jsonify(ok=False, message=error_text(current_lang(), payload)), status
        return jsonify(ok=True, message=translate(current_lang(), "pet_fed_ok"), **payload)

    @app.post("/me/profile")
    @member_page
    def member_profile(member_id):
        f = request.form
        flash_result(studio.update_profile(member_id, f.get("name"), f.get("phone")), "member_saved")
        return redirect(url_for("member_account"))

    @app.post("/me/password")
    @member_page
    def member_password(member_id):
        new_password = request.form.get("password", "")
        if set_user_password is not None and session.get("user_id"):
            # the account password lives in the registry; the member row keeps a copy for old links
            if set_user_password(session["user_id"], new_password):
                studio.set_password(member_id, new_password)
                flash(translate(current_lang(), "password_saved"), "ok")
            else:
                flash(translate(current_lang(), "e_password"), "error")
        else:
            flash_result(studio.set_password(member_id, new_password), "password_saved")
        return redirect(url_for("member_account"))
