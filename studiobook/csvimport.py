"""Read a member list out of the CSV a studio exported from Excel.

Studios arrive with a spreadsheet, not with an empty app. This turns that sheet
into rows the app can add, and refuses to guess when a line is unusable — the
import screen shows exactly what will happen before anything is written.
"""
import csv
import io

# The same column under different names: Chinese sheets, English sheets, and the
# header our own export writes.
HEADERS = {
    "name": ("name", "姓名", "名字", "学员", "会员", "会员姓名"),
    "email": ("email", "e-mail", "邮箱", "电子邮箱", "邮件", "邮箱地址"),
    "phone": ("phone", "mobile", "电话", "手机", "手机号", "联系电话"),
    "notes": ("notes", "note", "备注", "说明"),
}


def _header_key(cell):
    cleaned = (cell or "").strip().lower().lstrip("\ufeff")
    for field, names in HEADERS.items():
        if cleaned in names:
            return field
    return None


def _sniff(text):
    first = text.splitlines()[0] if text.splitlines() else ""
    for delimiter in (",", ";", "\t"):
        if first.count(delimiter) >= 1:
            return delimiter
    return ","


def parse(text):
    """Return (rows, problems). Rows are dicts; problems are (line_number, reason)."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return [], [(0, "e_import_empty")]
    delimiter = _sniff(text)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    raw = [row for row in reader if any((cell or "").strip() for cell in row)]
    if not raw:
        return [], [(0, "e_import_empty")]

    mapping = {}
    first = [_header_key(cell) for cell in raw[0]]
    if any(first):
        mapping = {index: field for index, field in enumerate(first) if field}
        body = raw[1:]
        offset = 2  # the header was line 1
    else:
        # no header: assume name, email, phone, notes
        mapping = {0: "name", 1: "email", 2: "phone", 3: "notes"}
        body = raw
        offset = 1

    rows, problems = [], []
    seen = set()
    for number, cells in enumerate(body, start=offset):
        item = {"name": "", "email": "", "phone": "", "notes": ""}
        for index, field in mapping.items():
            if index < len(cells):
                item[field] = (cells[index] or "").strip()
        if not item["name"] and not item["email"]:
            continue
        if not item["name"]:
            problems.append((number, "e_import_no_name"))
            continue
        if "@" not in item["email"]:
            problems.append((number, "e_import_bad_email"))
            continue
        key = item["email"].lower()
        if key in seen:
            problems.append((number, "e_import_duplicate"))
            continue
        seen.add(key)
        item["email"] = key
        rows.append(item)
    return rows, problems
