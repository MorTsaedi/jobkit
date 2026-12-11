"""Build a tailored, truthful resume PDF.

The job description is read from a link or a text file. Its keywords reorder
the approved bullets, projects and skills rows from ``data/facts.json``. No new
sentence is written: every line is a fact the candidate already approved.

The last page of ``data/master-resume.pdf`` (the recommendation letter) is
copied unchanged and becomes page 3 of the output, so the normal result is a
three page PDF: resume, resume continued, letter.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from . import config

try:
    from pypdf import PdfReader, PdfWriter
except ImportError:  # pragma: no cover
    PdfReader = PdfWriter = None


# ------------------------------------------------------------------ design
# Values measured from the master resume (A4, coordinates in points).
PAGE_W, PAGE_H = 595.276, 841.890
LEFT = 45.685
RIGHT = 549.591
MARK = 39.685
TEXT_IND = 52.60

NAVY = HexColor("#16283F")
ACCENT = HexColor("#1F3A5F")
BODY = HexColor("#1B1B1B")
MUTED = HexColor("#5C5C5C")
RULE = HexColor("#D9D6CF")

S_NAME, S_TAG, S_CONTACT, S_SECTION = 25.0, 8.4, 8.2, 8.6
S_BODY, S_ROLE, S_META, S_BULLET, S_FOOT = 9.0, 10.0, 8.6, 8.0, 7.0
TAG_SPACE = 1.19
SECTION_SPACE = 1.28

NAME_FONT = "NotoSerif-Bold"
TAG_FONT = "NotoSans-SemiBold"
BODY_FONT = "NotoSans"
BOLD_FONT = "NotoSans-Bold"
ITAL_FONT = "NotoSans-Italic"

FONT_FILES = {
    "NotoSans": "NotoSans-Regular.ttf",
    "NotoSans-SemiBold": "NotoSans-SemiBold.ttf",
    "NotoSans-Bold": "NotoSans-Bold.ttf",
    "NotoSans-Italic": "NotoSans-Italic.ttf",
    "NotoSerif-Bold": "NotoSerif-Bold.ttf",
}


def register_fonts() -> None:
    missing = [f for f in FONT_FILES.values() if not (config.FONTS / f).exists()]
    if missing:
        raise config.SetupError(
            "font files are missing in %s: %s" % (config.FONTS, ", ".join(missing))
        )
    for name, file_name in FONT_FILES.items():
        pdfmetrics.registerFont(TTFont(name, str(config.FONTS / file_name)))


# ------------------------------------------------------------ relevance
def jd_tags(text: str, keywords: dict) -> set:
    low = text.lower()
    found = set()
    for word, tags in keywords.items():
        if word in low:
            found.update(tags)
    return found


def score(item: dict, tags: set) -> int:
    return len(set(item.get("tags", [])) & tags)


def order(items: list, tags: set) -> list:
    """Most relevant first. Ties keep the order of the fact file."""
    return sorted(items, key=lambda item: -score(item, tags))


def skill_rows(skills: list, extras: dict, tags: set, cap: int = 92) -> list:
    """Approved skill rows in relevance order, with requested extras added."""
    rows = []
    for skill in order(skills, tags):
        text = skill["text"]
        additions = []
        for tag, name in extras.get(skill["id"], []):
            if tag not in tags or name.lower() in text.lower():
                continue
            if len(", ".join(additions + [name])) > cap:
                continue
            additions.append(name)
        if additions:
            text = text + ", " + ", ".join(additions)
        rows.append((skill["label"], text))
    return rows


# ------------------------------------------------------------- job text
def fetch_jd(url: str) -> tuple[str, str, str]:
    """Return (role, location, description text) for a job link."""
    match = re.search(r"jobs\.ashbyhq\.com/([^/]+)/([0-9a-f-]{36})", url)
    if match:
        slug, job_id = match.group(1), match.group(2)
        api = "https://api.ashbyhq.com/posting-api/job-board/%s" % slug
        request = urllib.request.Request(api, headers={"User-Agent": "Mozilla/5.0"})
        data = json.load(urllib.request.urlopen(request, timeout=25))
        for job in data.get("jobs", []):
            if job.get("id") == job_id:
                body = job.get("descriptionPlain") or ""
                if not body:
                    body = re.sub(r"<[^>]+>", " ", job.get("descriptionHtml") or "")
                parts = [job.get("title", ""), job.get("location") or "", body]
                return job.get("title", ""), job.get("location") or "", html.unescape(" ".join(parts))
        raise config.SetupError(
            "this job is not on the %s board any more. It may be closed." % slug
        )
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(request, timeout=25).read().decode("utf-8", "replace")
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    return "", "", html.unescape(re.sub(r"<[^>]+>", " ", text))


# --------------------------------------------------------------- layout
def wrap(text: str, font: str, size: float, width: float) -> list:
    words = text.split()
    lines, current = [], ""
    for word in words:
        trial = (current + " " + word).strip()
        if pdfmetrics.stringWidth(trial, font, size) <= width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


class Sheet:
    """One resume page: a canvas plus a cursor that walks down the page."""

    def __init__(self, path: Path, title: str):
        self.c = canvas.Canvas(str(path), pagesize=(PAGE_W, PAGE_H))
        self.c.setTitle(title)
        self.c.setSubject("Resume")
        self.pages = 0
        self.total = 2
        self.new_page()

    def new_page(self) -> None:
        if self.pages:
            self.footer()
            self.c.showPage()
        self.pages += 1
        self.y = PAGE_H - 48

    def clear_spacing(self) -> None:
        self.c._code.append("0 Tc")

    def text_line(self, x, base, text, font, size, color) -> None:
        self.clear_spacing()
        self.c.setFont(font, size)
        self.c.setFillColor(color)
        self.c.drawString(x, base, text)

    def spaced(self, x, base, text, font, size, color, space) -> None:
        obj = self.c.beginText(x, base)
        obj.setFont(font, size)
        obj.setFillColor(color)
        obj.setCharSpace(space)
        obj.textOut(text)
        self.c.drawText(obj)
        self.clear_spacing()

    def para(self, x, width, text, font, size, color, pitch, base=None, first_indent=0.0):
        if base is None:
            base = self.y - pitch
        lines = wrap(text, font, size, width - first_indent)
        cursor = base
        for index, line in enumerate(lines):
            self.text_line(x + (first_indent if index == 0 else 0), cursor, line, font, size, color)
            cursor -= pitch
        self.y = base - pitch * (len(lines) - 1)
        return self.y

    def footer(self) -> None:
        base = 18.9
        self.text_line(MARK, base, self.name, BODY_FONT, S_FOOT, MUTED)
        self.c.setFont(BODY_FONT, S_FOOT)
        self.c.setFillColor(MUTED)
        self.c.drawRightString(RIGHT, base, "Page %d of %d" % (self.pages, self.total))


class Resume:
    ROLE_GAP = 21.5
    META_GAP = 13.5
    META_BULLET = 15.5
    PITCH = 13.0
    BULLET_GAP = 2.0
    SECTION_GAP = 22.0
    AFTER_SECTION = 22.0

    def __init__(self, path: Path, profile: dict):
        self.profile = profile
        self.sheet = Sheet(path, "%s - %s" % (profile["name"], profile.get("headline", "")))
        self.sheet.name = profile["name"]

    def rule(self, y, color, width=0.75) -> None:
        c = self.sheet.c
        c.setStrokeColor(color)
        c.setLineWidth(width)
        c.line(LEFT, y, RIGHT, y)

    def header(self) -> None:
        profile = self.profile
        sheet = self.sheet
        sheet.spaced(LEFT, 776.0, profile["name"], NAME_FONT, S_NAME, NAVY, 0.0)
        sheet.spaced(LEFT, 758.0, profile.get("headline", ""), TAG_FONT, S_TAG, ACCENT, TAG_SPACE)
        contact = " | ".join(
            str(profile.get(key, "")).strip()
            for key in ("email", "phone_display", "linkedin", "github")
            if str(profile.get(key, "")).strip()
        )
        sheet.text_line(LEFT, 741.0, contact, BODY_FONT, S_CONTACT, MUTED)
        note = profile.get("availability") or (
            "Available for visa sponsorship" if profile.get("needs_sponsorship") else ""
        )
        if note:
            sheet.text_line(LEFT, 727.0, note, BODY_FONT, S_CONTACT, MUTED)
        self.rule(715.4, ACCENT)
        sheet.y = 715.4

    def section(self, title: str, keep: float = 0.0) -> None:
        sheet = self.sheet
        if sheet.y - self.SECTION_GAP - keep < 48:
            sheet.new_page()
            sheet.y = PAGE_H - 48 + self.SECTION_GAP
        base = sheet.y - self.SECTION_GAP
        sheet.spaced(LEFT, base, title.upper(), BOLD_FONT, S_SECTION, NAVY, SECTION_SPACE)
        self.rule(base - 5.5, RULE, 0.6)
        sheet.y = base

    def job(self, job: dict, points: list) -> None:
        sheet = self.sheet
        needed = self.META_GAP + self.META_BULLET + self.PITCH * 2
        if sheet.y - self.ROLE_GAP - needed < 48:
            sheet.new_page()
            sheet.y = PAGE_H - 48 + self.ROLE_GAP
        base = sheet.y - self.ROLE_GAP
        line = "%s | %s | %s" % (job["title"], job["org"], job["dates"])
        sheet.text_line(LEFT, base, line, BOLD_FONT, S_ROLE, BODY)
        sheet.text_line(LEFT, base - self.META_GAP, job.get("location", ""), ITAL_FONT, S_META, MUTED)
        sheet.y = base - self.META_GAP - 2.5
        self.bullets(points)
        if job.get("extra"):
            sheet.y -= 5.5
            sheet.para(LEFT, RIGHT - LEFT, job["extra"], ITAL_FONT, S_META, MUTED, 12.5)
        sheet.y -= 1.0

    def bullets(self, points: list) -> None:
        sheet = self.sheet
        for text in points:
            lines = wrap(text, BODY_FONT, S_BULLET, RIGHT - TEXT_IND)
            if sheet.y - self.PITCH - self.PITCH * (len(lines) - 1) < 48:
                sheet.new_page()
                sheet.y = PAGE_H - 48 + self.PITCH
            base = sheet.y - self.PITCH
            sheet.text_line(MARK, base, "\u2022", BODY_FONT, S_BULLET, ACCENT)
            cursor = base
            for line in lines:
                sheet.text_line(TEXT_IND, cursor, line, BODY_FONT, S_BULLET, ACCENT)
                cursor -= self.PITCH
            sheet.y = base - self.PITCH * (len(lines) - 1) - self.BULLET_GAP

    def project(self, project: dict, points: list) -> None:
        sheet = self.sheet
        block = self.META_GAP + 15.5
        for text in points:
            block += self.PITCH * len(wrap(text, BODY_FONT, S_BULLET, RIGHT - TEXT_IND)) + self.BULLET_GAP
        if sheet.y - self.ROLE_GAP - block < 48:
            sheet.new_page()
            sheet.y = PAGE_H - 48 + self.ROLE_GAP
        base = sheet.y - self.ROLE_GAP
        sheet.text_line(LEFT, base, project["title"], BOLD_FONT, S_ROLE, BODY)
        sheet.text_line(LEFT, base - self.META_GAP, project.get("meta", ""), ITAL_FONT, S_META, MUTED)
        sheet.y = base - self.META_GAP - 2.5
        self.bullets(points)
        sheet.y -= 4.0

    def inline(self, bold: str, italic: str) -> None:
        sheet = self.sheet
        base = sheet.y - self.ROLE_GAP
        sheet.text_line(LEFT, base, bold, BOLD_FONT, S_ROLE, BODY)
        x = LEFT + pdfmetrics.stringWidth(bold, BOLD_FONT, S_ROLE) + 3.0
        sheet.text_line(x, base, italic, ITAL_FONT, S_META, MUTED)
        sheet.y = base

    def skills(self, rows: list) -> None:
        sheet = self.sheet
        label_w = 59.4
        value_w = RIGHT - (LEFT + label_w)
        last = None
        for label, value in rows:
            label_lines = wrap(label, BOLD_FONT, S_BODY, label_w - 2)
            value_lines = wrap(value, BODY_FONT, S_BODY, value_w)
            base = sheet.y - 25.0 if last is None else last - 19.5
            for index, line in enumerate(label_lines):
                sheet.text_line(LEFT, base - 12.0 * index, line, BOLD_FONT, S_BODY, BODY)
            for index, line in enumerate(value_lines):
                sheet.text_line(LEFT + label_w, base - 12.0 * index, line, BODY_FONT, S_BODY, BODY)
            last = base - 12.0 * (max(len(label_lines), len(value_lines)) - 1)
        sheet.y = last

    def close(self, path: Path) -> int:
        self.sheet.total = self.sheet.pages
        self.sheet.footer()
        self.sheet.c.save()
        return self.sheet.pages


def build(tags: set, out_path: Path, profile: dict, facts: dict, letter_page=None) -> tuple[dict, int]:
    summary = order(facts["summary"], tags)[0]

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    body_path = out_path if letter_page is None else out_path.with_name(out_path.stem + "-body.pdf")

    resume = Resume(body_path, profile)
    resume.header()

    resume.section("Professional Summary", keep=40)
    resume.sheet.para(
        LEFT, RIGHT - LEFT, summary["text"], BODY_FONT, S_BODY, BODY, 13.4,
        base=resume.sheet.y - resume.AFTER_SECTION,
    )

    resume.section("Work Experience", keep=60)
    for job in facts["jobs"]:
        limit = job.get("limit", len(job["bullets"]))
        points = [bullet["text"] for bullet in order(job["bullets"], tags)[:limit]]
        resume.job(job, points)

    resume.section("Selected Projects", keep=60)
    for project in facts["projects"]:
        limit = project.get("limit", len(project["bullets"]))
        points = [bullet["text"] for bullet in order(project["bullets"], tags)[:limit]]
        resume.project(project, points)

    if facts.get("education"):
        resume.section("Education", keep=40)
        resume.inline(facts["education"]["bold"], facts["education"].get("italic", ""))

    resume.section("Technical Skills", keep=60)
    rows = skill_rows(facts["skills"], facts.get("skill_extras", {}), tags)
    resume.skills(rows)

    if facts.get("languages"):
        resume.section("Languages", keep=40)
        resume.sheet.text_line(
            LEFT, resume.sheet.y - resume.AFTER_SECTION,
            facts["languages"], BODY_FONT, S_BODY, BODY,
        )
        resume.sheet.y -= resume.AFTER_SECTION

    if facts.get("letter_note") and letter_page is not None:
        resume.sheet.para(
            LEFT, RIGHT - LEFT, facts["letter_note"], ITAL_FONT, S_META, MUTED, 12.5,
            base=resume.sheet.y - 40.0,
        )

    pages = resume.close(body_path)

    if letter_page is not None:
        if PdfReader is None or PdfWriter is None:
            raise config.SetupError("pypdf is missing. Run: pip install -r requirements.txt")
        writer = PdfWriter()
        for page in PdfReader(str(body_path)).pages:
            writer.add_page(page)
        writer.add_page(letter_page)
        with open(out_path, "wb") as handle:
            writer.write(handle)
        body_path.unlink()

    changes = {
        "summary": summary.get("id", "summary"),
        "jobs": {job["id"]: [b["id"] for b in order(job["bullets"], tags)[: job.get("limit", 99)]] for job in facts["jobs"]},
        "projects": {p["id"]: [b["id"] for b in order(p["bullets"], tags)[: p.get("limit", 99)]] for p in facts["projects"]},
        "skills": [s["label"] for s in order(facts["skills"], tags)],
        "skills_rows": len(rows),
    }
    total = len(PdfReader(str(out_path)).pages) if PdfReader is not None else pages
    return changes, total


def build_resume(
    url: str | None = None,
    jd: str | None = None,
    out: str | None = None,
    letter: bool = True,
    profile: dict | None = None,
    facts: dict | None = None,
) -> dict:
    """Build one resume and return a small result report."""
    profile = profile or config.load_profile()
    facts = facts or config.load_facts()
    config.ensure_dirs()

    if url:
        role_name, location, text = fetch_jd(url)
    elif jd:
        path = Path(jd)
        if not path.exists():
            raise config.SetupError("I cannot find the job description file: %s" % jd)
        role_name, location = path.stem, ""
        text = path.read_text(encoding="utf-8", errors="replace")
    else:
        raise config.SetupError("give me --url or --jd")

    tags = jd_tags(text, facts.get("keywords", {}))
    if not tags:
        raise config.SetupError(
            "no known keyword was found in this description. "
            "Add the missing words to the keywords in data/facts.json."
        )

    register_fonts()

    letter_page = None
    if letter:
        source = config.resolve(profile.get("master_resume", "data/master-resume.pdf"))
        if source.exists() and PdfReader is not None:
            letter_page = PdfReader(str(source)).pages[-1]
        else:
            print("note: no master resume, so the letter page is left out.")

    if out:
        out_path = Path(out)
    else:
        slug = re.sub(r"[^a-z0-9]+", "-", (profile.get("name", "resume") + "-" + role_name).lower()).strip("-")
        out_path = config.resolve(profile.get("output_dir", "data/artifacts")) / ("resume-%s.pdf" % slug[:60])

    changes, pages = build(tags, out_path, profile, facts, letter_page)
    # The profile may pin the page count, e.g. "expected_pages": 3, as a layout guard.
    expected = int(profile.get("expected_pages") or pages)
    return {
        "role": role_name,
        "location": location,
        "path": str(out_path),
        "pages": pages,
        "expected_pages": expected,
        "letter": letter_page is not None,
        "matched_tags": sorted(tags),
        "changes": changes,
    }


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m jobkit tailor",
        description="Build a tailored resume from a job link or a description file.",
    )
    parser.add_argument("--url", help="job link (Ashby links give the best result)")
    parser.add_argument("--jd", help="path to a job description text file")
    parser.add_argument("--out", help="where to write the PDF")
    parser.add_argument("--no-letter", action="store_true", help="do not add the letter page")
    parser.add_argument("--quiet", action="store_true", help="print only the file path")
    args = parser.parse_args(argv)

    try:
        result = build_resume(
            url=args.url, jd=args.jd, out=args.out, letter=not args.no_letter
        )
    except config.SetupError as err:
        print("error:", err)
        return 1

    if args.quiet:
        print(result["path"])
        return 0

    print("role:    ", result["role"] or "(from file)")
    if result["location"]:
        print("location:", result["location"])
    print("tags:    ", ", ".join(result["matched_tags"]))
    print("file:    ", result["path"])
    print("pages:   ", result["pages"])
    print("letter:  ", "included" if result["letter"] else "not included")
    if result["pages"] != result["expected_pages"]:
        print("warning: expected %d pages. Check the PDF before you upload it." % result["expected_pages"])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
