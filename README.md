# studiobook

Self-hosted booking and membership management for small studios — yoga, pilates, dance,
fitness, training. One small Python app and SQLite files: no SaaS fees, no vendor lock-in.

> 中文完整流程（从下载到学员约课）：[`docs/使用手册.md`](docs/使用手册.md)

**Status:** v0.16 — a double-click desktop start, one-Wi-Fi sharing, a front desk that
keeps up, money without a merchant account, a timetable that explains itself, a report
that arrives on its own, and a room that changes with the calendar.

## What's new in 0.16

- **The background knows what day it is.** Thirteen festivals decorate the page by
  themselves, with no setting to remember: lanterns and a lion for Spring Festival, the
  moon and a rabbit for Mid-Autumn, a tree and a snowman for Christmas, fireworks for
  New Year, a zongzi and a dragon boat for Dragon Boat, and so on — each a few days
  before and after the date. Lunar dates come from a small table (2024–2036), so it
  works offline.
- They sit behind the content, never take a click, are hidden when printing, step
  around the admin sidebar and the member tab bar, thin out on phones, and freeze under
  `prefers-reduced-motion`.
- **Settings → Festival decorations** turns the whole thing off for a plain background.

## What's new in 0.15

- **Ratings reach the numbers.** The report and the monthly digest now carry the average
  star rating, and the by-coach table has a rating column, so "who teaches well" is a
  number next to attendance instead of a feeling.
- **A member's history is grouped by month** instead of one long list.
- **Rounder corners.** Cards, dialogs, buttons, inputs and toasts go from 2px to 12px;
  status pills become capsules; the schedule blocks get a soft 7px. The paper-and-ink
  bones stay — only the corners softened.

## What's new in 0.14

- **The month writes itself up.** On the first sweep after the month turns, last month's
  numbers (revenue, classes, fill, attendance, new members, best seller) are posted to
  the reminder webhook. A month with no business is skipped. Reports also has a
  *Post to group* button for when you want it now.
- **Waitlist cutoff.** Within N hours of the start, a cancellation no longer promotes
  the waitlist automatically — the desk decides (0 keeps today's always-promote).
- **Students rate the classes they attended.** One to five stars plus a note, editable;
  the average and the comments sit on the class page, the history list shows the stars.
- **Motion, second pass**: the sidebar stays put while the content moves between pages
  (named view transitions), in-place day switches morph instead of blinking, dialog
  backdrops fade, toasts land with weight, and the star control answers the pointer.
  Everything falls back to a still page under `prefers-reduced-motion`.

## What's new in 0.13

- **Moving a class tells the people in it.** Dragging a class to another slot used to
  happen silently; now everyone booked gets "moved: Friday 18:30 → Saturday 10:00", and
  the old reminder is dropped so they are not told two different times.
- **Dragging obeys the same rule as editing**: one coach cannot end up in two rooms.
- **Cancelling a class tells everyone** and the notice says the credit is back.
- **Cancel the rest of a series in one go** — the class page offers it when the class is
  part of a weekly series; each remaining class is refunded and everyone notified.
- **Students can change class themselves** instead of cancel-then-rebook: the booking
  moves as it is, the credit never leaves, and the freed seat goes to the waitlist.
- **Refusals speak human.** Error codes with placeholders ("cancel up to {hours} hours
  before") raised a 500 in the async endpoints instead of showing the sentence.

## What's new in 0.12

- **Restore is a button now.** Settings lists the daily snapshots with *Download* and
  *Restore*; restoring keeps a copy of the current data first, so choosing the wrong day
  is itself undoable. Old snapshots are migrated on the way back in.
- The first-run question "what happens if I break something?" finally has a short answer.

## What's new in 0.11

- **A copy of yesterday, automatically.** One snapshot per day, the last 14 kept next to
  the database; Settings lists them with sizes and a download link, plus "back up now".
  A wrong import or a deleted class is no longer permanent.
- **Bring the spreadsheet.** Import members from the CSV the studio already keeps —
  Chinese or English headers, preview of exactly who will be added, duplicates skipped,
  unusable lines listed with their line number.
- **The owner hears about money.** "I have paid" also posts to the reminder webhook, so
  the confirmation does not wait for someone to open the dashboard.
- **A status line in Settings**: version, database size, whether reminders are on, and
  the last error — the three questions worth asking when something looks wrong.

## What's new in 0.10

- **Sell packs without a payment gateway.** Upload the WeChat/Alipay code the studio
  already uses; students tap a plan, scan, and press "I have paid". The request lands in
  **Payments**, one confirm adds the credits and records the sale — no merchant account,
  no API keys, no reconciliation.
- **Reminders leave the app.** The bell only rings while someone is looking, so the same
  notices can now go out by **e-mail** or by **webhook** (WeCom / DingTalk / Feishu group
  bots, or most SMS gateways): class tomorrow, pack expiring, waitlist promotion. Paste
  the URL in **Settings → Reminders**, press *Send a test*, done — no server restart.
  One POST per notice, never twice.
- Both are off until configured, and the app behaves exactly as before without them.

## What's new in 0.9

Everything here came from watching how the mature booking tools handle the two
moments that actually hurt: *deciding to book* and *opening the door*.

- **The coach cannot be in two rooms.** Adding, editing or repeating a class is
  refused when that coach already teaches something that overlaps, and the message
  names the class and time instead of a generic error.
- **Copy last week.** The timetable is the same most weeks; one link under the week
  date repeats it, skipping anything that already exists or clashes. Running it
  twice changes nothing.
- **Know what a tap costs.** Each class card shows which pack the booking would
  spend and how many are left ("Uses 10-class card · 3 left"), and the button is
  disabled with a reason when there is nothing to spend.
- **Cancellation is a countdown, not a surprise.** "Can cancel for 16 more hours"
  sits under every booking, and says so plainly once the window has closed.
- **Add to calendar.** Every booking downloads a one-event `.ics`, with the studio
  address as the location.
- **Next class, at the top.** The student home opens with "Next class · today 18:30".
- **The dashboard counts loose ends**: classes that started and still need marking,
  people waiting, packs expiring today — each one a link.
- **A printable sign-in sheet** per class: name, phone, a tick column, blank rows up
  to capacity, and the waitlist at the bottom.
- **An address setting** that flows to the student page, the calendar file and the
  share page.
- **404 and 500 pages that look like the app**, plus eight indexes so a studio with
  seasons of history still opens the week view instantly.

0.8 brought the desktop start (`开始使用.bat`) and LAN sharing with a QR code.

## What it does

**Multi-institution.** One deployment serves many studios. Each institution has its own
database, its own class code, its own students, schedule and reports. Nothing is shared
between institutions.

**Students** sign up with an e-mail and password, join a class by typing the code their
teacher gave them, then book from a phone-first web app (installable to the home screen).
They see a month calendar, filter by class type, book or join a waitlist, cancel, and
track their credit packs and memberships. Teachers can set a new password for a
student who is locked out.

**Teachers** sign in with their admin e-mail and password and get a dashboard: today's
classes, check-in, a timeline week view, members, plans and sales, reports with CSV
export, class types and instructors, the class code to share, and a one-click database
backup of their own institution.

**Money** is recorded, not processed: sell a pack at the desk, or let the student pay
with the studio's own WeChat/Alipay code and confirm the transfer in one tap. Credits,
expiry dates and the change log follow automatically.

**Languages:** English, Traditional Chinese, Simplified Chinese. Add `?lang=en`,
`?lang=zh-Hant` or `?lang=zh-Hans` to any URL, or let the browser decide.

## Screenshots

| Sign in | Teacher dashboard |
|---|---|
| ![Sign in](docs/screenshots/login.jpg) | ![Teacher dashboard](docs/screenshots/admin.jpg) |
| One page, student and teacher | Today, the class code, credits running low |

| Student schedule | On a phone |
|---|---|
| ![Student schedule](docs/screenshots/schedule.jpg) | ![Phone](docs/screenshots/phone.jpg) |
| Book and cancel without leaving the page | Installs to the home screen |

## Quick start

**Windows** — double-click **`开始使用.bat`**. That is the whole install: it creates a
private environment, installs what it needs (first run only, needs internet), puts a
StudioBook icon on the desktop, lets Windows through the firewall once, and opens the
app in its own window. From then on, the desktop icon is enough.

| File | What it does |
|---|---|
| `开始使用.bat` | everything, LAN included — the one to double-click |
| `start.bat` | this computer only |
| `start-lan.bat` | share on the local network (what the desktop icon runs) |
| `allow-lan.bat` | re-add the firewall rule if you said No to Windows |
| `make-shortcut.bat` | (re)create the desktop icon |

**macOS / Linux**

```bash
git clone https://github.com/loopstyle1999-stack/studiobook.git
cd studiobook
./start.sh          # ./start.sh lan to share on the local network
```

**Any platform, by hand**

```bash
python3 -m venv .venv
.venv/bin/pip install -e .        # Windows: .venv\Scripts\pip install -e .
.venv/bin/python -m studiobook.app
```

Python 3.10 or newer. Nothing else is required — no database server, no Node, no
internet connection once installed. Data lives in `studiobook.db` next to the app, so
`git pull` updates the code without touching the studio's data.

## Use it with the whole studio on one Wi-Fi

One computer runs StudioBook; everyone else — phones, the front desk tablet, the
teacher's laptop — uses it in a browser. No accounts to create anywhere else, no
internet needed.

1. On the computer that will keep the data, double-click **`开始使用.bat`** (or
   `start-lan.bat` once the environment exists).
   Windows asks once for firewall permission — say **Yes**; the rule is remembered.
2. The window prints the address, e.g. `http://192.168.1.5:5000/login`.
3. In StudioBook, open **Settings → LAN sharing**. It shows that address as a **QR
   code** and the class code. Students scan it with a phone camera and sign in — no
   typing a URL.
4. Press **Print** on the same page to pin the QR code at the front desk.

Notes: the computer must stay awake and on the same Wi-Fi; give it a fixed address in
the router if you want the QR code to keep working after a reboot. Everything is
plain HTTP on the local network — do not forward the port to the internet. If phones
cannot connect, run **`allow-lan.bat`** once (it asks for administrator permission and
adds the firewall rule for private networks only).

## First run

1. Open **http://127.0.0.1:5000**.
2. Teacher tab → **"New here? Create an institution"**. A fresh install has no admin
   account yet, so this is the way in: pick the studio name, an e-mail and a password.
   (If you would rather have a fixed `admin@local` account, put a password in
   `admin-password.txt` next to the database before the first start.)
3. The dashboard shows the institution's **6-character class code**. Share it with
   students; they sign up, type the code, and land on the schedule.

The install starts empty — that is the point. To look around with realistic data
instead, run `python seed.py` **on a fresh install, before the first start**: it replaces
the database with a demo studio (two weeks of history, three weeks of classes). Running
it later wipes the institution that already lives in that file.

Other institutions can be added later from the same sign-in page; each one gets its own
database, its own class code and its own students, and nothing is shared between them.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `STUDIOBOOK_DB` | `studiobook.db` | Database path; everything else lives next to it |
| `PORT` | `5000` | Port to listen on |
| `STUDIOBOOK_HOST` | `127.0.0.1` | `0.0.0.0` to accept other machines (the `lan` scripts do this) |
| `STUDIOBOOK_ADMIN_PASSWORD` | — | Creates `admin@local` with this password on first start |
| `STUDIOBOOK_SECRET` | generated | Session signing key; generated once and kept in `.secret-key` |
| `STUDIOBOOK_BRAND` | `跃动` | Name shown on the sign-in page before anyone logs in |
| `STUDIOBOOK_NO_BROWSER` | — | Set to `1` to stop the start scripts opening a browser |
| `STUDIOBOOK_SMTP_HOST` / `_PORT` / `_USER` / `_PASSWORD` / `_FROM` | — | Send notices by e-mail; skipped when unset |
| `STUDIOBOOK_WEBHOOK_URL` | — | POST each notice as JSON here; the Settings page field wins over this |
| `STUDIOBOOK_WEBHOOK_KIND` | `json` | `wecom` sends the WeCom group-bot shape instead |
| `STUDIOBOOK_OUTBOX_LANG` | `zh-Hans` | Language of outgoing reminders |
| `STUDIOBOOK_SWEEP_SECONDS` | `1800` | How often the notice sweep runs |
| `STUDIOBOOK_NO_SWEEP` | — | Set to `1` to turn the notice sweep off |

## How the data is organised

```
registry.db                 accounts, institutions, admins, memberships
studiobook.db               institution #1 (the original database)
tenants/tenant-xxxxxxxx.db  every institution created later
```

`studiobook/core.py` stays single-tenant: one `Studio` object is one institution, so
scheduling, credits, waitlists and reports never deal with tenant filters. The registry
only answers "who is this person, and which institution are they looking at".

## Tests

```bash
pip install -e . pytest
python -m pytest -q
```

238 tests: core booking rules, credits and waitlists, web flows, multi-institution
behaviour (isolation, class codes, joining, leaving, team management, password resets),
the launcher/QR sharing helpers, the first-run flow, coach clashes, week copying,
calendar files, translation completeness, the payment QR flow, webhook delivery, daily snapshots, restoring one, CSV import, and moving/cancelling/changing classes, feedback, the monthly digest, the waitlist cutoff, ratings in reports, history grouping, and the festival calendar.

## When something goes wrong

A 500 page means the server hit an error. It writes the full traceback to **`error.log`**
next to `studiobook.db` and says so on the page — send that file along with what you
clicked, instead of a screenshot of the error.

The usual cause of "this page worked yesterday" is **an old copy still running**: after
`git pull` the templates on disk are new, while a window opened before the update is still
serving the old code, and the two no longer match. Close the black window and start
StudioBook again. `http://127.0.0.1:5000/healthz` reports the version a running copy is on,
and the launcher warns when the copy it finds is older than the folder.

## Not included

- Online payments (needs a payment provider account)
- E-mail / LINE reminders (needs provider credentials)
- Public hosting, HTTPS and backups — run it behind a reverse proxy if you expose it

## License

MIT
