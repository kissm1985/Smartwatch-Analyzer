"""Névjegy – version number and version history (CHANGELOG.md)."""

from __future__ import annotations

import streamlit as st

from vitalmart import __version__, changelog
from vitalmart.i18n import t
from vitalmart.ui import queries as q
from vitalmart.ui.common import disclaimer, get_cfg, page_title

cfg = get_cfg()
page_title("about", t("ui.nav.about"))
st.caption(t("ui.about.intro"))

releases = changelog.load()
c1, c2, c3 = st.columns(3)
c1.metric(t("ui.about.version"), __version__, border=True)
if releases:
    c2.metric(t("ui.about.released"), q.fmt_date(releases[0].date), border=True)
c3.metric(t("ui.about.theme"), t(f"ui.settings.theme_{cfg.ui.theme}"), border=True)

with st.container(border=True):
    st.markdown(f"**{t('ui.about.privacy_title')}**")
    st.markdown(t("ui.about.privacy"))

st.subheader(t("ui.about.history"))
if not releases:
    st.info(t("ui.about.no_history"))
for i, rel in enumerate(releases):
    head = f"{rel.version} · {q.fmt_date(rel.date)}" + (f" · {rel.title}" if rel.title else "")
    with st.expander(head, expanded=i == 0):
        for group, items in rel.groups.items():
            st.markdown(f"**{group}**")
            st.markdown("\n".join(f"- {x}" for x in items))
disclaimer()
