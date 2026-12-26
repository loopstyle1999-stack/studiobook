"""Admin dashboard (browser login with a session cookie)."""
import os
from datetime import date, timedelta
from functools import wraps

from flask import Response, abort, flash, jsonify, redirect, render_template, request, session, url_for

from . import __version__, backup, csvimport
from .core import METHODS
from .i18n import STRINGS, translate


def _looks_like_image(data):
    """Magic bytes, not the browser's Content-Type: a renamed .exe should not land in the data folder."""
    return (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP"))
from .web import current_lang, error_text, flash_result, layout_week, redirect_back, to_int


def register(app, studio, password_ok, admin_enabled):
    def admin_actor():
        """Who is signed in, as a readable name for the audit trail."""
        admin_id = session.get("admin_id")
        registry = app.config.get("REGISTRY")
        if admin_id and registry is not None:
            try:
                row = registry.admin_by_id(admin_id)
                if row and row["email"]:
                    return row["email"]
            except Exception:
                pass
        return "teacher"

    def admin_page(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not session.get("admin"):
                return redirect(url_for("admin_login"))
            studio.set_actor(admin_actor())
            return view(*args, **kwargs)

        return wrapper

    def csv_response(text, filename):
        return Response("\ufeff" + text, mimetype="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename={filename}"})

    # ------------------------------------------------------------------ login
    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        """Kept for old links; renders the same unified sign-in page, teacher tab preselected."""
        error = None
        if request.method == "POST":
            if not admin_enabled:
                error = "admin_disabled"
            elif password_ok(request.form.get("password", "")):
                session["admin"] = True
                session.pop("member_id", None)
                return redirect(url_for("admin_dashboard"))
            else:
                error = "bad_password"
        return render_template("login.html", role="teacher", error=error, admin_ready=admin_enabled)

    @app.post("/admin/logout")
    def admin_logout():
        session.pop("admin", None)
        return redirect(url_for("admin_login"))

    # -------------------------------------------------- dashboard and schedule
    @app.get("/admin")
    @admin_page
    def admin_dashboard():
        return render_template("admin_dashboard.html", d=studio.dashboard(), page="dashboard")

    @app.get("/admin/today")
    @admin_page
    def admin_today():
        today = studio.today()
        classes = studio.list_classes(f"{today.isoformat()} 00:00", f"{(today + timedelta(days=1)).isoformat()} 00:00")
        details = [studio.class_detail(c["id"]) for c in classes]
        return render_template("admin_today.html", details=details, today=today, now=studio.now().strftime("%Y-%m-%d %H:%M"),
                               page="today")

    @app.get("/admin/schedule")
    @admin_page
    def admin_schedule():
        today = studio.today()
        try:
            anchor = date.fromisoformat(request.args.get("week", ""))
        except ValueError:
            anchor = today
        start = anchor - timedelta(days=anchor.weekday())
        type_id, instructor = to_int(request.args.get("type")), request.args.get("instructor") or None
        days = studio.week_schedule(start, type_id, instructor)
        grid = layout_week(days)
        now = studio.now()
        minute = now.hour * 60 + now.minute
        now_top = minute - grid["lo"] * 60 if grid["lo"] * 60 <= minute < grid["hi"] * 60 else None
        return render_template(
            "admin_schedule.html", days=days, grid=grid, start=start, today=today, page="schedule",
            prev_week=start - timedelta(days=7), next_week=start + timedelta(days=7),
            this_week=today - timedelta(days=today.weekday()), types=studio.list_types(active_only=True),
            instructors=studio.list_instructors(active_only=True), type_id=type_id, instructor=instructor,
            now=now.strftime("%Y-%m-%d %H:%M"), now_top=now_top)

    @app.post("/admin/schedule/copy-week")
    @admin_page
    def admin_copy_week():
        week = request.form.get("week") or studio.today().isoformat()
        result = studio.copy_week(week)
        payload, status = result
        if status < 400:
            flash(translate(current_lang(), "copied_week", n=payload["created"], skipped=payload["skipped"]),
                  "ok" if payload["created"] else "error")
        else:
            flash_result(result, "copied_week", n=0, skipped=0)
        return redirect(url_for("admin_schedule", week=week))

    @app.post("/admin/classes")
    @admin_page
    def admin_add_class():
        f = request.form
        type_id = to_int(f.get("type_id"))
        title, starts_at, instructor = f.get("title", "").strip(), f.get("starts_at", ""), f.get("instructor", "").strip()
        capacity = to_int(f.get("capacity"))
        duration = to_int(f.get("duration")) or (None if type_id else 60)
        if f.get("repeat"):
            weekdays = [to_int(d) for d in f.getlist("weekdays")]
            result = studio.add_series(title, starts_at, capacity, duration, instructor, weekdays,
                                       to_int(f.get("weeks") or 0), type_id)
            flash_result(result, "series_added", n=result[0].get("created"))
        else:
            flash_result(studio.add_class(title, starts_at, capacity, duration, instructor, type_id), "class_added")
        return redirect_back("admin_schedule")

    @app.get("/admin/classes/<int:class_id>")
    @admin_page
    def admin_class(class_id):
        detail = studio.class_detail(class_id)
        if detail is None:
            abort(404)
        return render_template("admin_class.html", d=detail, members=studio.list_members(),
                               types=studio.list_types(active_only=True),
                               instructors=studio.list_instructors(active_only=True), page="schedule")

    @app.get("/admin/classes/<int:class_id>/sheet")
    @admin_page
    def admin_class_sheet(class_id):
        """A printable sign-in sheet: the front desk ticks names off on paper."""
        detail = studio.class_detail(class_id)
        if detail is None:
            abort(404)
        start = detail["class"]["starts_at"]
        minutes = int(start[11:13]) * 60 + int(start[14:16]) + int(detail["class"]["duration_min"] or 60)
        ends_at = f"{(minutes // 60) % 24:02d}:{minutes % 60:02d}"
        return render_template("admin_sheet.html", d=detail, ends_at=ends_at,
                               address=studio.setting("studio_address", ""), page="schedule")

    @app.post("/admin/classes/<int:class_id>/edit")
    @admin_page
    def admin_edit_class(class_id):
        f = request.form
        raw_type = f.get("type_id")
        result = studio.update_class(
            class_id,
            title=f.get("title", ""),
            capacity=to_int(f.get("capacity")),
            duration=to_int(f.get("duration")),
            instructor=f.get("instructor", ""),
            type_id=(None if raw_type in (None, "") else to_int(raw_type)),
        )
        payload, status = result
        if status >= 400:
            # keep what they typed: a rejected capacity must not wipe the whole form
            detail = studio.class_detail(class_id)
            if detail is None:
                abort(404)
            flash(error_text(current_lang(), payload), "error")
            return render_template("admin_class.html", d=detail, members=studio.list_members(),
                                   types=studio.list_types(active_only=True),
                                   instructors=studio.list_instructors(active_only=True),
                                   form=f, page="schedule"), status
        flash_result(result, "class_saved")
        return redirect(url_for("admin_class", class_id=class_id))

    @app.post("/admin/classes/<int:class_id>/cancel-series")
    @admin_page
    def admin_cancel_series(class_id):
        detail = studio.class_detail(class_id)
        if detail is None or not detail["class"]["series_id"]:
            abort(404)
        result = studio.cancel_series(detail["class"]["series_id"])
        flash_result(result, "series_cancelled", n=result[0].get("classes", 0), refunded=result[0].get("refunded", 0))
        return redirect(url_for("admin_schedule"))

    @app.post("/admin/classes/<int:class_id>/no-show")
    @admin_page
    def admin_rest_no_show(class_id):
        result = studio.mark_rest_no_show(class_id)
        flash_result(result, "marked_rest_no_show", n=result[0].get("marked"))
        return redirect(url_for("admin_class", class_id=class_id))

    @app.post("/admin/classes/<int:class_id>/cancel")
    @admin_page
    def admin_cancel_class(class_id):
        result = studio.cancel_class(class_id)
        flash_result(result, "class_cancelled", n=result[0].get("refunded"))
        return redirect(url_for("admin_schedule"))

    @app.post("/admin/classes/<int:class_id>/move")
    @admin_page
    def admin_move_class(class_id):
        result = studio.move_class(class_id, request.form.get("starts_at", ""))
        if request.headers.get("X-Requested-With") == "fetch":
            payload, status = result
            if status >= 400:
                message = error_text(current_lang(), payload)
            else:
                message = translate(current_lang(), "class_moved")
            return jsonify(ok=status < 400, message=message, **payload), status
        flash_result(result, "class_moved")
        return redirect(url_for("admin_schedule"))

    @app.post("/admin/classes/<int:class_id>/resize")
    @admin_page
    def admin_resize_class(class_id):
        result = studio.resize_class(class_id, to_int(request.form.get("duration_min")))
        if request.headers.get("X-Requested-With") == "fetch":
            payload, status = result
            if status >= 400:
                try:
                    message = error_text(current_lang(), payload)
                except KeyError:
                    message = payload.get("error", "")
            else:
                message = translate(current_lang(), "class_resized")
            return jsonify(ok=status < 400, message=message, **payload), status
        flash_result(result, "class_resized")
        return redirect(url_for("admin_schedule"))

    @app.get("/admin/live")
    @admin_page
    def admin_live():
        """Tiny payload the week grid polls so seat counts stay current."""
        start = request.args.get("week") or date.today().isoformat()
        try:
            first = date.fromisoformat(start)
        except ValueError:
            first = date.today()
        end = first + timedelta(days=7)
        rows = studio.list_classes(first.isoformat() + " 00:00", end.isoformat() + " 00:00")
        return jsonify(
            now=studio.now().strftime("%Y-%m-%d %H:%M"),
            classes={
                str(c["id"]): {"b": c["booked"], "c": c["capacity"], "w": c["waitlist_size"], "left": c["seats_left"]}
                for c in rows
            },
        )

    @app.post("/admin/bookings")
    @admin_page
    def admin_book():
        f = request.form
        member_id, class_id = to_int(f.get("member_id")), to_int(f.get("class_id"))
        if f.get("do") == "waitlist":
            result = studio.join_waitlist(member_id, class_id)
            flash_result(result, "waitlisted_ok", n=result[0].get("position"))
        else:
            flash_result(studio.book(member_id, class_id), "booked_ok")
        return redirect_back("admin_class", class_id=class_id or 0)

    @app.post("/admin/bookings/<int:booking_id>/cancel")
    @admin_page
    def admin_cancel_booking(booking_id):
        refund = {"yes": True, "no": False}.get(request.form.get("refund"))
        result = studio.cancel(booking_id, refund=refund)
        payload = result[0]
        if result[1] < 400:
            ids = payload["promoted_member_ids"]
            if ids:
                marks = ",".join("?" * len(ids))
                names = ", ".join(r["name"] for r in studio.rows(f"SELECT name FROM members WHERE id IN ({marks})", ids))
                flash_result(result, "promoted_ok", names=names)
            else:
                flash_result(result, "cancelled_ok" if payload["refunded"] else "cancelled_no_refund")
            return redirect_back("admin_class", class_id=payload["class_id"])
        flash_result(result, "cancelled_ok")
        return redirect_back("admin_schedule")

    @app.post("/admin/bookings/<int:booking_id>/mark")
    @admin_page
    def admin_mark(booking_id):
        result = studio.mark(booking_id, request.form.get("status"))
        if request.headers.get("X-Requested-With") == "fetch":
            payload, status = result
            if status >= 400:
                try:
                    message = error_text(current_lang(), payload)
                except KeyError:
                    message = payload.get("error", "")
            else:
                message = translate(current_lang(), "marked_ok")
            return jsonify(ok=status < 400, message=message, **payload), status
        flash_result(result, "marked_ok")
        return redirect_back("admin_schedule")

    @app.post("/admin/waitlist/<int:entry_id>/remove")
    @admin_page
    def admin_remove_waitlist(entry_id):
        flash_result(studio.leave_waitlist(entry_id), "removed_ok")
        return redirect_back("admin_schedule")

    @app.post("/admin/reports/digest")
    @admin_page
    def admin_send_digest():
        """Post last month's numbers to the group by hand."""
        lang = current_lang()
        if not studio.webhook_config()[0]:
            flash(translate(lang, "e_no_webhook"), "error")
            return redirect(url_for("admin_reports"))
        ok, month = studio.send_monthly_digest()
        flash(translate(lang, "digest_sent" if ok else "digest_failed", month=month or ""), "ok" if ok else "error")
        return redirect(url_for("admin_reports"))

    @app.get("/admin/share")
    @admin_page
    def admin_share():
        """A big, printable QR code for the front desk: 'scan this to book a class'."""
        return render_template("admin_share.html", page="settings",
                               address=studio.setting("studio_address", ""))

    # ------------------------------------------------------- money at the desk
    @app.get("/admin/payments")
    @admin_page
    def admin_payments():
        return render_template("admin_payments.html", page="payments",
                               pending=studio.payments("pending"), history=studio.payments()[:40],
                               qr=studio.pay_qr())

    @app.post("/admin/payments/<int:request_id>/confirm")
    @admin_page
    def admin_payment_confirm(request_id):
        flash_result(studio.confirm_payment(request_id, admin_actor()), "paid_ok")
        return redirect(url_for("admin_payments"))

    @app.post("/admin/payments/<int:request_id>/reject")
    @admin_page
    def admin_payment_reject(request_id):
        flash_result(studio.reject_payment(request_id, admin_actor(), request.form.get("reason", "")),
                     "rejected_ok")
        return redirect(url_for("admin_payments"))

    @app.post("/admin/notify")
    @admin_page
    def admin_notify_save():
        flash_result(studio.save_webhook(request.form.get("webhook", ""), request.form.get("kind", "json")),
                     "notify_saved")
        return redirect(url_for("admin_settings"))

    @app.post("/admin/notify/test")
    @admin_page
    def admin_notify_test():
        url, _kind = studio.webhook_config()
        lang = current_lang()
        if not url:
            flash(translate(lang, "e_webhook_url"), "error")
            return redirect(url_for("admin_settings"))
        ok = studio.send_test_webhook(translate(lang, "notify_test_text", studio=studio.studio_name()))
        flash(translate(lang, "notify_test_ok" if ok else "notify_test_fail"), "ok" if ok else "error")
        return redirect(url_for("admin_settings"))

    @app.post("/admin/pay-qr")
    @admin_page
    def admin_pay_qr():
        """Store the studio's own WeChat/Alipay code next to the database."""
        lang = current_lang()
        if request.form.get("remove"):
            studio.set_pay_qr("")
            flash(translate(lang, "pay_qr_saved"), "ok")
            return redirect(url_for("admin_settings"))
        upload = request.files.get("qr")
        if upload is None or not upload.filename:
            flash(translate(lang, "e_qr_file"), "error")
            return redirect(url_for("admin_settings"))
        ext = os.path.splitext(upload.filename)[1].lower()
        data = upload.read(600 * 1024)
        if ext not in (".png", ".jpg", ".jpeg", ".webp") or not _looks_like_image(data):
            flash(translate(lang, "e_qr_type"), "error")
            return redirect(url_for("admin_settings"))
        if len(data) > 512 * 1024:
            flash(translate(lang, "e_qr_size"), "error")
            return redirect(url_for("admin_settings"))
        name = "pay-qr" + (".jpg" if ext in (".jpg", ".jpeg") else ext)
        with open(os.path.join(app.config["DATA_DIR"], name), "wb") as handle:
            handle.write(data)
        studio.set_pay_qr(name)
        flash(translate(lang, "pay_qr_saved"), "ok")
        return redirect(url_for("admin_settings"))

    @app.get("/admin/audit")
    @admin_page
    def admin_audit():
        per = 60
        pageno = max(1, to_int(request.args.get("page")) or 1)
        actor = request.args.get("actor") or None
        action = request.args.get("action") or None
        lang = current_lang()
        labels = {}
        for name in studio.audit_actions():
            key = "a_" + name
            labels[name] = translate(lang, key) if key in STRINGS[lang] else name
        undone = {r["ref"] for r in studio.rows("SELECT ref FROM audit_log WHERE action = 'undo'")}
        return render_template(
            "admin_audit.html",
            rows=studio.audit_log(limit=per, offset=(pageno - 1) * per, actor=actor, action=action),
            total=studio.audit_total(actor=actor, action=action),
            pageno=pageno, per=per, actor=actor, action=action,
            actors=studio.audit_actors(), labels=labels, undone=undone, page="audit")

    @app.post("/admin/audit/<int:entry_id>/undo")
    @admin_page
    def admin_undo_audit(entry_id):
        result = studio.undo_audit(entry_id)
        flash_result(result, "undone_ok")
        return redirect(url_for("admin_audit"))

    # ---------------------------------------------------------------- members
    @app.get("/admin/members")
    @admin_page
    def admin_members():
        q, flt = request.args.get("q", ""), request.args.get("filter", "all")
        return render_template("admin_members.html", members=studio.list_members(q, flt), q=q, flt=flt,
                               plans=studio.list_plans(active_only=True), page="members")

    @app.post("/admin/members")
    @admin_page
    def admin_add_member():
        f = request.form
        result = studio.add_member(f.get("name", ""), f.get("email", ""), to_int(f.get("credits") or 0),
                                   f.get("phone", ""), f.get("notes", ""))
        flash_result(result, "member_added", code=result[0].get("access_code"))
        if result[1] < 400 and request.form.get("next", "").startswith("/admin") is False:
            return redirect(url_for("admin_member", member_id=result[0]["id"]))
        return redirect_back("admin_members")

    # -------------------------------------------------- import a member list
    @app.get("/admin/members/import")
    @admin_page
    def admin_import():
        return render_template("admin_import.html", page="members", preview=None, problems=[],
                               total=0, already=0)

    @app.post("/admin/members/import")
    @admin_page
    def admin_import_preview():
        """Read the sheet, show what would happen, write nothing yet."""
        lang = current_lang()
        upload = request.files.get("csv")
        if upload is None or not upload.filename:
            flash(translate(lang, "e_import_file"), "error")
            return redirect(url_for("admin_import"))
        data = upload.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            flash(translate(lang, "e_import_big"), "error")
            return redirect(url_for("admin_import"))
        text = data.decode("utf-8-sig", "replace")
        rows, problems = csvimport.parse(text)
        path = os.path.join(app.config["DATA_DIR"], "import-pending.csv")
        try:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(text)
        except OSError:
            flash(translate(lang, "e_import_file"), "error")
            return redirect(url_for("admin_import"))
        existing = {m["email"].lower() for m in studio.list_members()}
        fresh = [row for row in rows if row["email"] not in existing]
        return render_template("admin_import.html", page="members", preview=fresh[:20], problems=problems[:20],
                               total=len(fresh), already=len(rows) - len(fresh))

    @app.post("/admin/members/import/confirm")
    @admin_page
    def admin_import_confirm():
        lang = current_lang()
        path = os.path.join(app.config["DATA_DIR"], "import-pending.csv")
        try:
            with open(path, encoding="utf-8") as handle:
                rows, _problems = csvimport.parse(handle.read())
        except OSError:
            flash(translate(lang, "e_import_file"), "error")
            return redirect(url_for("admin_import"))
        created = 0
        for row in rows:
            if studio.add_member(row["name"], row["email"], 0, row["phone"], row["notes"])[1] < 400:
                created += 1
        try:
            os.unlink(path)
        except OSError:
            pass
        flash(translate(lang, "import_done", n=created), "ok")
        return redirect(url_for("admin_members"))

    @app.get("/admin/members/<int:member_id>")
    @admin_page
    def admin_member(member_id):
        detail = studio.member_detail(member_id)
        if detail is None:
            abort(404)
        return render_template("admin_member.html", d=detail, plans=studio.list_plans(active_only=True),
                               methods=METHODS, page="members")

    @app.post("/admin/members/<int:member_id>/update")
    @admin_page
    def admin_update_member(member_id):
        f = request.form
        flash_result(studio.update_member(member_id, f.get("name"), f.get("phone"), f.get("notes")), "member_saved")
        return redirect_back("admin_member", member_id=member_id)

    @app.post("/admin/members/<int:member_id>/credits")
    @admin_page
    def admin_add_credits(member_id):
        f = request.form
        flash_result(studio.add_credits(member_id, to_int(f.get("amount")), f.get("note", "").strip()), "credits_added")
        return redirect_back("admin_members")

    @app.post("/admin/members/<int:member_id>/sell")
    @admin_page
    def admin_sell(member_id):
        f = request.form
        price = to_int(f.get("price")) if f.get("price", "").strip() else None
        result = studio.sell_plan(member_id, to_int(f.get("plan_id")), f.get("method", "cash"), price,
                                  f.get("note", ""), f.get("start") or None)
        flash_result(result, "sold_ok", name=result[0].get("name"))
        return redirect_back("admin_member", member_id=member_id)

    @app.post("/admin/purchases/<int:purchase_id>/void")
    @admin_page
    def admin_void_purchase(purchase_id):
        flash_result(studio.void_purchase(purchase_id), "voided_ok")
        return redirect_back("admin_members")

    @app.post("/admin/members/<int:member_id>/code")
    @admin_page
    def admin_reset_code(member_id):
        result = studio.reset_code(member_id)
        flash_result(result, "code_reset", code=result[0].get("access_code"))
        return redirect_back("admin_member", member_id=member_id)

    # ----------------------------------------- catalog: plans, class types, staff
    @app.get("/admin/catalog")
    @admin_page
    def admin_catalog():
        return render_template("admin_catalog.html", plans=studio.list_plans(), types=studio.list_types(),
                               instructors=studio.list_instructors(), page="catalog")

    @app.post("/admin/plans")
    @admin_page
    def admin_save_plan():
        f = request.form
        flash_result(studio.save_plan(to_int(f.get("plan_id")), f.get("name"), f.get("kind"), to_int(f.get("credits") or 0),
                                      to_int(f.get("valid_days") or 0), to_int(f.get("price") or 0), bool(f.get("active"))),
                     "plan_saved")
        return redirect(url_for("admin_catalog"))

    @app.post("/admin/types")
    @admin_page
    def admin_save_type():
        f = request.form
        flash_result(studio.save_type(to_int(f.get("type_id")), f.get("name"), f.get("color", ""), to_int(f.get("duration")),
                                      to_int(f.get("capacity")), bool(f.get("active"))), "type_saved")
        return redirect(url_for("admin_catalog"))

    @app.post("/admin/instructors")
    @admin_page
    def admin_add_instructor():
        flash_result(studio.add_instructor(request.form.get("name")), "instructor_added")
        return redirect(url_for("admin_catalog"))

    @app.post("/admin/instructors/<int:instructor_id>/toggle")
    @admin_page
    def admin_toggle_instructor(instructor_id):
        flash_result(studio.toggle_instructor(instructor_id), "saved_ok")
        return redirect(url_for("admin_catalog"))

    # ---------------------------------------------------- reports and exports
    @app.get("/admin/reports")
    @admin_page
    def admin_reports():
        month = request.args.get("month")
        period = request.args.get("period") or ("month" if not month else "")
        if month:
            r = studio.report(month)
        else:
            if period not in ("week", "month", "last_month"):
                period = "month"
            r = studio.report_period(period)
        start, end = date.fromisoformat(r["start"]), date.fromisoformat(r["end"])
        span = (end - start).days + 1
        prev = studio.report_between(start - timedelta(days=span), start - timedelta(days=1))
        return render_template("admin_reports.html", r=r, prev=prev, period=r.get("period", "month"),
                               page="reports")

    @app.get("/admin/export/members.csv")
    @admin_page
    def admin_export_members():
        return csv_response(studio.export_members(), "members.csv")

    @app.get("/admin/export/sales.csv")
    @admin_page
    def admin_export_sales():
        start, end = request.args.get("start"), request.args.get("end")
        if start and end:
            return csv_response(studio.export_sales(start=start, end=end), f"sales-{start}_{end}.csv")
        month = request.args.get("month") or studio.today().strftime("%Y-%m")
        return csv_response(studio.export_sales(month), f"sales-{month}.csv")

    @app.get("/admin/export/bookings.csv")
    @admin_page
    def admin_export_bookings():
        start, end = request.args.get("start"), request.args.get("end")
        if start and end:
            return csv_response(studio.export_bookings(start=start, end=end), f"bookings-{start}_{end}.csv")
        month = request.args.get("month") or studio.today().strftime("%Y-%m")
        return csv_response(studio.export_bookings(month), f"bookings-{month}.csv")

    # --------------------------------------------------------------- settings
    @app.route("/admin/settings", methods=["GET", "POST"])
    @admin_page
    def admin_settings():
        if request.method == "POST":
            f = request.form
            flash_result(studio.save_settings(f.get("studio_name", ""), to_int(f.get("cutoff")),
                                              to_int(f.get("window_days")), f.get("currency", ""),
                                              f.get("address", ""), to_int(f.get("promote_cutoff") or 0),
                                              festival_decor=(f.get("festival_decor") == "1")),
                         "settings_saved")
            return redirect(url_for("admin_settings"))
        registry = app.config.get("REGISTRY")
        group = registry.group_by_id(session.get("admin_group")) if registry else None
        snaps = (backup.snapshots(os.path.join(app.config["DATA_DIR"], "backups"), group["join_code"])
                 if group else [])
        last_error = ""
        log_path = os.path.join(app.config["DATA_DIR"], "error.log")
        if os.path.exists(log_path):
            try:
                with open(log_path, encoding="utf-8", errors="replace") as handle:
                    lines = [line.strip() for line in handle if line.strip()]
                stamps = [line for line in lines if line.startswith("=====")]
                last_error = (stamps[-1][6:].strip() if stamps else "") or lines[-1][:80]
            except OSError:
                pass
        return render_template("admin_settings.html", cutoff=studio.cutoff_hours(), window_days=studio.window_days(),
                               name=studio.setting("studio_name", ""),
                               address=studio.setting("studio_address", ""),
                               pay_qr=studio.pay_qr(), webhook=studio.webhook_config(), snaps=snaps,
                               promote_cutoff=studio.promote_cutoff_hours(),
                               festival_decor=studio.setting("festival_decor", "1") != "0",
                               version=__version__, db_size=studio.db_size(), last_error=last_error,
                               page="settings")
