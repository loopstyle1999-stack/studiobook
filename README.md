# studiobook

Self-hosted booking and membership management for small studios — yoga, pilates, dance,
fitness, training. One small Python app and SQLite files: no SaaS fees, no vendor lock-in.

**Status:** v0.7 — rounded type, three skies, water-tank plan cards, and the studio
tools that were missing.

## What's new in 0.7

- **Rounded type**: Quicksand for Latin and digits, ZCOOL KuaiLe for Chinese, both
  self-hosted and preloaded so Chinese no longer flashes in.
- **Three skies** — morning, afternoon and night — behind one button in the header.
  Night brings the dark UI with it, so text never lands on a background it can't sit on.
- **Plan cards are water tanks**: the level is credits left over credits total, with
  drifting waves, a glint and the odd bubble.
- **Edit a class in place** — title, coach, seats, length, type — without losing the
  roster. Raising the seats pulls people off the waitlist.
- **A change log** (`/admin/audit`) of who sold, cancelled, edited or checked in what,
  with undo for sales and hand-added credits.
- **Reports by week, month or last month**, printable week grid, CSV export by date range.
- **For students**: waitlist position, an attendance panel, expiry warnings, and a bell
  with notices — promotions off the waitlist, classes coming up, packs about to run out.
  A background sweep keeps those timely even when nobody has the app open.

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

**Windows** — double-click **`start.bat`**. It creates a private environment, installs
what it needs (first run only, needs internet), starts the server and opens the browser.
For other devices on the same Wi-Fi, use **`start-lan.bat`** instead; it prints the
address to share.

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
internet connection once installed. Data lives in `studiobook.db` next to the app.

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
| `STUDIOBOOK_SMTP_HOST` / `_PORT` / `_USER` / `_PASSWORD` / `_FROM` | — | Send the "a seat opened up" mail; skipped when unset |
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

91 tests: core booking rules, credits and waitlists, web flows, and multi-institution
behaviour (isolation, class codes, joining, leaving, team management, password resets).

## Not included

- Online payments (needs a payment provider account)
- E-mail / LINE reminders (needs provider credentials)
- Public hosting, HTTPS and backups — run it behind a reverse proxy if you expose it

## License

MIT
