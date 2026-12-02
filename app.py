"""Launch the dashboard with python -m streamlit run app.py."""

from html import escape
from importlib.resources import files

import streamlit as st

from scooter_rebalancing.dashboard import session, views
from scooter_rebalancing.dashboard.controls import render_sidebar

STYLESHEET = files("scooter_rebalancing.dashboard").joinpath("dashboard.css")


def main():
    st.set_page_config(page_title="ScooterRebalancing", layout="wide", initial_sidebar_state="expanded")
    st.markdown(f"<style>{STYLESHEET.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
    session.initialize()
    render_sidebar()

    state = st.session_state
    scenario = state.engine.original
    case = escape(scenario["name"])
    st.markdown(
        f'<div class="top"><h1>{case}</h1></div>'
        f'<p class="scenario">{escape(state.dataset)} · Seed {scenario["seed"]}</p>',
        unsafe_allow_html=True,
    )
    dispatch, fleet = st.tabs(["Dispatch", "Fleet size"])
    with dispatch:
        st.fragment(run_every=0.7 if state.playing else None)(views.render_dispatch)()
    with fleet:
        views.render_fleet_comparison()


if __name__ == "__main__":
    main()
