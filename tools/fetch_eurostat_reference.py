"""Build config/reference_eu.yaml from official Eurostat data (DEVELOPMENT-TIME tool).

    uv run python tools/fetch_eurostat_reference.py            # downloads, writes the YAML

The app itself never goes online: the report reads the committed YAML only. This tool is
run by a developer when the reference data should be refreshed (e.g. a new EHIS wave), and
the regenerated file is reviewed and committed like any other change.

Source: European Health Interview Survey (EHIS), EU27_2020, all education levels, by sex and
age class. Eurostat data may be reused with attribution (© European Union, Eurostat; CC BY
4.0); the values are rounded here, which is stated in the file.
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

import yaml

API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{code}?format=JSON&lang=EN&geo=EU27_2020"
YEAR = "2019"
AGES = ["Y18-24", "Y25-34", "Y35-44", "Y45-54", "Y55-64", "Y65-74", "Y_GE75"]
SEXES = {"F": "female", "M": "male"}

DATASETS = {
    # report fact key → dataset, the category dimension and the categories kept (code → label)
    "who_mean": {
        "code": "hlth_ehis_pe2e", "dim": "duration",
        "cats": {"MN_GE150": "legalább heti 150 perc", "MN_GE300": "legalább heti 300 perc",
                 "MN0": "nem végez szabadidős aerob mozgást"},
    },
    "bmi": {
        "code": "hlth_ehis_bm1e", "dim": "bmi",
        "cats": {"BMI_LT18P5": "BMI 18,5 alatt", "BMI18P5-24": "BMI 18,5–24,9",
                 "BMI25-29": "BMI 25–29,9", "BMI_GE30": "BMI 30 vagy felett",
                 "BMI_GE25": "BMI 25 vagy felett"},
    },
    # v1.3: WHO recommendation – muscle-strengthening on at least 2 days a week (MV_MSC), and
    # that together with at least 150 min aerobic activity a week (MV_AERO_MSC); definition:
    # Eurostat Statistics Explained, "Health-enhancing physical activity statistics".
    "strength_days": {
        "code": "hlth_ehis_pe9e", "dim": "physact",
        "cats": {"MV_MSC": "izomerősítés legalább heti 2 napon",
                 "MV_AERO_MSC": "izomerősítés heti 2 napon és legalább heti 150 perc aerob mozgás"},
        "definition": "https://ec.europa.eu/eurostat/statistics-explained/index.php?title="
                      "Health-enhancing_physical_activity_statistics",
    },
}


def _age_band(code: str) -> tuple[int, int | None]:
    if code.startswith("Y_GE"):
        return int(code[4:]), None
    lo, hi = code[1:].split("-")
    return int(lo), int(hi)


def _cell(d: dict[str, Any], **sel: str) -> float | None:
    pos = 0
    for k, s in zip(d["id"], d["size"], strict=True):
        pos = pos * s + d["dimension"][k]["category"]["index"][sel[k]]
    v = d["value"].get(str(pos))
    return None if v is None else round(float(v), 1)


def build(raw: dict[str, dict[str, Any]], retrieved: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "version": 1,
        "geo": "EU27_2020",
        "geo_label": "Európai Unió, 27 tagállam",
        "retrieved": retrieved,
        "licence": "© Európai Unió, Eurostat – az adatok forrásmegjelöléssel szabadon "
                   "felhasználhatók (CC BY 4.0). Módosítás: egy tizedesre kerekítve, "
                   "magyar címkékkel. Az Eurostat nem felel a felhasználásért.",
        "sources": {}, "metrics": {},
    }
    for fact_key, spec in DATASETS.items():
        d = raw[spec["code"]]
        out["sources"][spec["code"]] = {
            "title": d["label"], "publisher": "Eurostat",
            "survey": "European Health Interview Survey (EHIS), 3. hullám",
            "year": int(YEAR), "updated": d.get("updated", ""),
            "url": f"https://ec.europa.eu/eurostat/databrowser/view/{spec['code']}/default/table",
        }
        if spec.get("definition"):
            out["sources"][spec["code"]]["definition"] = spec["definition"]
        rows = []
        for sex_code, sex in SEXES.items():
            for age in AGES:
                lo, hi = _age_band(age)
                shares = {}
                for cat in spec["cats"]:
                    v = _cell(d, freq="A", unit="PC", **{spec["dim"]: cat}, isced11="TOTAL",
                              sex=sex_code, age=age, geo="EU27_2020", time=YEAR)
                    if v is not None:
                        shares[cat] = v
                rows.append({"sex": sex, "age_min": lo, "age_max": hi, "shares": shares})
        out["metrics"][fact_key] = {"source": spec["code"], "kind": "share", "unit": "%",
                                    "categories": dict(spec["cats"]), "rows": rows}
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1]
                   / "config" / "reference_eu.yaml")
    p.add_argument("--from-dir", type=Path, help="read <code>.json files instead of downloading")
    a = p.parse_args()
    raw = {}
    for spec in DATASETS.values():
        code = spec["code"]
        if a.from_dir:
            raw[code] = json.loads((a.from_dir / f"{code}.json").read_text(encoding="utf-8"))
        else:
            with urllib.request.urlopen(API.format(code=code), timeout=120) as r:
                raw[code] = json.load(r)
    data = build(raw, date.today().isoformat())
    header = ("# GENERÁLT FÁJL – tools/fetch_eurostat_reference.py (ne szerkeszd kézzel).\n"
              "# Európai összehasonlító adatok a riportkártyákhoz: Eurostat EHIS 2019, EU27,\n"
              "# nem és korcsoport szerint (az azonos nemű és korú uniós felnőttek aránya, %).\n"
              "# A riport ezt a helyi fájlt olvassa; futás közben nincs hálózati kérés.\n")
    a.out.write_text(header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False,
                                             width=100), encoding="utf-8")
    print(f"written: {a.out}")


if __name__ == "__main__":
    main()
