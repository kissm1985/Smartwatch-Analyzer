"""VitalMart – helyben futó okosóra-adatpiac és egészségügyi elemző."""

from __future__ import annotations


def _version() -> str:
    """Single source of truth: [project] version in pyproject.toml (also when not reinstalled);
    falls back to the installed package metadata."""
    import tomllib
    from pathlib import Path

    try:
        data = tomllib.loads((Path(__file__).resolve().parents[2] / "pyproject.toml")
                            .read_text(encoding="utf-8"))
        return str(data["project"]["version"])
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        from importlib.metadata import PackageNotFoundError, version

        try:
            return version("vitalmart")
        except PackageNotFoundError:
            return "0+unknown"


__version__ = _version()
