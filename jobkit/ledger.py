"""The application ledger: one row per job that was built, sent or skipped.

The file is a tab separated text file so it opens in any editor or spreadsheet.
Columns:

    id  company  title  location  flag  url  pdf  status  note
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import config

COLUMNS = ["id", "company", "title", "location", "flag", "url", "pdf", "status", "note"]

STATUS_NAMES = {
    "ok": "sent",
    "sent": "sent",
    "submitted": "sent",
    "confirmed": "confirmed",
    "skip": "skipped",
    "skipped": "skipped",
    "failed": "failed",
    "fail": "failed",
    "draft": "draft",
}


def path() -> Path:
    return config.LEDGER


def read() -> list:
    rows = []
    file = path()
    if not file.exists():
        return rows
    for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        cells = line.split("\t")
        cells += [""] * (len(COLUMNS) - len(cells))
        rows.append(dict(zip(COLUMNS, cells)))
    return rows


def write(rows: list) -> None:
    config.ensure_dirs()
    with open(path(), "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write("\t".join(str(row.get(column, "")) for column in COLUMNS) + "\n")


def urls() -> set:
    return {row["url"] for row in read() if row["url"]}


def find(url: str) -> dict | None:
    for row in read():
        if row["url"] == url:
            return row
    return None


def add(company: str, title: str, location: str = "", url: str = "",
        pdf: str = "", status: str = "sent", note: str = "") -> dict:
    rows = read()
    ids = [int(row["id"]) for row in rows if row["id"].isdigit()]
    row = {
        "id": str(max(ids, default=0) + 1),
        "company": company,
        "title": title,
        "location": location,
        "flag": "",
        "url": url,
        "pdf": pdf,
        "status": status,
        "note": note,
    }
    rows.append(row)
    write(rows)
    return row


def stats() -> dict:
    rows = read()
    counts = {}
    for row in rows:
        name = STATUS_NAMES.get(row["status"].strip().lower(), row["status"] or "unknown")
        counts[name] = counts.get(name, 0) + 1
    return {
        "total": len(rows),
        "counts": counts,
        "companies": len({row["company"].strip().lower() for row in rows if row["company"].strip()}),
        "last": rows[-1] if rows else None,
        "updated": dt.datetime.fromtimestamp(path().stat().st_mtime).strftime("%d %b %Y %H:%M")
        if path().exists() else None,
    }


def render(rows: list, limit: int = 12) -> str:
    if not rows:
        return "The ledger is empty. Add your first row with: python -m jobkit record"
    chosen = rows[-limit:]
    lines = []
    for row in chosen:
        status = STATUS_NAMES.get(row["status"].strip().lower(), row["status"] or "?")
        lines.append(
            "%3s  %-10s  %s  |  %s  |  %s"
            % (row["id"], status, row["company"][:20], row["title"][:52], row["location"][:28])
        )
    return "\n".join(lines)
