"""Paths, files and settings used by every jobkit command."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
ARTIFACTS = DATA / "artifacts"
FONTS = ROOT / "fonts"

PROFILE = DATA / "profile.json"
FACTS = DATA / "facts.json"
LEDGER = DATA / "applied.tsv"
REPORT = DATA / "report.md"

EXAMPLE_PROFILE = ROOT / "examples" / "profile.example.json"
EXAMPLE_FACTS = ROOT / "examples" / "facts.example.json"


class SetupError(Exception):
    """Raised when a file or setting is missing. The message is user facing."""


def resolve(value: str) -> Path:
    """Turn a path from the profile into an absolute path inside the project."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


def load_json(path: Path) -> dict:
    if not path.exists():
        raise SetupError(
            "I cannot find %s.\nRun  python -m jobkit setup  to create it." % path
        )
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise SetupError("%s is not valid JSON: %s" % (path, err)) from err


def load_profile(path: Path | None = None) -> dict:
    return load_json(Path(path) if path else PROFILE)


def load_facts(path: Path | None = None) -> dict:
    return load_json(Path(path) if path else FACTS)


def ensure_dirs() -> None:
    DATA.mkdir(exist_ok=True)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)


def is_example(profile: dict) -> bool:
    """True when the profile still holds the example values."""
    name = str(profile.get("name", "")).strip().lower()
    email = str(profile.get("email", "")).strip().lower()
    return name in {"", "your name"} or email in {"", "you@example.com"}


def fonts_ok() -> bool:
    needed = [
        "NotoSans-Regular.ttf",
        "NotoSans-SemiBold.ttf",
        "NotoSans-Bold.ttf",
        "NotoSans-Italic.ttf",
        "NotoSerif-Bold.ttf",
    ]
    return FONTS.is_dir() and all((FONTS / name).exists() for name in needed)
