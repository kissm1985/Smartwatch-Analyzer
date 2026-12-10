"""HTML rendering (Jinja2). Plotly is embedded inline once – no CDN (SPEC 10.1).
Chart div ids are deterministic so a snapshot re-renders byte-identically (SPEC 7.5)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import plotly.graph_objects as go
import plotly.io as pio
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from plotly.offline import get_plotlyjs

from vitalmart import __version__
from vitalmart.fmt import fmt_date, fmt_datetime, fmt_num
from vitalmart.i18n import t
from vitalmart.ui.theme import load_palette, report_tokens

if TYPE_CHECKING:
    from vitalmart.report.engine import Report

TEMPLATES = Path(__file__).resolve().parent / "templates"

# Inline SVG icons (stroke style, drawn for VitalMart in the manner of Lucide/ISC) – the HTML
# report is a single offline file, so no icon font or CDN.
_SVG = {
    "summary": '<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
    "guide": '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
    "sleep": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "heart": '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/>',
    "stress": '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "respiration": '<path d="M12.8 19.6A2 2 0 1 0 14 16H2"/><path d="M17.5 8a2.5 2.5 0 1 1 2 4H2"/><path d="M9.8 4.4A2 2 0 1 1 11 8H2"/>',
    "body": '<circle cx="12" cy="8" r="4"/><path d="M6 21v-2a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v2"/>',
    "correlations": '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
    "anomalies": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "focus": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    "methodology": '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
    "disclaimer": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
}


def icon(key: str, size: int = 20) -> Markup:
    body = _SVG.get(key, _SVG["guide"])
    return Markup(f'<svg class="ic" width="{size}" height="{size}" viewBox="0 0 24 24" '
                  'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
                  f'stroke-linejoin="round" aria-hidden="true">{body}</svg>')


@lru_cache(maxsize=1)
def _env() -> Environment:
    env = Environment(loader=FileSystemLoader(TEMPLATES),
                      autoescape=select_autoescape(["html", "j2"]), trim_blocks=True,
                      lstrip_blocks=True)
    env.filters["date"] = fmt_date
    env.filters["datetime"] = fmt_datetime
    env.filters["num"] = fmt_num
    env.globals["t"] = t
    env.globals["icon"] = icon
    return env


def chart_html(fig, div_id: str) -> str:
    # transparent backgrounds: the page's light/dark CSS shows through (text and grid colours
    # are adjusted by CSS in dark mode); the figure object itself is not changed (PDF uses it)
    fig = go.Figure(fig)
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return pio.to_html(fig, full_html=False, include_plotlyjs=False, div_id=div_id,
                       config={"displayModeBar": False, "responsive": True},
                       validate=False)


def render_html(rep: Report, *, embed_plotly: bool = True) -> str:
    from vitalmart.report.engine import finding_label, period_text

    charts = {c.chart_id: chart_html(c.fig, f"chart-{c.chart_id}")
              for s in rep.sections for c in s.charts}
    tpl = _env().get_template("report.html.j2")
    return tpl.render(rep=rep, charts=charts, plotly_js=get_plotlyjs() if embed_plotly else "",
                      finding_label=finding_label, period_text=period_text(rep),
                      app_version=__version__, light=report_tokens("light"),
                      dark=report_tokens("dark"), font=load_palette()["font"])


def with_theme(html: str, mode: str) -> str:
    """For display inside the app: force the report's light / dark look to match the app
    theme ("system" keeps the browser's own preference). The saved file is not changed."""
    if mode not in ("light", "dark"):
        return html
    return html.replace('<html lang="hu">', f'<html lang="hu" data-theme="{mode}">', 1)
