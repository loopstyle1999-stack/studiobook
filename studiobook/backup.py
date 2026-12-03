"""Daily snapshots of an institution's database.

The whole app is one folder on one laptop. A wrong bulk import, a deleted class
or a corrupted file should be recoverable without asking anyone for help, so
every day gets one copy, and the last two weeks are kept.

Kept dependency-free and outside Flask so it can be tested on its own.
"""
import os
import sqlite3
from datetime import date, datetime

KEEP_DAYS = 14


def _folder(target_dir):
    os.makedirs(target_dir, exist_ok=True)
    return target_dir


def snapshot_name(code, day=None):
    return f"{(code or 'studio').strip()}-{(day or date.today()).isoformat()}.db"


def snapshots(target_dir, code):
    """Newest first. Names carry the date, so a plain sort is enough."""
    if not os.path.isdir(target_dir):
        return []
    prefix = f"{(code or 'studio').strip()}-"
    found = []
    for name in os.listdir(target_dir):
        if name.startswith(prefix) and name.endswith(".db"):
            path = os.path.join(target_dir, name)
            try:
                found.append({"name": name, "size": os.path.getsize(path),
                              "day": name[len(prefix):-3], "path": path})
            except OSError:
                continue
    return sorted(found, key=lambda item: item["name"], reverse=True)


def ensure_snapshot(db_path, target_dir, code, day=None, keep=KEEP_DAYS):
    """Copy the database once for this day. Returns the path, or None when it exists already."""
    folder = _folder(target_dir)
    name = snapshot_name(code, day)
    path = os.path.join(folder, name)
    if os.path.exists(path):
        return None
    source = sqlite3.connect(db_path)
    target = sqlite3.connect(path)
    try:
        with target:
            source.backup(target)
    finally:
        target.close()
        source.close()
    prune(folder, code, keep)
    return path


def prune(target_dir, code, keep=KEEP_DAYS):
    """Keep the newest `keep` snapshots for this institution, delete the rest."""
    items = snapshots(target_dir, code)
    removed = []
    for old in items[keep:]:
        try:
            os.unlink(old["path"])
            removed.append(old["name"])
        except OSError:
            pass
    return removed


def safety_copy(db_path, target_dir, code, keep=5):
    """A copy taken right before a restore.

    Kept in its own folder so it never shows up in the daily list: it exists for
    one reason, which is that the restore was the wrong choice.
    """
    folder = _folder(os.path.join(target_dir, "safety"))
    name = f"{(code or 'studio').strip()}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.db"
    path = os.path.join(folder, name)
    source = sqlite3.connect(db_path)
    target = sqlite3.connect(path)
    try:
        with target:
            source.backup(target)
    finally:
        target.close()
        source.close()
    for old in sorted(os.listdir(folder))[keep:]:
        try:
            os.unlink(os.path.join(folder, old))
        except OSError:
            pass
    return path
