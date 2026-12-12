"""v1.1 (Módosítások 2026.12.10 /1): new look, dark mode, version + history, report with
explanations and justification. Synthetic data only."""

from __future__ import annotations

import json
import re
import socket
import tomllib
from pathlib import Path

import pytest
import yaml
from streamlit.testing.v1 import AppTest

from vitalmart import __version__, changelog
from vitalmart.cli import build_parser
from vitalmart.config import load_config
from vitalmart.datamart import db
from vitalmart.export.pdf import report_pdf
from vitalmart.importers.service import run_import
from vitalmart.report import engine
from vitalmart.report.render import render_html, with_theme
from vitalmart.sample_data import SampleSpec, write_export_zip
from vitalmart.sample_data_garmin import GarminSpec
from vitalmart.sample_data_garmin import write_export_zip as write_garmin
from vitalmart.settings import save_settings
from vitalmart.ui import theme

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"


@pytest.fixture(scope="module")
def hh(tmp_path_factory):
    d = tmp_path_factory.mktemp("v11")
    cfg = load_config(data_dir=str(d / "data"))
    con = db.connect(cfg)
    run_import(con, cfg, write_export_zip(d / "a", SampleSpec()), person="partner")
    run_import(con, cfg, write_garmin(d / "g", GarminSpec()), person="me")
    yield cfg, con
    con.close()


def _report(cfg, con, person):
    return engine.build(con, cfg, person, *engine.default_period(con, person, 90))


# ---------------------------------------------------------------- theme / dark mode

def test_theme_options_per_mode():
    pal = theme.load_palette()
    light = theme.streamlit_options("light")
    assert light["theme.base"] == "light"
    assert light["theme.backgroundColor"] == pal["light"]["backgroundColor"]
    assert light["theme.light.backgroundColor"] is None and light["theme.dark.primaryColor"] is None
    dark = theme.streamlit_options("dark")
    assert dark["theme.base"] == "dark"
    assert dark["theme.backgroundColor"] == pal["dark"]["backgroundColor"]
    system = theme.streamlit_options("system")
    assert system["theme.base"] is None and system["theme.backgroundColor"] is None
    assert system["theme.light.backgroundColor"] == pal["light"]["backgroundColor"]
    assert system["theme.dark.backgroundColor"] == pal["dark"]["backgroundColor"]
    # every mode manages the same keys, so switching always clears the previous mode
    assert set(light) == set(dark) == set(system)


def test_theme_apply_sets_streamlit_config_and_launch_flags():
    from streamlit import config

    theme.apply("dark")
    assert config.get_option("theme.base") == "dark"
    assert config.get_option("theme.backgroundColor") == theme.load_palette()["dark"][
        "backgroundColor"]
    theme.apply("system")
    assert config.get_option("theme.base") is None
    theme.apply("nonsense")                              # unknown → system, never crashes
    flags = theme.launch_flags("dark")
    assert flags[flags.index("--theme.base") + 1] == "dark"
    assert "--theme.chartCategoricalColors" not in flags   # lists only at runtime


def test_theme_choice_persists_across_restart(tmp_path):
    data = tmp_path / "data"
    assert load_config(data_dir=str(data)).ui.theme == "system"
    save_settings(data, {"ui": {"theme": "dark"}})
    # a "restart" = a fresh config load from disk
    assert load_config(data_dir=str(data)).ui.theme == "dark"
    save_settings(data, {"ui": {"theme": "light"}})
    assert load_config(data_dir=str(data)).ui.theme == "light"
    save_settings(data, {"ui": {"theme": "pink"}})          # e.g. hand-edited file
    assert load_config(data_dir=str(data)).ui.theme == "system"


def _lum(hex_: str) -> float:
    r, g, b = (int(hex_.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
    def f(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("variant", ["light", "dark"])
def test_palette_contrast_wcag(variant):
    """Automated part of the contrast check (WCAG 2.1): body text ≥ 7:1 (AAA), muted and
    accent text ≥ 4.5:1 (AA), severity colours ≥ 3:1 on the card background."""
    pal = theme.load_palette()[variant]
    rep = pal["report"]
    assert _contrast(pal["textColor"], pal["backgroundColor"]) >= 7
    assert _contrast(pal["linkColor"], pal["backgroundColor"]) >= 4.5
    # v1.3: WCAG 2.1 AA (4.5:1) for every text, also the labels on teal buttons / chips
    label = pal.get("primaryTextColor", "#ffffff")
    assert _contrast(pal["primaryColor"], label) >= 4.5
    if pal.get("primaryHoverColor"):
        assert _contrast(pal["primaryHoverColor"], label) >= 4.5
    assert _contrast(pal["primaryColor"], pal["backgroundColor"]) >= 4.5   # teal as text
    assert _contrast(pal["primaryColor"], pal["sidebarBackgroundColor"]) >= 4.5
    assert _contrast(rep["ink"], rep["card"]) >= 7
    assert _contrast(rep["muted"], rep["card"]) >= 4.5
    assert _contrast(rep["accent"], rep["card"]) >= 4.5
    for sev in ("info", "attention", "consult", "positive"):
        assert _contrast(rep[sev], rep["soft"]) >= 4.5, sev
        assert _contrast(rep[sev], rep["card"]) >= 4.5, sev


def test_no_emoji_icons_left_in_the_ui():
    pat = re.compile("[\U0001F000-\U0001FAFF☀-➿⭐✅❌]")
    files = [*(APP.rglob("*.py")), *(ROOT / "src" / "vitalmart").rglob("*.py")]
    offenders = [f"{p.relative_to(ROOT)}:{i}" for p in files
                 for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
                 if pat.search(line)]
    assert offenders == []
    main = (APP / "main.py").read_text(encoding="utf-8")
    assert "ICONS[key]" in main
    from vitalmart.ui.common import ICONS
    assert all(v.startswith(":material/") for v in ICONS.values())


def test_cli_ui_passes_saved_theme_at_launch(tmp_path, monkeypatch):
    import subprocess

    from vitalmart import cli

    data = tmp_path / "data"
    save_settings(data, {"ui": {"theme": "dark"}})
    seen = {}
    monkeypatch.setattr(subprocess, "call", lambda cmd, **kw: seen.setdefault("cmd", cmd) and 0)
    args = build_parser().parse_args(["--data-dir", str(data), "ui", "--port", "8799"])
    cli.cmd_ui(load_config(data_dir=str(data)), args)
    cmd = seen["cmd"]
    assert cmd[cmd.index("--theme.base") + 1] == "dark"
    assert cmd[cmd.index("--server.address") + 1] == "127.0.0.1"


# ---------------------------------------------------------------- version + history

def test_version_single_source_and_changelog():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    rels = changelog.load()
    assert __version__ == pyproject["project"]["version"] == pkg["version"] == rels[0].version
    assert len(rels) >= 2
    assert all(r.items for r in rels)
    assert [r.date for r in rels] == sorted((r.date for r in rels), reverse=True)


def test_changelog_parser_on_sample():
    text = """# x
## [2.0.0] – 2027-01-02 – Nagy kiadás
### Új
- első
  folytatás
- második
### Javítás
- hiba
## [1.9.0] - 2026-12-31
- sima tétel
"""
    rels = changelog.parse(text)
    assert [r.version for r in rels] == ["2.0.0", "1.9.0"]
    assert rels[0].title == "Nagy kiadás" and rels[0].groups["Új"] == ["első folytatás", "második"]
    assert rels[0].groups["Javítás"] == ["hiba"] and rels[1].items == ["sima tétel"]


def test_about_page_and_sidebar_show_version(hh):
    at = AppTest.from_file(str(APP / "views" / "12_Nevjegy.py"), default_timeout=120).run()
    assert not at.exception
    assert at.metric[0].value == __version__
    heads = [e.label for e in at.expander]
    assert len(heads) == len(changelog.load()) >= 2
    assert heads[0].startswith(f"{__version__} · ") and re.search(r"\d{4}\.\d{2}\.\d{2}\.", heads[1])


# ---------------------------------------------------------------- report: structure + texts

def test_every_fact_and_finding_has_explanation_and_justification(hh):
    cfg, con = hh
    for person in ("partner", "me"):
        rep = _report(cfg, con, person)
        assert rep.guide.get("intro") and len(rep.guide.get("severities", {})) == 4
        for s in rep.sections:
            assert s.intro, s.key
            for f in s.facts if s.available else []:
                assert f.what, (person, s.key, f.key)
                assert f.why, (person, s.key, f.key)
        for f in rep.findings:
            assert f.why and "{" not in f.why, f.rule_id


def test_explanation_catalogue_matches_code():
    cat = yaml.safe_load((ROOT / "config" / "rules.yaml").read_text(encoding="utf-8"))
    ex = cat["explanations"]
    code = (ROOT / "src" / "vitalmart" / "report" / "sections.py").read_text(encoding="utf-8")
    used = set(re.findall(r'fact\("([a-z_0-9]+)"', code))
    assert used == set(ex["facts"])
    assert {r["id"] for r in cat["rules"]} == set(ex["rules"])
    assert cat["review_status"] and "felülvizsgálat" in ex["review_note"]


def test_explanations_are_never_diagnostic():
    cat = yaml.safe_load((ROOT / "config" / "rules.yaml").read_text(encoding="utf-8"))
    texts = json.dumps(cat["explanations"], ensure_ascii=False).lower()
    for bad in ("betegsége van", "betegségben szenved", "diagnosztizál", "kórosan",
                "önnek ", "ön beteg", "szívbeteg", "kezelést igényel"):
        assert bad not in texts, bad
    assert "nem diagnózis" in texts


def test_html_report_sections_disclaimer_dark_mode_and_offline(hh):
    cfg, con = hh
    html = render_html(_report(cfg, con, "partner"))
    for s in ("Hogyan olvasd ezt a riportot?", "1 · Összegzés", "2 · Részletes eredmények",
              "3 · Háttér és módszertan", "Mit jelent?", "Indoklás:", "Nem orvosi eszköz"):
        assert s in html, s
    assert html.count('class="fact"') >= 20
    assert "prefers-color-scheme: dark" in html and ':root[data-theme="dark"]' in html
    assert with_theme(html, "dark").startswith('<!doctype html>\n<html lang="hu" data-theme="dark">')
    assert with_theme(html, "system") == html
    markup = re.sub(r"<script.*?</script>", "", html, flags=re.S)   # Plotly source is text
    assert not re.search(r'(src|href)="https?://', markup)          # no CDN / external asset
    assert "<script src=" not in html and "<link " not in html
    assert "&#39;" not in html.split("</style>")[0]                  # CSS not HTML-escaped


def test_pdf_report_has_guide_explanations_and_disclaimer(hh):
    from io import BytesIO

    from pypdf import PdfReader

    cfg, con = hh
    text = "\n".join(p.extract_text() for p in
                     PdfReader(BytesIO(report_pdf(_report(cfg, con, "partner")))).pages)
    assert "Hogyan olvasd ezt a riportot?" in text and "Nem orvosi eszköz" in text
    assert text.count("Mit jelent?") >= 20 and text.count("Indoklás") >= 20


def test_household_members_stay_separate_in_the_report(hh):
    cfg, con = hh
    own = {p: {r[0] for r in con.execute(
        "SELECT source_name FROM dim_source WHERE person_key = ?", [p]).fetchall()}
        for p in ("partner", "me")}
    for person, other in (("partner", "me"), ("me", "partner")):
        rep = _report(cfg, con, person)
        whys = " ".join(f.why for s in rep.sections for f in s.facts)
        assert any(n in whys for n in own[person])
        assert not any(n in whys for n in own[other] if n not in own[person])
        assert {s["name"] for s in rep.sources} <= own[person]


def test_no_outgoing_network_during_report_and_export(hh, monkeypatch):
    """Building, rendering and exporting the report opens no non-loopback connection."""
    cfg, con = hh
    real_connect = socket.socket.connect
    attempts = []

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else str(address)
        if host not in ("127.0.0.1", "::1", "localhost"):
            attempts.append(host)
            raise OSError("network disabled in test")
        return real_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
    rep = _report(cfg, con, "partner")
    render_html(rep)
    report_pdf(rep)
    assert attempts == []


# ---------------------------------------------------------------- v1.3 contrast helpers

def test_primary_label_css_follows_the_mode():
    light = theme.primary_text_css("light")
    assert "stBaseButton-primary" not in light                       # Streamlit's white
    assert "code .token.keyword" in light
    dark = theme.primary_text_css("dark")
    assert "code .token" not in dark
    assert "stBaseButton-primary" in dark and "[data-tag]" in dark and ":hover" in dark
    assert theme.load_palette()["dark"]["primaryTextColor"] in dark and "@media" not in dark
    system = theme.primary_text_css("system")
    assert "@media (prefers-color-scheme: dark)" in system
    assert "@media (prefers-color-scheme: light) { code .token" in system


def test_code_token_colours_are_readable_in_light_mode():
    pal = theme.load_palette()["light"]
    colours = theme.code_token_colours("light")
    assert {"keyword", "string", "number", "operator", "punctuation", "comment"} <= set(colours)
    for cls, colour in colours.items():
        for bg in (pal["backgroundColor"], "#f0f3f6", "#ffffff"):   # page, code block, card
            assert _contrast(colour, bg) >= 4.5, (cls, colour, bg)
    assert theme.code_token_colours("dark") == {}


def test_code_background_only_in_dark():
    assert theme.streamlit_options("dark")["theme.codeBackgroundColor"] == "#0f1419"
    assert theme.streamlit_options("light")["theme.codeBackgroundColor"] is None
    assert theme.streamlit_options("system")["theme.dark.codeBackgroundColor"] == "#0f1419"


@pytest.mark.parametrize("variant", ["light", "dark"])
def test_chart_text_uses_readable_palette_colours(variant):
    import plotly.graph_objects as go

    fig = go.Figure(go.Scatter(x=[1, 2], y=[3, 4]))
    fig.add_trace(go.Heatmap(z=[[1, 2]], xaxis="x", yaxis="y"))
    theme.style_figure(fig, variant)
    assert fig.layout.coloraxis.colorbar.tickfont.color == theme.report_tokens(variant)["muted"]
    tok = theme.report_tokens(variant)
    bg = theme.load_palette()[variant]["backgroundColor"]
    assert fig.layout.font.color == tok["ink"]
    assert fig.layout.xaxis.tickfont.color == fig.layout.yaxis.tickfont.color == tok["muted"]
    assert fig.data[1].colorbar.tickfont.color == tok["muted"]
    assert _contrast(tok["muted"], bg) >= 4.5 and _contrast(tok["ink"], bg) >= 4.5


def test_every_app_chart_goes_through_the_themed_helper():
    offenders = [f"{p.name}:{i}" for p in (APP / "views").glob("*.py")
                 for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
                 if ".plotly_chart(" in line]
    assert offenders == []
