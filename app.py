"""Launch the dashboard with python -m streamlit run app.py."""

from html import escape
from importlib.resources import files

import streamlit as st

from scooter_rebalancing.dashboard import session, views
from scooter_rebalancing.dashboard.controls import render_playback, render_sidebar
from scooter_rebalancing.dashboard.provided import render_evaluation_guide, render_replay

STYLESHEET = files("scooter_rebalancing.dashboard").joinpath("dashboard.css")


def main():
    st.set_page_config(page_title="ScooterRebalancing", layout="wide", initial_sidebar_state="auto")
    st.markdown(f"<style>{STYLESHEET.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
    session.initialize()
    render_sidebar()

    state = st.session_state
    scenario = state.engine.original
    case = scenario["name"]
    source = {"Shared v2": "Benchmark v2 · supplied by the benchmark team",
              "Internal": "Our demonstration scenario",
              "Imported JSON": "Uploaded case"}[state.dataset]
    st.subheader(case)
    st.markdown(f'<p class="case-meta">{escape(source)}<span>{escape(state.algorithm)}</span>'
                f'<span>{len(scenario["starts"])} vans · {sum(z["current"] for z in scenario["zones"])} scooters</span></p>',
                unsafe_allow_html=True)
    dispatch, visualizer, fleet, evaluation = st.tabs(
        ["Simulation", "Replay in benchmark visualizer", "Fleet comparison", "How we evaluate"])
    with dispatch:
        render_playback()
        st.fragment(run_every=0.7 if state.playing else None)(views.render_dispatch)()
    with visualizer:
        render_replay()
    with fleet:
        views.render_fleet_comparison()
    with evaluation:
        render_evaluation_guide()


if __name__ == "__main__":
    main()
