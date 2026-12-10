"""Version history from CHANGELOG.md (Keep a Changelog format, Hungarian)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from vitalmart.paths import PROJECT_ROOT

CHANGELOG = PROJECT_ROOT / "CHANGELOG.md"
_HEAD = re.compile(r"^## \[(?P<version>[^\]]+)\]\s*[–-]\s*(?P<date>\d{4}-\d{2}-\d{2})"
                   r"(?:\s*[–-]\s*(?P<title>.+))?$")


@dataclass
class Release:
    version: str
    date: date
    title: str = ""
    groups: dict[str, list[str]] = field(default_factory=dict)   # "Új", "Javítás", …

    @property
    def items(self) -> list[str]:
        return [x for g in self.groups.values() for x in g]


def parse(text: str) -> list[Release]:
    releases: list[Release] = []
    group = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        m = _HEAD.match(line)
        if m:
            releases.append(Release(m["version"], date.fromisoformat(m["date"]),
                                    (m["title"] or "").strip()))
            group = ""
            continue
        if not releases:
            continue
        if line.startswith("### "):
            group = line[4:].strip()
            releases[-1].groups.setdefault(group, [])
        elif line.lstrip().startswith(("- ", "* ")):
            releases[-1].groups.setdefault(group or "Változások", []).append(
                line.lstrip()[2:].strip())
        elif line.startswith("  ") and releases[-1].groups.get(group or "Változások"):
            items = releases[-1].groups[group or "Változások"]
            items[-1] += " " + line.strip()
    return releases


def load(path: Path = CHANGELOG) -> list[Release]:
    return parse(path.read_text(encoding="utf-8")) if path.exists() else []
