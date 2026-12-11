"""The friendly command line: a menu for humans, commands for scripts."""

from __future__ import annotations

import argparse
import json
import shutil
import sys

from . import boards, config, ledger, tailor

TITLE = "jobkit - find roles, build a resume, keep a record"

MENU = """
  1  Find new roles on the job boards
  2  Build a tailored resume from a job link
  3  Record an application
  4  Show my record
  5  Check my setup
  6  Edit my profile
  q  Quit
"""


def paint(text: str, code: str) -> str:
    if not sys.stdout.isatty():
        return text
    return "\033[%sm%s\033[0m" % (code, text)


def heading(text: str) -> None:
    print()
    print(paint(text, "1"))
    print("-" * len(text))


def ask(question: str, default: str = "") -> str:
    suffix = " [%s]" % default if default else ""
    try:
        answer = input("  %s%s: " % (question, suffix)).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit("Cancelled.")
    return answer or default


def ask_yes(question: str, default: bool = True) -> bool:
    answer = ask(question + " (y/n)", "y" if default else "n").lower()
    return answer.startswith("y")


# ------------------------------------------------------------------ setup
def command_setup(args) -> int:
    heading("Set up jobkit")
    print("  A few questions about you. Press Enter to keep the value in brackets.")
    print()

    existing = {}
    if config.PROFILE.exists():
        try:
            existing = config.load_profile()
        except config.SetupError:
            existing = {}
        if existing and config.is_example(existing):
            existing = {}

    base = {}
    if config.EXAMPLE_PROFILE.exists():
        base = json.loads(config.EXAMPLE_PROFILE.read_text(encoding="utf-8"))
    profile = {
        key: existing.get(key, base.get(key, ""))
        for key in ("name", "headline", "email", "phone", "phone_display", "linkedin",
                    "github", "portfolio", "location", "notice", "salary")
    }

    profile["name"] = ask("Your full name", profile["name"] or "")
    profile["email"] = ask("Email address", profile["email"] or "")
    profile["phone"] = ask("Phone in international form, e.g. +14155550123", profile["phone"] or "")
    profile["phone_display"] = ask("Phone as it should print on the resume", profile["phone_display"] or profile["phone"])
    profile["linkedin"] = ask("LinkedIn path, e.g. linkedin.com/in/your-name", profile["linkedin"] or "")
    profile["github"] = ask("GitHub path, e.g. github.com/your-name", profile["github"] or "")
    profile["location"] = ask("Where you live now", profile["location"] or "")
    profile["needs_sponsorship"] = ask_yes(
        "Do you need visa sponsorship?", profile.get("needs_sponsorship", True)
    )
    profile["notice"] = ask("Notice period", profile["notice"] or "2 weeks")
    profile["salary"] = ask("Salary expectation, or leave empty", profile["salary"] or "")

    profile.setdefault("headline", existing.get("headline") or base.get("headline", ""))
    for key in ("master_resume", "resume", "output_dir", "boards"):
        profile[key] = existing.get(key) or base.get(key)
    profile["availability"] = (
        existing.get("availability")
        or ("Available for visa sponsorship" if profile["needs_sponsorship"] else "")
    )

    config.ensure_dirs()
    config.PROFILE.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    print()
    print("  saved:", config.PROFILE.relative_to(config.ROOT))

    if not config.FACTS.exists():
        if config.EXAMPLE_FACTS.exists():
            shutil.copyfile(config.EXAMPLE_FACTS, config.FACTS)
            print("  created:", config.FACTS.relative_to(config.ROOT), "(example content - edit it)")
        else:
            print("  warning: data/facts.json is missing. Copy it from examples/.")
    else:
        print("  found:  ", config.FACTS.relative_to(config.ROOT))

    print()
    print("  Next steps")
    print("   1. Open data/facts.json and put your real jobs, projects and skills in it.")
    print("   2. Put your resume PDF at data/master-resume.pdf if you want the letter page.")
    print("   3. Run: python -m jobkit scan")
    return 0


# ------------------------------------------------------------------- scan
def command_scan(args) -> int:
    try:
        result = boards.scan(include_seen=getattr(args, "all", False))
    except config.SetupError as err:
        print("error:", err)
        return 1
    except Exception as err:  # network problems should not show a traceback
        print("error: could not read the job boards (%s)." % err)
        return 1

    roles = result["roles"]
    if getattr(args, "limit", 0):
        roles = roles[: args.limit]

    if getattr(args, "json", False):
        print(json.dumps(roles, indent=2))
        return 0

    heading("New roles")
    print("  boards with open jobs: %d of %d" % (result["boards_read"], result["boards_available"]))
    if result["already_handled"]:
        print("  already in your record: %d (hidden)" % result["already_handled"])
    print()
    print(boards.render(roles))
    if roles:
        print()
        print("  Build a resume for one of them with:")
        print("    python -m jobkit tailor --url <link>")
    return 0


# ----------------------------------------------------------------- tailor
def command_tailor(args) -> int:
    if not args.url and not args.jd:
        args.url = ask("Job link")
        if not args.url:
            args.jd = ask("or path to a job description file")
    try:
        result = tailor.build_resume(
            url=args.url, jd=args.jd, out=args.out, letter=not args.no_letter
        )
    except config.SetupError as err:
        print("error:", err)
        return 1
    except Exception as err:
        print("error: could not read that job page (%s)." % err)
        return 1

    if args.quiet:
        print(result["path"])
        return 0 if result["pages"] == result["expected_pages"] else 1

    heading("Resume ready")
    print("  role:    ", result["role"] or "(from file)")
    if result["location"]:
        print("  location:", result["location"])
    print("  matched: ", ", ".join(result["matched_tags"]))
    print("  file:    ", result["path"])
    print("  pages:   ", result["pages"])
    if result["pages"] != result["expected_pages"]:
        print()
        print("  warning: expected %d pages. Open the PDF and look at it." % result["expected_pages"])
        return 1
    print()
    print("  Next: fill the form on the job page, upload this file, then record it:")
    print('    python -m jobkit record --company "Name" --title "Role" --url "<link>"')
    return 0


# ----------------------------------------------------------------- record
def command_record(args) -> int:
    if not getattr(args, "company", None):
        args.company = ask("Company")
        args.title = ask("Role title")
        args.location = ask("Location", "")
        args.url = ask("Job link", "")

    if args.url and ledger.find(args.url):
        print("error: this link is already in your record. Nothing was added.")
        return 1

    status = args.status
    if args.confirmed:
        status = "confirmed"
    row = ledger.add(
        company=args.company,
        title=args.title,
        location=args.location or "",
        url=args.url or "",
        pdf=args.pdf or "",
        status=status,
        note=args.note or "",
    )
    print("  saved row %s: %s - %s (%s)" % (row["id"], row["company"], row["title"], row["status"]))
    print("  ledger:", config.LEDGER.relative_to(config.ROOT))
    return 0


# ----------------------------------------------------------------- report
def command_report(args) -> int:
    rows = ledger.read()
    info = ledger.stats()

    heading("My record")
    if not rows:
        print("  No rows yet. Record an application with: python -m jobkit record")
        return 0

    print("  rows:       %d" % info["total"])
    print("  companies:  %d" % info["companies"])
    if info["updated"]:
        print("  last write: %s" % info["updated"])
    print()
    for name, number in sorted(info["counts"].items(), key=lambda item: -item[1]):
        print("  %-10s %d" % (name, number))

    print()
    print("  last rows")
    print(ledger.render(rows, limit=args.limit))
    if config.REPORT.exists():
        print()
        print("  full report:", config.REPORT.relative_to(config.ROOT))
    return 0


# ------------------------------------------------------------------ check
def command_check(args) -> int:
    heading("Setup check")
    problems = 0

    def line(ok: bool, text: str) -> None:
        nonlocal problems
        print("  %s  %s" % ("ok  " if ok else "FAIL", text))
        if not ok:
            problems += 1

    def optional(ok: bool, text: str) -> None:
        print("  %s  %s (optional)" % ("ok  " if ok else "none", text))

    line(config.PROFILE.exists(), "data/profile.json exists")
    if config.PROFILE.exists():
        try:
            profile = config.load_profile()
            line(not config.is_example(profile), "profile has your real name")
        except config.SetupError as err:
            print("  ", err)
            problems += 1
    line(config.FACTS.exists(), "data/facts.json exists")
    line(config.fonts_ok(), "font files are in fonts/")

    try:
        import reportlab  # noqa: F401
        import pypdf  # noqa: F401
        line(True, "python packages reportlab and pypdf are installed")
    except ImportError:
        line(False, "install the packages: pip install -r requirements.txt")

    master = None
    if config.PROFILE.exists():
        master = config.resolve(config.load_profile().get("master_resume", "data/master-resume.pdf"))
    optional(bool(master and master.exists()), "master resume for the letter page")

    rows = ledger.read()
    print()
    print("  rows in the record: %d" % len(rows))
    print()
    if problems:
        print("  %d problem(s). Fix them, then run the check again." % problems)
        return 1
    print("  Everything is ready.")
    return 0


# ------------------------------------------------------------------- menu
def menu() -> int:
    print(TITLE)
    ready = False
    if config.PROFILE.exists():
        try:
            ready = not config.is_example(config.load_profile())
        except config.SetupError:
            ready = False
    if not ready:
        print(paint("  First run? Choose 6 to fill your profile, or 5 to check your setup.", "33"))
    while True:
        print(MENU)
        try:
            choice = input("  choose: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice in {"q", "quit", "exit"}:
            return 0
        if choice == "1":
            command_scan(argparse.Namespace(limit=0, json=False, all=False))
        elif choice == "2":
            command_tailor(argparse.Namespace(url=None, jd=None, out=None, no_letter=False, quiet=False))
        elif choice == "3":
            command_record(argparse.Namespace(company=None, title=None, location=None, url=None,
                                              pdf=None, status="sent", note=None, confirmed=False))
        elif choice == "4":
            command_report(argparse.Namespace(limit=12))
        elif choice == "5":
            command_check(argparse.Namespace())
        elif choice == "6":
            command_setup(argparse.Namespace())
        elif choice:
            print("  I did not understand %r. Choose 1 to 6, or q." % choice)


# ------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m jobkit",
        description="Find visa-friendly roles, build a truthful tailored resume, keep a record.",
    )
    sub = parser.add_subparsers(dest="command")

    setup = sub.add_parser("setup", help="fill your profile, once")
    setup.set_defaults(func=command_setup)

    scan = sub.add_parser("scan", help="list fresh roles from your job boards")
    scan.add_argument("--limit", type=int, default=0, help="show at most this many roles")
    scan.add_argument("--json", action="store_true", help="print JSON for scripts")
    scan.add_argument("--all", action="store_true", help="also show roles already in your record")
    scan.set_defaults(func=command_scan)

    tail = sub.add_parser("tailor", help="build one tailored resume")
    tail.add_argument("--url", help="job link")
    tail.add_argument("--jd", help="job description text file")
    tail.add_argument("--out", help="output PDF path")
    tail.add_argument("--no-letter", action="store_true", help="leave out the letter page")
    tail.add_argument("--quiet", action="store_true", help="print only the file path")
    tail.set_defaults(func=command_tailor)

    record = sub.add_parser("record", help="add one application to your record")
    record.add_argument("--company")
    record.add_argument("--title")
    record.add_argument("--location", default="")
    record.add_argument("--url", default="")
    record.add_argument("--pdf", default="")
    record.add_argument("--status", default="sent",
                        choices=["sent", "confirmed", "skipped", "failed", "draft"])
    record.add_argument("--confirmed", action="store_true", help="a confirmation email arrived")
    record.add_argument("--note", default="")
    record.set_defaults(func=command_record)

    report = sub.add_parser("report", help="show your record and counts")
    report.add_argument("--limit", type=int, default=12, help="rows to show")
    report.set_defaults(func=command_report)

    check = sub.add_parser("check", help="test that everything is ready")
    check.set_defaults(func=command_check)

    sub.add_parser("menu", help="open the menu")
    return parser


def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    args = parser.parse_args(argv)

    if not getattr(args, "command", None):
        return menu()
    if args.command == "menu":
        return menu()
    try:
        return args.func(args)
    except config.SetupError as err:
        print("error:", err)
        return 1
    except KeyboardInterrupt:
        print()
        return 1
