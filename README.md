# studiobook

Self-hosted booking and membership management for small studios — yoga, pilates, dance,
fitness, training. One small Python app and SQLite files: no SaaS fees, no vendor lock-in.

**Status:** v0.8 — a double-click desktop start, one-Wi-Fi sharing with a scannable
QR code, and the rounded type, three skies and water-tank plan cards from 0.7.

## What's new in 0.8

- **It behaves like a program.** Double-clicking `start.bat` starts the server *and*
  opens it in its own window (Edge/Chrome app mode: no tabs, no address bar). A second
  double-click re-opens the running copy instead of starting another server, and a busy
  port rolls over to the next free one automatically.
- **`make-shortcut.bat`** puts a StudioBook icon on the desktop, so it starts like any
  other app.
- **Sharing on one Wi-Fi is a real feature, not a printed URL.** `start-lan.bat` asks
  Windows once for firewall permission, then Settings → *LAN sharing* shows the address
  as a **scannable QR code** plus the class code, with a printable full-screen version
  for the front desk.
- **`segno`** is the only new dependency, for real QR codes (the old badge was decorative).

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
what it needs (first run only, needs internet), then opens StudioBook in its own window.
Want a desktop icon? Run **`make-shortcut.bat`** once.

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

1. On the computer that will keep the data, double-click **`start-lan.bat`**.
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

123 tests: core booking rules, credits and waitlists, web flows, multi-institution
behaviour (isolation, class codes, joining, leaving, team management, password resets),
and the launcher/QR sharing helpers.

## Not included

- Online payments (needs a payment provider account)
- E-mail / LINE reminders (needs provider credentials)
- Public hosting, HTTPS and backups — run it behind a reverse proxy if you expose it

## License

MIT
