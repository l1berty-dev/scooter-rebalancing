"""Launch the dashboard with python -m streamlit run app.py."""

from importlib.resources import files

import streamlit as st

from scooter_rebalancing.dashboard import session, views
from scooter_rebalancing.dashboard.controls import render_playback, render_sidebar
from scooter_rebalancing.dashboard.provided import render_provided_visualizer, render_evaluation_guide

STYLESHEET = files("scooter_rebalancing.dashboard").joinpath("dashboard.css")


def main():
    st.set_page_config(page_title="ScooterRebalancing", layout="wide", initial_sidebar_state="auto")
    st.markdown(f"<style>{STYLESHEET.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
    session.initialize()
    render_sidebar()

    state = st.session_state
    scenario = state.engine.original
    case = scenario["name"]
    st.html(f"""
        <div class="case-header">
            <h1>Scooter rebalancing</h1>
            <p>Plan scooter transfers. Follow the vans. React to road closures.</p>
        </div>
        """)
    st.subheader(case)
    if state.dataset == "Shared v2":
        st.markdown("**Provided benchmark from other teams.** Routes calculated by our solver.")
    else:
        st.caption("Our demonstration scenario" if state.dataset == "Internal" else "Your uploaded scenario")
    dispatch, visualizer, fleet, evaluation = st.tabs(["Simulation", "Provided visualizer", "Fleet comparison", "How we evaluate"])
    with dispatch:
        render_playback()
        st.fragment(run_every=0.7 if state.playing else None)(views.render_dispatch)()
    with visualizer:
        render_provided_visualizer()
    with fleet:
        views.render_fleet_comparison()
    with evaluation:
        render_evaluation_guide()


if __name__ == "__main__":
    main()
