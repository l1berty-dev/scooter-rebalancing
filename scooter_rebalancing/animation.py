"""Describe the rest of a run as a timeline the browser can animate smoothly.

The simulator is deterministic until someone edits a road or the period. A copy
of the engine is run to the end, and every road crossing, stop, closure and
replan that happens after the current moment is sent to the map. The browser
then moves the vans continuously instead of waiting for the next Streamlit rerun.
"""
from __future__ import annotations

from copy import deepcopy

from .visuals import van_color

START_HOUR = {"Morning": 7, "Daytime": 10, "Evening": 17, "Night": 22}


def _road_minutes(engine, road):
    return engine.graph[road["u"]][road["v"]]["time"]


def scene(engine, start=None, end=None, rate=0.0, focus="all", wall_ms=None):
    """Timeline from the engine's current state.

    start/end/rate tell the browser which interval to animate: equal start and end draw a
    still frame, end=None plays until the last event at `rate` simulated minutes per second.
    """
    now = engine.time
    future = deepcopy(engine)
    future.run()

    nodes = []
    for zone in engine.scenario["zones"]:
        station = zone.get("kind", "").lower() != "junction"
        nodes.append(dict(
            id=zone["id"], x=zone["x"], y=zone["y"], station=station,
            label=zone.get("station_id") or zone["name"], name=zone["name"], kind=zone["kind"],
            stock=engine.current[zone["id"]], target=engine.target[zone["id"]]))
    roads = [dict(id=r["id"], u=r["u"], v=r["v"], km=r["km"], minutes=round(_road_minutes(engine, r), 4),
                  traffic=round(r.get("multiplier", 1.0), 3), blocked=bool(r["blocked"]))
             for r in engine.scenario["roads"]]

    vans = []
    for index, (van, ahead) in enumerate(zip(engine.vans, future.vans)):
        segments = [dict(road=t["road"], u=t["u"], v=t["v"], t0=t["entered"], t1=t["arrived"])
                    for t in ahead.traversals[len(van.traversals):]]
        stops = [dict(t=s["time"], node=s["zone"], delta=s["delta"], load=s["load_after"])
                 for s in ahead.services[len(van.services):]]
        vans.append(dict(id=van.id, color=van_color(index), node=van.position, load=van.load,
                         segments=segments, stops=stops))

    road_events = [dict(t=e["time"], road=e["road"], blocked=e["type"] == "Road blocking")
                   for e in future.events[len(engine.events):]
                   if e["type"] in ("Road blocking", "Road reopening")]
    reroutes = [dict(t=r["at_minute"], van=r["truck_id"], node=r["node_id"])
                for r in future.reroutes[len(engine.reroutes):]]

    return dict(
        now=now, start=now if start is None else start, end=end, rate=rate, wall_ms=wall_ms,
        finish=future.time, deadline=engine.deadline, period=engine.period,
        clock_origin=START_HOUR[engine.period] * 60 - engine.period_start,
        directed=bool(engine.original.get("directed", False)), focus=focus,
        nodes=nodes, roads=roads, vans=vans, road_events=road_events, reroutes=reroutes,
    )
