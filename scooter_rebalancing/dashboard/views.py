"""Dispatch metrics, map, event log and fleet comparison."""

from html import escape

import pandas as pd
import streamlit as st

from ..planner import CAPACITY
from ..visuals import BALANCED, DEFICIT, SURPLUS, city_map, fleet_chart, van_color
from . import session
from .controls import render_road_controls

state = st.session_state


def clock_label(snap):
    start_hour = {"Morning": 7, "Daytime": 10, "Evening": 17, "Night": 22}[snap["period"]]
    minute = int(start_hour * 60 + snap["time"] - snap["period_start"]) % 1440
    return f"{minute // 60:02d}:{minute % 60:02d}"


def metric_cell(label, value, unit, hint):
    return (f'<div class="metric"><div class="metric-label">{label}</div><div class="metric-value">{value}'
            f'<span class="unit">{unit}</span></div><div class="metric-hint">{hint}</div></div>')


def render_metrics(snap):
    metrics = snap["metrics"]
    makespan = f'{metrics["makespan"]:.1f}' if metrics["makespan"] is not None else "—"
    deadline_text = f'Deadline at +{snap["deadline"]:g} min'
    values = [
        ("Remaining deficit", metrics["remaining_imbalance"], "scooters", f'{metrics["progress"]:.0f}% resolved'),
        ("Fleet distance", f'{metrics["total_distance"]:.2f}', "km", ""),
        ("Makespan", makespan, "min", deadline_text),
        ("City clock", clock_label(snap), "", f'{snap["period"]} · +{snap["time"]:.1f} min'),
    ]
    st.markdown('<div class="metrics">' + "".join(metric_cell(*v) for v in values) + '</div>',
                unsafe_allow_html=True)


def map_panel(snap):
    closed = sum(r["blocked"] for r in snap["roads"])
    m = snap["metrics"]
    with st.container(border=True):
        st.markdown(f'<div class="panel-heading"><h2>City network</h2><span class="map-meta">'
                    f'{m["zones"]} zones &nbsp; / &nbsp; {len(snap["roads"])} roads &nbsp; / &nbsp; '
                    f'<span class="{"road-alert" if closed else ""}">{closed} closed</span></span></div>',
                    unsafe_allow_html=True)
        st.plotly_chart(city_map(snap), key="city_network", theme=None,
                        config={"displaylogo": False, "displayModeBar": "hover", "scrollZoom": False,
                                "modeBarButtonsToRemove": ["select2d", "lasso2d"]})
        items = [f'<span><i class="swatch" style="background:{color}"></i>{label}</span>'
                 for label, color in (("Surplus +", SURPLUS), ("Deficit −", DEFICIT), ("Balanced", BALANCED))]
        items.extend(['<span><i class="heavy-key"></i>Heavy traffic</span>',
                      '<span><i class="road-key"></i>Closed</span>',
                      '<span><i class="change-key"></i>Replanned</span>'])
        for index, van in enumerate(snap["vans"]):
            color = van_color(index)
            items.append(f'<span style="color:{color}"><b>━</b>{escape(van["id"])}</span>')
        st.markdown('<div class="legend">' + ''.join(items) + '</div>', unsafe_allow_html=True)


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
    with st.expander(f'Event log · {len(events)} events', expanded=True):
        if events:
            st.dataframe(pd.DataFrame([{"Time (+min)": round(event["time"], 2),
                                        "Event": event["type"], "Details": event["message"]}
                                       for event in events]), hide_index=True, width="stretch", height=225)
        else:
            st.caption("No events yet.")


def render_dispatch():
    if state.pop("refresh_controls", False) or session.update_playback():
        st.rerun()
    snap = state.engine.snapshot()
    m = snap["metrics"]
    mode = snap["status"]
    if mode == "Running" and not state.playing:
        mode = "Paused"
    st.markdown(f'<div class="dispatch-summary"><span class="play-state">{escape(mode)}</span> &nbsp; '
                f'<b>{m["total_scooters"]}</b> scooters &nbsp;·&nbsp; '
                f'<b>{m["active_vans"]}/{len(snap["vans"])}</b> active vans &nbsp;·&nbsp; '
                f'<b>{m["replannings"]}</b> replans</div>', unsafe_allow_html=True)
    if snap["status"] == "Stalled":
        st.warning("No more transfers are possible on the current roads.")
    render_metrics(snap)
    snap["directed"] = state.engine.original.get("directed", False)
    map_panel(snap)
    render_road_controls(snap)
    st.subheader("Vans")
    fleet_table(snap)
    event_table(snap)


def render_fleet_comparison():
    benchmark = state.engine.original
    st.write(f'Replay {benchmark["name"]} with two to five vans. Each run uses the same initial stock, '
             f'{benchmark["period"].lower()} traffic, scheduled road events and {benchmark["deadline"]:g}-minute deadline.')
    st.button("Compare fleets", key="compare_fleets", type="primary", on_click=session.run_fleet)
    if state.fleet_result is not None:
        comparisons, recommended = state.fleet_result
        if recommended:
            st.success(f"Smallest fleet to meet the deadline: {recommended} vans.")
        else:
            st.warning("None of the tested fleets resolves every deficit by the deadline.")
        st.plotly_chart(fleet_chart(comparisons, recommended), key="fleet_chart", theme=None,
                        config={"displayModeBar": False})
        st.dataframe(pd.DataFrame([{"Vans": r["vans"], "Makespan (min)": r["makespan"],
                                    "Distance (km)": round(r["total_distance"], 2),
                                    "Remaining deficit": r["remaining_imbalance"],
                                    "Deadline met": r["deadline_met"],
                                    "Utilization (%)": round(r["fleet_utilization"], 1)}
                                   for r in comparisons]), hide_index=True, width="stretch")
