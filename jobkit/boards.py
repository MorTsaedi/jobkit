"""Find fresh roles on public job boards.

Ashby publishes every board as JSON, so jobkit can read it without a browser
and without a login. The profile lists the boards to read and the filters to
use; the ledger removes roles that were already handled.
"""

from __future__ import annotations

import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import config, ledger

API = "https://api.ashbyhq.com/posting-api/job-board/%s"


def fetch_board(slug: str, timeout: int = 20) -> tuple:
    """Return (slug, jobs). A board that fails is skipped, not fatal."""
    request = urllib.request.Request(
        API % slug, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return slug, json.load(response).get("jobs", [])
    except Exception:
        return slug, []


def scan(profile: dict | None = None, include_seen: bool = False) -> dict:
    """Read every board in the profile and return the roles that pass the filters."""
    profile = profile or config.load_profile()
    settings = profile.get("boards", {})
    slugs = [slug.strip() for slug in settings.get("slugs", []) if slug.strip()]
    if not slugs:
        raise config.SetupError("no boards are listed in data/profile.json (boards.slugs).")

    include = re.compile(settings.get("title_include", "."), re.I)
    exclude = re.compile(settings["title_exclude"], re.I) if settings.get("title_exclude") else None
    locations = re.compile(settings["locations"], re.I) if settings.get("locations") else None

    live, rows = [], []
    with ThreadPoolExecutor(max_workers=16) as pool:
        for slug, jobs in pool.map(fetch_board, slugs):
            if not jobs:
                continue
            live.append((slug, len(jobs)))
            for job in jobs:
                title = (job.get("title") or "").strip()
                location = (job.get("location") or "").strip()
                url = job.get("jobUrl") or ""
                if not url or not include.search(title):
                    continue
                if exclude and exclude.search(title):
                    continue
                if locations and not locations.search(location):
                    continue
                rows.append(
                    {"company": slug, "title": title, "location": location, "url": url}
                )

    handled = ledger.urls()
    seen, fresh, skipped = set(), [], 0
    for row in sorted(rows, key=lambda item: (item["company"], item["title"])):
        if row["url"] in seen:
            continue
        seen.add(row["url"])
        if row["url"] in handled and not include_seen:
            skipped += 1
            continue
        fresh.append(row)

    return {
        "roles": fresh,
        "boards_read": len(live),
        "boards_available": len(slugs),
        "already_handled": skipped,
        "live": live,
    }


def render(roles: list) -> str:
    """A plain table that looks the same in every terminal."""
    if not roles:
        return "No new role matches your filters. Try again later, or add more boards."
    company_w = min(max(len(r["company"]) for r in roles), 18)
    title_w = min(max(len(r["title"]) for r in roles), 58)
    lines = []
    for index, role in enumerate(roles, 1):
        company = role["company"][:company_w].ljust(company_w)
        title = role["title"][:title_w].ljust(title_w)
        lines.append("%3d  %s  %s  %s" % (index, company, title, role["location"]))
        lines.append("     %s" % role["url"])
    return "\n".join(lines)
