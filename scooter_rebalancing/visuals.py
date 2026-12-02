"""Offline Plotly views for a dispatch snapshot and independent fleet runs."""
from collections import defaultdict
from html import escape
from math import atan2, degrees, hypot

import plotly.graph_objects as go

from .planner import CAPACITY

VAN_COLORS = ("#78ccff", "#ffd280", "#c5b4ff", "#6ae7dc", "#edabdc")
SURPLUS = "#89d6a8"
DEFICIT = "#f3a5ab"
BALANCED = "#c3d2dc"
CLOSED_ROAD = "#ff8591"
HEAVY_TRAFFIC = "#7f9aab"  # Neutral, so only vans use strong colours
MAP_BG = "#122a3a"
MAP_TEXT = "#e3eef4"
CHART_FONT = "Avenir Next, Segoe UI, sans-serif"


def van_color(index):
    return VAN_COLORS[index % len(VAN_COLORS)]


def _xy(zones):
    """Normalize the schematic while retaining the order on each axis."""
    xs = [zone["x"] for zone in zones]
    ys = [zone["y"] for zone in zones]
    left, right = min(xs), max(xs)
    bottom, top = min(ys), max(ys)

    def scale(value, lower, upper):
        return (value - lower) / (upper - lower) if upper > lower else 0.5

    return {
        zone["id"]: (9 + 82 * scale(zone["x"], left, right), 8 + 43 * scale(zone["y"], bottom, top))
        for zone in zones
    }


def _traffic_color(multiplier):
    if multiplier >= 1.65:
        return HEAVY_TRAFFIC
    if multiplier >= 1.25:
        return "#5b778a"
    return "#3f5a6b"


def _road_width(color, directed):
    width = 2 if directed else 4
    return width + (.7 if color == HEAVY_TRAFFIC else 0)


def _add_roads(fig, roads, points, directed):
    segments = defaultdict(lambda: ([], []))
    markers = defaultdict(list)
    for road in roads:
        u, v = points[road["u"]], points[road["v"]]
        dx, dy = v[0] - u[0], v[1] - u[1]
        norm = hypot(dx, dy) or 1
        # Give opposite directed arcs their own lane, visible even if one direction closes.
        ox, oy = (-.56 * dy / norm, .56 * dx / norm) if directed else (0, 0)
        blocked = road["blocked"]
        color = CLOSED_ROAD if blocked else _traffic_color(road["multiplier"])
        seg_x, seg_y = segments[(color, blocked)]
        seg_x.extend([u[0] + ox, v[0] + ox, None])
        seg_y.extend([u[1] + oy, v[1] + oy, None])
        k = .62 if directed else .5
        caption = (f'<b>{escape(road["id"])}</b> · {"Closed" if blocked else "Open"}<br>'
                   f'{escape(road["u"])} {"→" if directed else "↔"} {escape(road["v"])}<br>'
                   f'{road["km"]:.2f} km · {road["base"] * road["multiplier"]:.2f} min'
                   f'<br>Traffic ×{road["multiplier"]:.2f}')
        markers[(color, blocked)].append((u[0]+dx*k+ox, u[1]+dy*k+oy, caption, degrees(atan2(dx, dy))))
    for (color, blocked), (xs, ys) in segments.items():
        fig.add_scatter(x=xs, y=ys, mode="lines",
                        line=dict(color=color, width=_road_width(color, directed), dash="dash" if blocked else "solid"),
                        hoverinfo="skip")
    for (color, blocked), group in markers.items():
        xs, ys, labels, angles = zip(*group)
        fig.add_scatter(x=xs, y=ys, mode="markers", text=labels,
                        marker=dict(symbol="x" if blocked else "triangle-up" if directed else "circle",
                                    size=11 if blocked else 6 if directed else 13,
                                    angle=angles if directed and not blocked else 0,
                                    color=color if directed or blocked else "rgba(0,0,0,0.01)"),
                        hovertemplate="%{text}<extra></extra>")


def _add_routes(fig, vans, points, focus=None):
    for index, van in enumerate(vans):
        if focus == "none" or (focus not in (None, "all") and van["id"] != focus):
            continue
        xs, ys = [], []
        # A fixed offset per van keeps common roads visible in both directions.
        offset = (index - (len(vans) - 1) / 2) * 0.48
        for a, b in zip(van["route"], van["route"][1:]):
            if a == b:
                continue
            u, v = points[a], points[b]
            dx, dy = v[0] - u[0], v[1] - u[1]
            norm = hypot(dx, dy) or 1
            sign = 1 if a < b else -1
            ox, oy = -dy / norm * offset * sign, dx / norm * offset * sign
            xs.extend((u[0] + ox, v[0] + ox, None))
            ys.extend((u[1] + oy, v[1] + oy, None))
        fig.add_scatter(x=xs, y=ys, mode="lines", name=van["id"],
                        line=dict(color=van_color(index), width=3.6, dash="dot" if van["changed"] else "solid"),
                        hoverinfo="skip")


def _add_zones(fig, zones, points):
    stations = [zone for zone in zones if zone.get("kind", "").lower() != "junction"]
    junctions = [zone for zone in zones if zone.get("kind", "").lower() == "junction"]
    if junctions:
        fig.add_scatter(x=[points[z["id"]][0] for z in junctions], y=[points[z["id"]][1] for z in junctions],
                        text=[escape(z["id"]) for z in junctions], mode="markers",
                        marker=dict(symbol="diamond", size=8, color="#a6aab0"),
                        hovertemplate="Junction %{text}<extra></extra>")
    colors, hover = [], []
    dense = len(stations) > 24
    for z in stations:
        delta = z["current"] - z["target"]
        colors.append(SURPLUS if delta > 0 else DEFICIT if delta < 0 else BALANCED)
        hover.append(f'<b>{escape(z["name"])}</b> · {escape(z["id"])}<br>'
                     f'{escape(z["kind"])}<br>{z["current"]} scooters · '
                     f'Target {z["target"]}<br>Balance {delta:+d}')
    fig.add_scatter(x=[points[z["id"]][0] for z in stations], y=[points[z["id"]][1] for z in stations],
                    mode="markers+text", text=[z["current"] for z in stations], customdata=hover,
                    textposition="middle center", textfont=dict(size=10 if dense else 12, color=MAP_BG),
                    marker=dict(size=21 if dense else 29, color=colors, line=dict(width=2, color=MAP_BG)),
                    hovertemplate="%{customdata}<extra></extra>")
    if not dense:
        for z in stations:
            x, y = points[z["id"]]
            delta = z["current"] - z["target"]
            label = escape(z.get("station_id") or z["name"])
            fig.add_annotation(x=x, y=y, yshift=-21 if y > 45 else 20,
                               xanchor="center", text=f'{label} <b>{delta:+d}</b>',
                               font=dict(size=11, color=MAP_TEXT), bgcolor=MAP_BG,
                               borderpad=1, showarrow=False)


def _add_vans(fig, vans, points, focus=None):
    at_node = {}
    for index, van in enumerate(vans):
        edge = van["edge"]
        if edge:
            x0, y0 = points[edge["u"]]
            x1, y1 = points[edge["v"]]
            x, y = x0 + (x1 - x0) * edge["progress"], y0 + (y1 - y0) * edge["progress"]
        else:
            x, y = points[van["position"]]
        near_node = not edge or edge["progress"] < .06 or edge["progress"] > .94
        if near_node:
            key = (round(x), round(y))
            offset = at_node.get(key, 0)
            at_node[key] = offset + 1
            x += (3.8 + 3.2 * offset) * (1 if x < 82 else -1)
        dimmed = focus not in (None, "all", "none") and van["id"] != focus
        fig.add_scatter(x=[x], y=[y], mode="markers+text", text=[van["id"]], opacity=.35 if dimmed else 1,
                        textposition="middle center", textfont=dict(size=10, color="#141418"),
                        marker=dict(size=23, symbol="square", color=van_color(index),
                                    line=dict(color=MAP_BG, width=1.5)),
                        hovertemplate=(f'<b>{escape(van["id"])}</b> · {escape(van["status"])}<br>'
                                       f'Load {van["load"]}/{CAPACITY} · {van["distance"]:.2f} km<extra></extra>'))


def city_map(state, focus=None):
    """focus: None or "all" draws every remaining route, "none" hides them, a van ID shows one."""
    fig = go.Figure()
    points = _xy(state["zones"])
    _add_roads(fig, state["roads"], points, state.get("directed", False))
    _add_routes(fig, state["vans"], points, focus)
    _add_zones(fig, state["zones"], points)
    _add_vans(fig, state["vans"], points, focus)
    axis = dict(showgrid=True, gridcolor="#213c4d", zeroline=False, showticklabels=False,
                showline=False, ticks="", fixedrange=False)
    fig.update_layout(height=430, margin=dict(l=8, r=8, t=10, b=8), dragmode="pan",
                      paper_bgcolor=MAP_BG, plot_bgcolor=MAP_BG, showlegend=False,
                      font=dict(family=CHART_FONT, color=MAP_TEXT),
                      xaxis=dict(**axis, range=[-1, 101], dtick=10),
                      yaxis=dict(**axis, range=[0, 60], dtick=10),
                      hoverlabel=dict(bgcolor="#1e4053", font_color=MAP_TEXT),
                      uirevision=tuple(points))
    return fig


def fleet_chart(rows, recommended, metric="time"):
    """Independent fleet trials, with explicit incomplete outcomes and deadline."""
    if metric not in ("time", "distance"):
        raise ValueError("Fleet chart metric must be time or distance")
    labels = [str(row["vans"]) for row in rows]
    completed = [row["makespan"] is not None and row["remaining_imbalance"] == 0 for row in rows]
    values = ([row["makespan"] if done else None for row, done in zip(rows, completed)]
              if metric == "time" else [row["total_distance"] for row in rows])
    outcomes = ["Incomplete" if not done else "On time" if row["deadline_met"] else "Late"
                for row, done in zip(rows, completed)]
    colors = ["#176d61" if row["vans"] == recommended else
              "#8c3146" if not done else "#975a26" if not row["deadline_met"] else "#95aeba"
              for row, done in zip(rows, completed)]
    text = [(f'{value:.1f} {"min" if metric == "time" else "km"}' if value is not None else "Incomplete")
            + (" · incomplete" if metric == "distance" and not done else "")
            for value, done in zip(values, completed)]
    unit = "min" if metric == "time" else "km"
    fig = go.Figure(go.Bar(
        x=labels, y=values, width=.48, marker_color=colors, text=text,
        customdata=outcomes,
        textposition="outside", cliponaxis=False,
        hovertemplate="%{x} vans<br>%{y:.2f} " + unit + "<br>%{customdata}<extra></extra>"))
    deadline = rows[0].get("deadline", 0) if rows else 0
    ymax = max([v for v in values if v is not None] + [1])
    if metric == "time" and deadline > 0:
        ymax = max(ymax, deadline)
        fig.add_hline(
            y=deadline, line_color="#975a26", line_dash="dash",
            annotation_text=f"{deadline:g} min deadline", annotation_position="top right",
        )
        for label, done in zip(labels, completed):
            if not done:
                fig.add_annotation(x=label, y=ymax * .03, text="Incomplete", showarrow=False,
                                   font=dict(color="#8c3146", size=11))
    fig.update_layout(height=300, margin=dict(t=24, r=14, b=38, l=48),
                      paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
                      xaxis=dict(title="Vans", type="category", fixedrange=True),
                      yaxis=dict(title="Minutes" if metric == "time" else "Kilometres", gridcolor="#dce6ea",
                                 range=[0, ymax * 1.18], fixedrange=True),
                      font=dict(family=CHART_FONT, color="#142d3b"))
    return fig
