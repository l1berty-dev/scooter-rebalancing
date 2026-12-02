"""Dispatch metrics, map, event log and fleet comparison."""

from html import escape

import pandas as pd
import streamlit as st

from ..planner import CAPACITY
from ..visuals import BALANCED, CLOSED_ROAD, DEFICIT, HEAVY_TRAFFIC, SURPLUS, fleet_chart, van_color
from . import livemap, session
from .controls import render_road_controls
from .results import render_downloads, render_route_sheets

state = st.session_state


def clock_label(snap):
    start_hour = {"Morning": 7, "Daytime": 10, "Evening": 17, "Night": 22}[snap["period"]]
    minute = int(start_hour * 60 + snap["time"] - snap["period_start"]) % 1440
    return f"{minute // 60:02d}:{minute % 60:02d}"


def render_summary(snap):
    metrics = snap["metrics"]
    mode = snap["status"]
    if mode == "Running" and not state.playing:
        mode = "Paused"
    makespan = metrics["makespan"]
    completion = "Unavailable" if mode == "Stalled" else "Pending"
    if makespan is not None:
        completion = f"{makespan:.1f} min"
    remaining = metrics["remaining_imbalance"]
    progress = int(round(metrics["progress"]))
    deadline_status = metrics["deadline_status"]
    st.html(f"""
        <section class="run-summary" aria-label="Run summary">
            <div class="section-heading">
                <h2>Run summary</h2>
                <span class="run-state state-{mode.lower()}">{mode}</span>
            </div>
            <div class="clock">
                <p>City clock</p>
                <strong>{clock_label(snap)}</strong>
                <p>{escape(snap["period"])}, +{snap["time"]:.1f} min</p>
            </div>
            <div class="deficit">
                <div class="deficit-heading"><span>Remaining deficit</span><strong>{remaining} scooters</strong></div>
                <progress value="{progress}" max="100" aria-label="Deficit resolved"></progress>
                <small>{progress}% resolved</small>
            </div>
            <dl class="run-metrics">
                <div><dt>Total van distance</dt><dd>{metrics["total_distance"]:.2f} km</dd></div>
                <div><dt>Last van finishes</dt><dd>{completion}</dd></div>
                <div><dt>Deadline</dt><dd>+{snap["deadline"]:g} min</dd></div>
                <div><dt>Deadline status</dt><dd class="deadline-{deadline_status.lower()}">{deadline_status}</dd></div>
            </dl>
            <p class="run-details">{metrics["active_vans"]} / {len(snap["vans"])} active vans,
                {metrics["replannings"]} replans</p>
        </section>
        """)
    if mode == "Stalled":
        st.warning("No more transfers are possible on the current roads.")
    if deadline_status == "Missed":
        st.warning(f'Deadline missed by {metrics["lateness_minutes"]:.2f} min.')


def map_panel(snap):
    roads = snap["roads"]
    closed = sum(road["blocked"] for road in roads)
    closed_class = " is-closed" if closed else ""
    with st.container(key="road_network"):
        st.html(f"""
            <div class="section-heading map-heading">
                <div><h2>Road network</h2><p>{snap["metrics"]["zones"]} zones, {len(roads)} roads</p></div>
                <span class="closure-count{closed_class}">{closed} closed</span>
            </div>
            """)
        options = ["all", *(van["id"] for van in snap["vans"]), "none"]
        if state.get("route_focus") not in options:
            state.route_focus = "all"
        st.radio("Routes on map", options, key="route_focus", horizontal=True,
                 format_func=lambda value: {"all": "All vans", "none": "Hide routes"}.get(value, value),
                 help="Show the remaining route of one van to read busy maps more easily.")
        livemap.render(session.map_html())
        st.caption("Coloured lines are the routes still ahead; a dashed ring marks each van's next stop. "
                   "The ten cells under a van show its load. Hover over a station, van or road for details.")
        items = [f'<span><i class="swatch" style="background:{color}"></i>{label}</span>'
                 for label, color in (("Surplus +", SURPLUS), ("Deficit −", DEFICIT), ("Balanced", BALANCED))]
        items.extend([
            f'<span><i class="line-key" style="--key-color:{HEAVY_TRAFFIC}"></i>Heavy traffic</span>',
            f'<span><i class="line-key closed-key" style="--key-color:{CLOSED_ROAD}"></i>Closed</span>',
            '<span><b style="color:#f5b54a">⟳</b>&nbsp;Replan</span>',
            '<span><i class="line-key" style="--key-color:#e3eef4"></i>Ring: stock vs target</span>',
        ])
        for index, van in enumerate(snap["vans"]):
            color = van_color(index)
            items.append(f'<span><i class="line-key" style="--key-color:{color}"></i>{escape(van["id"])}</span>')
        st.html('<div class="legend">' + ''.join(items) + '</div>')


def fleet_table(snap):
    zones = {z["id"]: z["name"] for z in snap["zones"]}
    rows = []
    for van in snap["vans"]:
        edge = van["edge"]
        location = f'{zones[edge["u"]]} → {zones[edge["v"]]}' if edge else zones[van["position"]]
        rows.append({
            "Van": van["id"],
            "Status": van["status"],
            "Location": location,
            "Load": f'{van["load"]}/{CAPACITY}',
            "Destination": zones.get(van["destination"], "—"),
            "Distance (km)": round(van["distance"], 2),
            "Elapsed (min)": round(van["elapsed"], 2),
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    with st.expander("Assigned stops and paths"):
        for van in snap["vans"]:
            st.markdown(f'**{van["id"]}**')
            tasks = ' → '.join(f'{"Pick up" if op["delta"] > 0 else "Drop off"} {abs(op["delta"])} at '
                               f'{zones[op["zone"]]}' for op in van["tasks"])
            st.text(tasks or "No pending stops.")
            st.caption("Path · " + (" → ".join(van["route"]) or "At rest"))


def event_table(snap):
    events = snap["events"]
    if events:
        st.dataframe(pd.DataFrame([{"Time (+min)": round(event["time"], 2),
                                    "Event": event["type"], "Details": event["message"]}
                                   for event in reversed(events)]), hide_index=True, width="stretch", height=320)
    else:
        st.caption("No events yet.")


def render_dispatch():
    if state.pop("refresh_controls", False) or session.update_playback():
        st.rerun()
    snap = state.engine.snapshot()
    snap["directed"] = state.engine.original.get("directed", False)
    with st.container(key="dispatch_layout"):
        network, summary = st.columns([2.35, 1], gap="medium")
        with network:
            map_panel(snap)
            render_road_controls(snap)
        with summary:
            render_summary(snap)
    events = len(snap["events"])
    vans, sheets, downloads, log = st.tabs(["Vans and cargo", "Route sheets", "Download results",
                                             f"Event log ({events})"])
    with vans:
        st.caption(f'{snap["metrics"]["total_scooters"]} scooters in the simulation.')
        fleet_table(snap)
    with sheets:
        render_route_sheets(state.engine)
    with downloads:
        render_downloads(state.engine, snap)
    with log:
        event_table(snap)


def render_fleet_comparison():
    benchmark = state.engine.original
    st.subheader("Compare fleet sizes")
    st.caption(f'Same starting stock, roads and {benchmark["deadline"]:g}-minute deadline for two to five vans.')
    st.button("Compare fleets", key="compare_fleets", type="primary", on_click=session.run_fleet)
    if state.fleet_result is not None:
        comparisons, recommended = state.fleet_result
        if recommended:
            st.success(f"Smallest fleet to meet the deadline: {recommended} vans.")
        else:
            st.warning("None of the tested fleets resolves every deficit by the deadline.")
        if any(row["makespan"] is not None for row in comparisons):
            st.plotly_chart(fleet_chart(comparisons, recommended), key="fleet_chart", theme=None,
                            config={"displayModeBar": False})
        st.dataframe(pd.DataFrame([{"Vans": r["vans"], "Makespan (min)": r["makespan"],
                                    "Distance (km)": round(r["total_distance"], 2),
                                    "Remaining deficit": r["remaining_imbalance"],
                                    "Deadline met": r["deadline_met"],
                                    "Utilization (%)": round(r["fleet_utilization"], 1)}
                                   for r in comparisons]), hide_index=True, width="stretch")
