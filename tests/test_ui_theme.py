"""Browser-level checks of the v1.1 look (Playwright via Node, headless Chromium):

* every page in light and dark mode: screenshot, app background, no white / black blocks
  (including the report iframe), no Streamlit exception, no request leaving 127.0.0.1;
* v1.3: WCAG 2.1 AA contrast of every visible text, chart text included (4.5:1, large 3:1);
* the saved theme wins over the operating system's colour scheme;
* switching the theme on the Settings page takes effect and survives a new page load.

Skipped automatically when Node.js or the Playwright package is not available.
Screenshots: $VITALMART_SHOTS_DIR (CI uploads it as an artifact) or <tmp>/shots/*.png.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from vitalmart.cli import free_port
from vitalmart.config import load_config
from vitalmart.datamart import db
from vitalmart.importers.service import run_import
from vitalmart.sample_data import SampleSpec, write_export_zip
from vitalmart.sample_data_garmin import GarminSpec
from vitalmart.sample_data_garmin import write_export_zip as write_garmin
from vitalmart.settings import save_settings

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "tests" / "browser"


def _node_env() -> dict[str, str] | None:
    node = shutil.which("node")
    if not node:
        return None
    env = dict(os.environ)
    try:
        root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        root = ""
    env["NODE_PATH"] = os.pathsep.join(x for x in (env.get("NODE_PATH", ""), root) if x)
    probe = subprocess.run([node, "-e", "require('playwright')"], env=env,
                           capture_output=True, timeout=30)
    if probe.returncode != 0:
        return None
    if Path("/opt/pw-browsers/chromium").exists():
        env.setdefault("PW_CHROMIUM", "")
    return env


NODE_ENV = _node_env()
if NODE_ENV is None and os.environ.get("VITALMART_REQUIRE_BROWSER"):
    # CI: a skipped browser test must not look like a green one
    raise RuntimeError("VITALMART_REQUIRE_BROWSER is set but Node.js + Playwright is missing")
pytestmark = pytest.mark.skipif(NODE_ENV is None, reason="Node.js + Playwright not available")


@pytest.fixture(scope="module")
def data_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("uitheme")
    cfg = load_config(data_dir=str(d / "data"))
    con = db.connect(cfg)
    run_import(con, cfg, write_export_zip(d / "a", SampleSpec(days=100)), person="partner")
    run_import(con, cfg, write_garmin(d / "g", GarminSpec()), person="me")
    con.close()
    return d / "data"


class Server:
    def __init__(self, data: Path) -> None:
        self.port = free_port(8900)
        self.proc = subprocess.Popen(
            [sys.executable, "-c", "from vitalmart.cli import main; raise SystemExit(main())",
             "--data-dir", str(data), "ui", "--port", str(self.port)],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=dict(os.environ, VITALMART_DATA_DIR=str(data)), start_new_session=True)
        self.url = f"http://127.0.0.1:{self.port}"
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(self.url + "/_stcore/health", timeout=2):
                    return
            except OSError:
                time.sleep(0.5)
        self.stop()
        raise RuntimeError("UI did not start")

    def stop(self) -> None:
        """Stop the launcher AND its Streamlit child (it holds the DuckDB lock)."""
        import signal

        try:
            os.killpg(self.proc.pid, signal.SIGTERM)
            self.proc.wait(15)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.proc.pid, signal.SIGKILL)
        deadline = time.monotonic() + 15            # wait until the port is free again
        while time.monotonic() < deadline:
            try:
                urllib.request.urlopen(self.url + "/_stcore/health", timeout=1)
                time.sleep(0.5)
            except OSError:
                return


def _node(script: str, *args: str, timeout: int = 600) -> dict:
    env = dict(NODE_ENV or {})
    if not env.get("PW_CHROMIUM"):
        env.pop("PW_CHROMIUM", None)
    r = subprocess.run(["node", str(SCRIPTS / script), *args], env=env, cwd=ROOT,
                       capture_output=True, text=True, timeout=timeout)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def _lum(rgb: str) -> float:
    r, g, b = (int(x) / 255 for x in rgb[rgb.index("(") + 1:rgb.index(")")].split(",")[:3])
    def f(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_every_page_readable_in_theme_and_local_only(data_dir, tmp_path, mode):
    save_settings(data_dir, {"ui": {"theme": mode}})
    srv = Server(data_dir)                          # fresh start = theme read from settings
    try:
        os_scheme = "light" if mode == "dark" else "dark"     # the saved choice must win
        shots = Path(os.environ.get("VITALMART_SHOTS_DIR") or tmp_path / "shots")
        res = _node("screens.mjs", srv.url, str(shots), os_scheme, mode)
    finally:
        srv.stop()
    assert res["external"] == [], res["external"]             # no traffic beyond 127.0.0.1
    assert len(res["results"]) == 12
    for page in res["results"]:
        assert page["errors"] == 0, page["page"]
        lum = _lum(page["app"])
        assert (lum < 0.03) if mode == "dark" else (lum > 0.85), (page["page"], page["app"])
        assert page["nbad"] == 0, (page["page"], page["bad"])
        assert page["checked"] > 0 and page["nlow"] == 0, (page["page"], page["low"][:5])
        assert Path(page["shot"]).exists()
    report = next(p for p in res["results"] if p["page"] == "Riport")
    assert report["frames"] >= 1                               # the report iframe was checked


def test_theme_switch_on_settings_page_persists(data_dir):
    save_settings(data_dir, {"ui": {"theme": "light"}})
    srv = Server(data_dir)
    try:
        res = _node("switch.mjs", srv.url, "dark", timeout=180)
    finally:
        srv.stop()
    assert _lum(res["before"]) > 0.85                          # started light
    assert _lum(res["after"]) < 0.03                           # dark right after saving
    assert _lum(res["persisted"]) < 0.03                       # and on a new page load
    assert load_config(data_dir=str(data_dir)).ui.theme == "dark"
