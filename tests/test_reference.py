"""v1.2: European comparison row on report cards (Eurostat EHIS 2019, EU27, by sex and age).
v1.3: muscle-strengthening reference (hlth_ehis_pe9e), "no official reference" on every other
card (except self-referenced ones), source list in the methodology.

Covers the test plan of the specification: lookup by sex / age band / metric incl. band
limits and missing data, formatting (unit, source, period), two different profiles in an
integrated report, no outgoing network, unchanged existing card texts. Synthetic data only.
"""

from __future__ import annotations

import copy
import io
import re
import socket
from datetime import date
from pathlib import Path

import pytest
import yaml

from vitalmart.config import load_config
from vitalmart.datamart import db
from vitalmart.export.pdf import report_pdf
from vitalmart.importers.service import run_import
from vitalmart.report import engine, reference
from vitalmart.report.reference import Profile, ReferenceData, compare, load
from vitalmart.report.render import render_html
from vitalmart.sample_data import SampleSpec, write_export_zip
from vitalmart.sample_data_garmin import GarminSpec
from vitalmart.sample_data_garmin import write_export_zip as write_garmin
from vitalmart.ui import queries as q

ROOT = Path(__file__).resolve().parents[1]
TEXTS = yaml.safe_load((ROOT / "config" / "rules.yaml").read_text(encoding="utf-8"))[
    "explanations"]["reference"]
ON = date(2024, 6, 1)


def _cell(metric: str, sex: str, age_min: int, cat: str) -> float:
    rows = load().metrics[metric].rows
    return next(r for r in rows if r.sex == sex and r.age_min == age_min).shares[cat]


def _num(v: float) -> str:
    return (f"{v:.0f}" if float(v).is_integer() else f"{v:.1f}").replace(".", ",")


# ---------------------------------------------------------------- data file

def test_reference_file_is_complete_and_valid():
    data = load()
    assert set(data.metrics) == {"who_mean", "bmi", "strength_days"}
    assert data.sources["hlth_ehis_pe9e"].definition.startswith(
        "https://ec.europa.eu/eurostat/statistics-explained/")
    for key, m in data.metrics.items():
        assert m.unit == "%" and m.kind == "share"
        src = data.sources[m.source]
        assert src.publisher == "Eurostat" and src.year == 2019 and "EHIS" in src.survey
        for sex in ("female", "male"):
            bands = sorted((r.age_min, r.age_max) for r in m.rows if r.sex == sex)
            assert bands == [(18, 24), (25, 34), (35, 44), (45, 54), (55, 64), (65, 74),
                             (75, None)], key
            assert all(set(r.shares) == set(m.categories) for r in m.rows)
    assert "CC BY 4.0" in data.licence and "Eurostat" in data.licence


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d["metrics"]["bmi"]["rows"][1].update(age_min=20), "overlapping"),
    (lambda d: d["metrics"]["bmi"]["rows"][0]["shares"].update(XX=1.0), "unknown categories"),
    (lambda d: d["metrics"]["bmi"]["rows"][0]["shares"].update(BMI_GE30=101.0), "0–100"),
    (lambda d: d["metrics"]["bmi"].update(source="nincs"), "unknown sources"),
    (lambda d: d["metrics"]["bmi"]["rows"][0].update(sex="other"), "sex"),
])
def test_reference_file_validation_rejects_bad_data(mutate, message):
    raw = yaml.safe_load((ROOT / "config" / "reference_eu.yaml").read_text(encoding="utf-8"))
    bad = copy.deepcopy(raw)
    mutate(bad)
    with pytest.raises(ValueError, match=message):
        ReferenceData.model_validate(bad)


# ---------------------------------------------------------------- lookup + formatting

@pytest.mark.parametrize("birth_year, band", [
    (2006, 18), (2000, 18), (1999, 25), (1990, 25), (1980, 35), (1975, 45), (1960, 55),
    (1950, 65), (1949, 75), (1920, 75),
])
def test_lookup_by_age_band_limits(birth_year, band):
    c = compare("who_mean", Profile("female", birth_year), ON, TEXTS)
    v = _cell("who_mean", "female", band, "MN_GE150")
    assert c.text and f"{_num(v)}%-a mozog" in c.text
    label = f"{band}–" if band < 75 else "75 évesek és idősebbek"
    assert label in c.text


def test_lookup_by_sex_gives_different_values():
    f = compare("bmi", Profile("female", 1984), ON, TEXTS)
    m = compare("bmi", Profile("male", 1984), ON, TEXTS)
    assert "(nők, 35–44 évesek)" in f.text and "(férfiak, 35–44 évesek)" in m.text
    assert f.text != m.text
    assert f"{_num(_cell('bmi', 'female', 35, 'BMI18P5-24'))}%-ának" in f.text
    assert f"{_num(_cell('bmi', 'male', 35, 'BMI18P5-24'))}%-ának" in m.text


def test_formatting_unit_source_period_and_caveat():
    c = compare("who_mean", Profile("male", 1970), ON, TEXTS)
    assert re.search(r"\d+(,\d)?%-a", c.text)                       # unit: per cent
    assert "Eurostat" in c.source and "2019" in c.source and "hlth_ehis_pe2e" in c.source
    assert "Európai Unió, 27 tagállam" in c.source and "))" not in c.source
    assert "nem orvosi értékelés" in c.caveat and "nem diagnózis" in c.caveat
    assert "önbevalláson" in c.caveat                                # method difference
    assert not c.missing


@pytest.mark.parametrize("profile, key", [
    (Profile(None, 1980), "sex_missing"), (Profile("other", 1980), "sex_other"),
    (Profile("female", None), "birth_missing"), (Profile("male", 2010), "age_out"),
])
def test_missing_profile_data_gives_reason_never_a_number(profile, key):
    c = compare("bmi", profile, ON, TEXTS)
    assert c.text == "" and c.source == "" and c.missing == TEXTS["missing"][key]
    assert not re.search(r"\d+(,\d)?\s?%", c.missing)


def test_metric_without_reference_says_so_without_a_number():
    for key in ("sleep_mean", "rhr_mean", "hrv_mean", "steps_mean", "stress_mean", "vo2max"):
        for prof in (Profile("female", 1980), Profile(None, None)):
            c = compare(key, prof, ON, TEXTS)
            assert c.shown and c.none and c.text == "" and c.source == ""
            assert c.missing == TEXTS["missing"]["no_reference"]
            assert not re.search(r"\d", c.missing)


def test_self_referenced_cards_get_no_row():
    assert set(TEXTS["not_applicable"]) == {"nights", "vs_prev", "rhr_baseline",
                                            "outside_band", "hrv_trend"}
    for key in TEXTS["not_applicable"]:
        assert not compare(key, Profile("female", 1980), ON, TEXTS).shown


def test_strength_reference_values_and_sentence():
    f = compare("strength_days", Profile("female", 1984), ON, TEXTS)
    m = compare("strength_days", Profile("male", 1984), ON, TEXTS)
    assert f.text != m.text and not f.none
    assert f"{_num(_cell('strength_days', 'female', 35, 'MV_MSC'))}%-a" in f.text
    assert f"{_num(_cell('strength_days', 'female', 35, 'MV_AERO_MSC'))}%-a" in f.text
    assert "hlth_ehis_pe9e" in f.source and "nem diagnózis" in f.caveat
    # official values (Eurostat, EU27, 2019): women 35–44 → 17.0 / 11.2 %
    assert (_cell("strength_days", "female", 35, "MV_MSC"),
            _cell("strength_days", "female", 35, "MV_AERO_MSC")) == (17.0, 11.2)
    for r in load().metrics["strength_days"].rows:     # "both" can never exceed "strength"
        assert r.shares["MV_AERO_MSC"] <= r.shares["MV_MSC"]


def test_profile_at_uses_version_valid_on_day_else_current(tmp_path):
    cfg = load_config(data_dir=str(tmp_path / "data"))
    con = db.connect(cfg)
    assert reference.profile_at(con, "x", ON) == Profile(None, None)
    q.save_profile(con, "x", birth_year=1980, sex="female", height_cm=None, max_hr=None,
                   max_hr_source=None, zones=None, today=date(2024, 1, 1))
    q.save_profile(con, "x", birth_year=1981, sex="male", height_cm=None, max_hr=None,
                   max_hr_source=None, zones=None, today=date(2025, 1, 1))
    assert reference.profile_at(con, "x", date(2024, 6, 1)) == Profile("female", 1980)
    assert reference.profile_at(con, "x", date(2025, 6, 1)) == Profile("male", 1981)
    assert reference.profile_at(con, "x", date(2020, 1, 1)) == Profile("male", 1981)
    con.close()


# ---------------------------------------------------------------- integrated report

@pytest.fixture(scope="module")
def hh(tmp_path_factory):
    d = tmp_path_factory.mktemp("ref")
    cfg = load_config(data_dir=str(d / "data"))
    con = db.connect(cfg)
    run_import(con, cfg, write_export_zip(d / "a", SampleSpec()), person="partner")
    run_import(con, cfg, write_garmin(d / "g", GarminSpec()), person="me")
    yield cfg, con
    con.close()


def _report(cfg, con, person):
    return engine.build(con, cfg, person, *engine.default_period(con, person, 90))


def _card(html: str, label: str) -> str:
    i = html.index(f'<div class="label">{label}</div>')
    return html[i:html.index('<div class="fact">', i) if '<div class="fact">' in html[i:]
                else len(html)]


def test_two_profiles_show_their_own_values_below_the_existing_texts(hh):
    cfg, con = hh
    # without profile: reason, no figure; existing texts recorded for the regression check
    before = {p: {(f.key, f.what, f.why) for s in _report(cfg, con, p).sections
                  for f in s.facts} for p in ("partner", "me")}
    rep = _report(cfg, con, "partner")
    who = next(f for s in rep.sections for f in s.facts if f.key == "who_mean")
    assert who.ref is not None and who.ref.text == "" and "nem" in who.ref.missing

    q.save_profile(con, "partner", birth_year=1984, sex="female", height_cm=168, max_hr=None,
                   max_hr_source=None, zones=None)
    q.save_profile(con, "me", birth_year=1952, sex="male", height_cm=180, max_hr=None,
                   max_hr_source=None, zones=None)
    texts = {}
    for person in ("partner", "me"):
        rep = _report(cfg, con, person)
        after = {(f.key, f.what, f.why) for s in rep.sections for f in s.facts}
        assert before[person] <= after | {("bmi", "", "")}      # what/why unchanged
        html = render_html(rep)
        card = _card(html, "WHO-egyenértékes aktív percek (heti átlag)")
        assert card.index("Mit jelent?") < card.index("Indoklás:") \
            < card.index("Európai összehasonlítás")
        assert "Eurostat" in card and "2019" in card and "nem diagnózis" in card
        texts[person] = next(f.ref.text for s in rep.sections for f in s.facts
                             if f.key == "who_mean")
    age_p, age_m = (2024 - 1984), (2024 - 1952)
    assert "(nők, 35–44 évesek)" in texts["partner"] and age_p in range(35, 45)
    assert "(férfiak, 65–74 évesek)" in texts["me"] and age_m in range(65, 75)
    assert texts["partner"] != texts["me"]


def test_every_card_has_a_reference_row_or_is_self_referenced(hh):
    """Acceptance: every supported metric shows a European reference or says there is none."""
    cfg, con = hh
    q.save_profile(con, "partner", birth_year=1984, sex="female", height_cm=168, max_hr=None,
                   max_hr_source=None, zones=None)
    for person in ("partner", "me"):
        rep = _report(cfg, con, person)
        facts = [f for s in rep.sections for f in s.facts]
        assert facts
        for f in facts:
            if f.key in TEXTS["not_applicable"]:
                assert f.ref is None, f.key
            else:
                assert f.ref is not None and (f.ref.text or f.ref.missing), f.key
                if f.ref.text:
                    assert "Forrás:" in f.ref.source, f.key


def test_methodology_lists_reference_sources_in_html_and_pdf(hh):
    cfg, con = hh
    rep = _report(cfg, con, "partner")
    codes = [r.code for r in rep.ref_sources["items"]]
    assert codes == ["hlth_ehis_bm1e", "hlth_ehis_pe2e", "hlth_ehis_pe9e"]
    html = render_html(rep)
    block = html[html.index('id="referenciak"'):html.index('id="nyilatkozat"')]
    assert all(c in block for c in codes) and "CC BY 4.0" in block and "2019" in block
    from pypdf import PdfReader
    text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(report_pdf(rep))).pages)
    assert TEXTS["sources_title"] in text and all(c in text for c in codes)


def test_every_comparison_row_has_caveat_and_pdf_shows_it(hh):
    cfg, con = hh
    q.save_profile(con, "partner", birth_year=1984, sex="female", height_cm=168, max_hr=None,
                   max_hr_source=None, zones=None)
    rep = _report(cfg, con, "partner")
    rows = [f.ref for s in rep.sections for f in s.facts if f.ref is not None]
    assert rows and all(r.caveat and "nem diagnózis" in r.caveat for r in rows if r.text)
    from pypdf import PdfReader
    text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(report_pdf(rep))).pages)
    assert text.count("Európai összehasonlítás") >= len([r for r in rows if r.text])


def test_no_outgoing_network_while_building_the_report(hh, monkeypatch):
    cfg, con = hh
    reference.load.cache_clear()
    real = socket.socket.connect
    attempts = []

    def guarded(self, address):
        host = address[0] if isinstance(address, tuple) else str(address)
        if host not in ("127.0.0.1", "::1", "localhost"):
            attempts.append(host)
            raise OSError("network disabled in test")
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded)
    rep = _report(cfg, con, "partner")
    render_html(rep)
    report_pdf(rep)
    assert attempts == []


# ---------------------------------------------------------------- generator tool

def test_fetch_tool_builds_the_file_from_json_stat_offline():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "fetch_eurostat_reference", ROOT / "tools" / "fetch_eurostat_reference.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def jsonstat(dim: str, cats: list[str]) -> dict:
        ids = ["freq", "unit", dim, "isced11", "sex", "age", "geo", "time"]
        cat = {"freq": ["A"], "unit": ["PC"], dim: cats, "isced11": ["TOTAL"],
               "sex": ["F", "M"], "age": mod.AGES, "geo": ["EU27_2020"], "time": ["2019"]}
        size = [len(cat[k]) for k in ids]
        n = 1
        for s in size:
            n *= s
        return {"label": dim, "id": ids, "size": size, "updated": "x",
                "dimension": {k: {"category": {"index": {c: i for i, c in enumerate(cat[k])}}}
                              for k in ids},
                "value": {str(i): float(i % 100) for i in range(n)}}

    raw = {spec_["code"]: jsonstat(spec_["dim"], list(spec_["cats"]))
           for spec_ in mod.DATASETS.values()}
    out = mod.build(raw, "2026-12-11")
    data = ReferenceData.model_validate(out)              # the app's own validation
    assert set(data.metrics) == {"who_mean", "bmi", "strength_days"}
    assert data.retrieved == "2026-12-11"
    assert len(data.metrics["bmi"].rows) == 14
