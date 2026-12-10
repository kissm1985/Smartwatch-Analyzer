"""Light / dark theme (v1.1): palette from config/theme.yaml → Streamlit theme options.

Modes: "system" (follows the OS: [theme.light] + [theme.dark]), "light", "dark" (flat
[theme] with a base). The chosen mode is stored in <data_dir>/settings.yaml (ui.theme) and
applied on every script run; Streamlit sends the theme with each new session, so after a
change the page is reloaded once. `launch_flags` sets the same theme already at server start
so the very first page load is right too.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml

from vitalmart.paths import CONFIG_DIR

Mode = Literal["system", "light", "dark"]
MODES: tuple[Mode, ...] = ("system", "light", "dark")
COLOR_KEYS = ("primaryColor", "backgroundColor", "secondaryBackgroundColor", "textColor",
              "borderColor", "linkColor")


@lru_cache(maxsize=4)
def load_palette(path: Path = CONFIG_DIR / "theme.yaml") -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    for variant in ("light", "dark"):
        missing = [k for k in (*COLOR_KEYS, "sidebarBackgroundColor", "report")
                   if k not in data[variant]]
        if missing:
            raise ValueError(f"theme.yaml {variant}: missing {missing}")
    return data


def _variant_options(prefix: str, variant: dict[str, Any], pal: dict[str, Any]
                     ) -> dict[str, Any]:
    opts: dict[str, Any] = {f"{prefix}.{k}": variant[k] for k in COLOR_KEYS}
    opts[f"{prefix}.sidebar.backgroundColor"] = variant["sidebarBackgroundColor"]
    opts[f"{prefix}.chartCategoricalColors"] = list(variant.get("chartCategoricalColors") or [])
    opts[f"{prefix}.font"] = pal["font"]
    opts[f"{prefix}.headingFont"] = pal["font"]
    opts[f"{prefix}.codeFont"] = pal["code_font"]
    opts[f"{prefix}.baseRadius"] = pal["radius"]
    opts[f"{prefix}.showWidgetBorder"] = True
    return opts


def streamlit_options(mode: str) -> dict[str, Any]:
    """Every theme option VitalMart manages, with its value for ``mode`` (None = unset)."""
    pal = load_palette()
    empty: dict[str, Any] = {}
    for prefix in ("theme", "theme.light", "theme.dark"):
        empty.update(dict.fromkeys(_variant_options(prefix, pal["light"], pal), None))
    empty["theme.base"] = None
    if mode == "system":
        empty.update(_variant_options("theme.light", pal["light"], pal))
        empty.update(_variant_options("theme.dark", pal["dark"], pal))
    else:
        variant = "dark" if mode == "dark" else "light"
        empty.update(_variant_options("theme", pal[variant], pal))
        empty["theme.base"] = variant
    return empty


def apply(mode: str) -> None:
    """Set the Streamlit theme options for ``mode`` (call on every script run)."""
    from streamlit import config

    for key, value in streamlit_options(mode if mode in MODES else "system").items():
        config.set_option(key, value, where_defined="vitalmart settings (ui.theme)")


def launch_flags(mode: str) -> list[str]:
    """CLI flags for `streamlit run` so the first page load already has the theme."""
    flags: list[str] = []
    for key, value in streamlit_options(mode if mode in MODES else "system").items():
        if value is None or isinstance(value, list):
            continue                     # lists are applied at runtime (apply)
        flags += [f"--{key}", str(value).lower() if isinstance(value, bool) else str(value)]
    return flags


def chart_color(name: str) -> str:
    """Accent colours for the app's own Plotly charts (readable on light and dark)."""
    return str(load_palette()["chart"][name])


def report_tokens(variant: str) -> dict[str, str]:
    return dict(load_palette()[variant]["report"])
