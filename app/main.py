"""VitalMart Streamlit entry point:  uv run streamlit run app/main.py

The bundled .streamlit/config.toml binds to 127.0.0.1 and disables telemetry.
"""

from __future__ import annotations

import streamlit as st

from vitalmart.i18n import t
from vitalmart.ui import theme
from vitalmart.ui.common import ICONS, get_cfg, guard_localhost, sidebar_footer

st.set_page_config(page_title="VitalMart", page_icon=ICONS["app"], layout="wide")
cfg = get_cfg()
theme.apply(cfg.ui.theme)          # light / dark / system – saved in settings.yaml
if css := theme.primary_text_css(cfg.ui.theme):          # v1.3: readable labels on teal
    st.html(css)
guard_localhost()

# Material Symbols (bundled with Streamlit, no download) – one icon set for the whole app
PAGES = [
    ("section_data", [("1_Attekintes", "overview", True), ("2_Import", "import", False),
                      ("5_Adatminoseg", "quality", False), ("8_Esemenyek", "events", False)]),
    ("section_analysis", [("3_Riport", "report", False), ("4_Elemzo", "explorer", False),
                          ("9_Halado", "advanced", False), ("10_Nezetek", "views", False)]),
    ("section_system", [("6_Export", "export", False), ("11_SQL", "sql", False),
                        ("7_Beallitasok", "settings", False), ("12_Nevjegy", "about", False)]),
]
pages = {t(f"ui.nav.{section}"): [
    st.Page(f"views/{file}.py", title=t(f"ui.nav.{key}"), icon=ICONS[key], default=default)
    for file, key, default in items] for section, items in PAGES}
nav = st.navigation(pages)
sidebar_footer()
nav.run()
