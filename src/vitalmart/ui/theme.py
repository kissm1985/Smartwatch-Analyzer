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
    opts[f"{prefix}.codeBackgroundColor"] = variant.get("codeBackgroundColor")   # v1.3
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


# v1.3: Streamlit always writes white on primary-coloured buttons and multiselect chips; on
# the lighter dark-mode teal that is 2.5:1, so the label colour comes from theme.yaml.
_ON_PRIMARY = ('button[data-testid^="stBaseButton-primary"]',
               'button[data-testid^="stBaseButton-primary"] *',
               '[data-tag]', '[data-tag] *',                      # multiselect chips
               '[data-baseweb="tag"]', '[data-baseweb="tag"] *')
_PRIMARY_BUTTON = 'button[data-testid^="stBaseButton-primary"]'



# v1.3: Streamlit's syntax colours in code blocks are fixed (2.4–3.7:1 on the light
# background); in light mode the tokens get approved palette colours (report tokens).
_CODE_TOKENS = {
    "accent": ("keyword", "builtin", "boolean", "constant", "important"),
    "positive": ("string", "char", "attr-value", "regex"),
    "info": ("number", "function", "property", "attr-name", "tag", "selector"),
    "attention": ("operator", "variable"),
    "muted": ("punctuation", "comment"),
}


def code_token_colours(variant: str) -> dict[str, str]:
    """Prism token class → colour for ``variant`` ({} where Streamlit's own are readable)."""
    if variant != "light":
        return {}
    tok = report_tokens(variant)
    return {cls: tok[key] for key, classes in _CODE_TOKENS.items() for cls in classes}


def primary_text_css(mode: str) -> str:
    """Extra CSS of the theme (v1.3), "" when none is needed: the label colour on
    primary-coloured elements and the code token colours. "system" follows the OS scheme
    like Streamlit's [theme.light] / [theme.dark] do."""
    pal = load_palette()
    rules = []
    for variant in ("light", "dark"):
        if mode in ("light", "dark") and mode != variant:
            continue
        parts = []
        if colour := pal[variant].get("primaryTextColor"):
            parts.append(f"{', '.join(_ON_PRIMARY)} {{ color: {colour} !important; }}")
            if hover := pal[variant].get("primaryHoverColor"):
                # Streamlit darkens the button on hover / press; with a dark label it lightens
                parts.append(f"{_PRIMARY_BUTTON}:hover, {_PRIMARY_BUTTON}:active, "
                             f"{_PRIMARY_BUTTON}:focus-visible {{ background-color: {hover} "
                             f"!important; border-color: {hover} !important; }}")
        parts += [f"code .token.{cls} {{ color: {colour} !important; }}"
                  for cls, colour in code_token_colours(variant).items()]
        if not parts:
            continue
        rule = " ".join(parts)
        if mode == "system" or mode not in MODES:
            rule = f"@media (prefers-color-scheme: {variant}) {{ {rule} }}"
        rules.append(rule)
    return f"<style>{' '.join(rules)}</style>" if rules else ""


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


def active_variant() -> str:
    """The theme the browser is showing now ("light" / "dark"); in "system" mode this is the
    OS scheme Streamlit reports (st.context.theme), "light" before it is known."""
    try:
        import streamlit as st

        kind = st.context.theme.type
    except Exception:                                   # outside a Streamlit session
        kind = None
    return kind if kind in ("light", "dark") else "light"


def chart_variant(mode: str) -> str:
    """Theme of the charts: the saved choice, or the browser's scheme in "system" mode."""
    return mode if mode in ("light", "dark") else active_variant()


def style_figure(fig: Any, variant: str | None = None) -> Any:
    """v1.3: readable chart text in both themes (WCAG 2.1 AA, 4.5:1). Streamlit's own chart
    theme draws axis labels in a fixed grey (3.5:1 on the light background); the text colours
    of the report palette (theme.yaml → report.ink / report.muted) are used instead."""
    tok = report_tokens(variant or active_variant())
    ink, muted = tok["ink"], tok["muted"]
    fig.update_layout(font_color=ink, title_font_color=ink, legend_font_color=ink,
                      legend_title_font_color=ink)
    for upd in (fig.update_xaxes, fig.update_yaxes):
        upd(tickfont_color=muted, title_font_color=muted)
    fig.update_traces(colorbar_tickfont_color=muted, colorbar_title_font_color=muted,
                      selector={"type": "heatmap"})
    fig.update_layout(coloraxis_colorbar_tickfont_color=muted,           # px.imshow & co.
                      coloraxis_colorbar_title_font_color=muted)
    return fig
