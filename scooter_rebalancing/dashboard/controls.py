"""Dataset, playback and road controls."""

import streamlit as st

from ..city import PERIODS, SCENARIOS
from ..engine import ALGORITHMS
from . import session

state = st.session_state


def render_sidebar():
    with st.sidebar:
        st.markdown('<div class="brand"><span class="brandmark" aria-hidden="true">'
                    '<svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" '
                    'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">'
                    '<path d="M3 16h6l6-9h6M3 11h4m10 3h4"/></svg></span>ScooterRebalancing</div>', unsafe_allow_html=True)
        st.selectbox("Scenario source", session.available_datasets(), key="dataset", on_change=session.select_benchmark,
                     format_func=lambda value: {"Shared v2": "Provided benchmark cases", "Internal": "Our demonstration scenarios",
                                                "Imported JSON": "Uploaded case"}[value])
        if state.dataset == "Internal":
            st.caption("Scenarios created by our team for demonstrations and stress tests. These are separate from the provided benchmark.")
            st.selectbox("Demonstration", SCENARIOS,
                         key="benchmark_choice", on_change=session.select_benchmark)
        elif state.dataset == "Shared v2":
            cases = list(session.shared_index())
            st.selectbox("Case from the provided benchmark", cases,
                         key="shared_case", on_change=session.select_benchmark,
                         help="A fixed input supplied by the benchmark team: city, scooter stock, targets, vans, traffic and closures.")
            st.caption("All 1,000 supplied cases are included. Their inputs are used unchanged.")
        st.selectbox("Algorithm", list(ALGORITHMS), key="algorithm", on_change=session.reset_run,
                     help="Our planner assigns transfers and finds paths. Hill climbing improves the initial greedy plan. Changing this restarts the case.")
        if state.dataset == "Internal":
            with st.expander("Advanced demonstration settings"):
                st.selectbox("Traffic and demand period", list(PERIODS), key="period_input", on_change=session.change_period)
                with st.form("scenario_settings"):
                    st.number_input("Scooters", min_value=150, max_value=200, step=1, key="config_scooters")
                    st.number_input("Vans", min_value=2, max_value=5, step=1, key="config_vans")
                    st.number_input("Reproducibility seed", step=1, key="config_seed",
                                    help="The same number generates the same city and initial stock. This is only for our generated scenarios; provided cases are fixed files.")
                    st.form_submit_button("Apply and restart", on_click=session.configure)
        with st.expander("Upload a case file"):
            st.file_uploader("Case JSON", type="json", key="uploaded_json", on_change=session.import_uploaded)
        if "error" in state:
            st.error(state.error)


def render_playback():
    with st.container(key="playback_controls"):
        engine = state.engine
        terminal = engine.finished
        buttons, speed = st.columns([3.2, 1.5], gap="large", vertical_alignment="bottom")
        with buttons:
            st.caption("Simulation controls")
            play, finish, step, reset = st.columns([1, 1.2, 1.1, .8], gap="small")
        label = "Pause" if state.playing else ("Play" if engine.time == 0 else "Resume")
        play.button(label, key="toggle_sim", type="primary", on_click=session.toggle_run, disabled=terminal,
                    width="stretch", help="Animate the vans along their planned routes.")
        finish.button("Run to end", key="finish_sim", on_click=session.finish_run,
                      disabled=terminal, width="stretch", help="Calculate the completed run immediately.")
        step.button("Step +1 min", key="step_sim", on_click=session.step_run,
                    disabled=state.playing or terminal, width="stretch")
        reset.button("Reset", key="reset_sim", on_click=session.reset_run, width="stretch")
        speed.select_slider("Playback speed", options=[1, 3, 10, 30], value=3, key="speed",
                            format_func=lambda value: f"{value} min/s",
                            help="Simulated minutes per real second. Changing speed keeps your current progress.")


def render_road_controls(snap):
    roads = {road["id"]: road for road in snap["roads"]}
    if not roads:
        st.caption("No roads in this benchmark.")
        return
    road_col, block_col, open_col = st.columns([3, 1, 1], vertical_alignment="bottom")
    labels = {z["id"]: z["name"] for z in snap["zones"]}
    selected = road_col.selectbox("Road to close or reopen", list(roads), key="road_selection",
                                  format_func=lambda rid: f'{labels[roads[rid]["u"]]} {"→" if snap["directed"] else "↔"} {labels[roads[rid]["v"]]} ({rid})')
    road = roads[selected]
    direction = "→" if snap["directed"] else "↔"
    block_col.button("Close road", key="block_road", on_click=session.set_road, args=(True,),
                     disabled=road["blocked"], width="stretch")
    open_col.button("Reopen road", key="reopen_road", on_click=session.set_road, args=(False,),
                    disabled=not road["blocked"], width="stretch")
    st.caption(f'{labels[road["u"]]} {direction} {labels[road["v"]]}')
