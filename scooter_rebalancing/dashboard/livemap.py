"""Animated road map drawn on a canvas in the browser.

Streamlit reruns the dashboard a few times per second. If the map's HTML stays the same
between reruns, the browser keeps the iframe and its animation running, so the HTML is
built once per playback segment and cached in the session.
"""
import json
import time
from pathlib import Path

import streamlit.components.v1 as components

from ..animation import scene

MAP_HEIGHT = 480
_map_component = components.declare_component("dispatch_map", path=Path(__file__).with_name("map_component"))


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def map_html(data):
    return TEMPLATE.replace("__SCENE__", _json(data)).replace("__HEIGHT__", str(MAP_HEIGHT))


def build(engine, start=None, end=None, rate=0.0, focus="all", server_clock=False, run_id=None):
    wall = time.time() * 1000 if server_clock else None
    data = scene(engine, start=start, end=end, rate=rate, focus=focus, wall_ms=wall)
    data["run_id"] = run_id
    return map_html(data)


def render(html, run_id, on_change):
    return _map_component(html=html, run_id=run_id, height=MAP_HEIGHT,
                          key="dispatch_map", default=None, on_change=on_change)


TEMPLATE = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  html, body { margin: 0; padding: 0; background: #122a3a; overflow: hidden; }
  canvas { display: block; width: 100%; height: __HEIGHT__px; cursor: default; }
  #tip { position: absolute; pointer-events: none; display: none; max-width: 260px;
         background: rgba(15, 35, 48, .96); color: #e3eef4; border: 1px solid #2f5163;
         border-radius: 8px; padding: 7px 9px; font: 12px/1.45 "Segoe UI", "Avenir Next", sans-serif;
         box-shadow: 0 6px 18px rgba(0,0,0,.35); }
  #tip b { color: #ffffff; }
</style></head>
<body>
<canvas id="map" role="img" aria-label="Road network. Click a road to close or reopen it. The road selector below offers the same controls."></canvas>
<div id="tip"></div>
<script>
"use strict";
const S = __SCENE__;
const canvas = document.getElementById("map");
const ctx = canvas.getContext("2d");
const tip = document.getElementById("tip");
const BG = "#122a3a", TEXT = "#e3eef4", MUTED = "#8fa9b8";
const SURPLUS = "#89d6a8", DEFICIT = "#f3a5ab", BALANCED = "#c3d2dc", CLOSED = "#ff6b7a";
const NODES = {}; S.nodes.forEach(n => NODES[n.id] = n);
const stations = S.nodes.filter(n => n.station);
const dense = stations.length > 24;
const loadedAt = performance.now();
let W = 0, H = 0, view = null, lastT = null, effects = [], mouse = null, pendingRoad = null;
let clickSequence = 0;

// Reverse roads share a pair of lanes; remember which pairs have both directions.
const pairs = new Set(S.roads.map(r => r.u + "|" + r.v));
const twoWay = r => S.directed && pairs.has(r.v + "|" + r.u);

function resize() {
  const dpr = window.devicePixelRatio || 1;
  W = canvas.clientWidth; H = canvas.clientHeight;
  canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const xs = S.nodes.map(n => n.x), ys = S.nodes.map(n => n.y);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const padX = 46, padTop = 54, padBottom = 40;
  const spanX = Math.max(maxX - minX, 1e-6), spanY = Math.max(maxY - minY, 1e-6);
  // A schematic map: stretch each axis to fill the panel, but limit the distortion.
  let sx = (W - 2 * padX) / spanX, sy = (H - padTop - padBottom) / spanY;
  const limit = 2.4;
  if (sx > sy * limit) sx = sy * limit; else if (sy > sx * limit) sy = sx * limit;
  const offX = (W - spanX * sx) / 2, offY = padTop + ((H - padTop - padBottom) - spanY * sy) / 2;
  view = { p: n => ({ x: offX + (n.x - minX) * sx, y: offY + (maxY - n.y) * sy }) };
  const spacing = Math.min(...S.roads.map(r => dist(view.p(NODES[r.u]), view.p(NODES[r.v]))).filter(d => d > 0), 120);
  view.r = Math.max(8, Math.min(17, spacing * 0.19));
}
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

// ---------- time ----------
function simTime() {
  if (S.end !== null && S.end <= S.start) return S.start;
  const origin = S.wall_ms !== null ? (Date.now() - S.wall_ms) / 1000 : (performance.now() - loadedAt) / 1000;
  let t = S.start + Math.max(0, origin) * S.rate;
  const stop = S.end === null ? S.finish : S.end;
  return Math.min(t, Math.max(stop, S.start));
}
function clockLabel(t) {
  const m = Math.floor(((S.clock_origin + t) % 1440 + 1440) % 1440);
  return String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
}

// ---------- state at time t ----------
function blockedAt(t) {
  const set = new Set(S.roads.filter(r => r.blocked).map(r => r.id));
  S.road_events.forEach(e => { if (e.t <= t + 1e-9) { e.blocked ? set.add(e.road) : set.delete(e.road); } });
  return set;
}
function stockAt(t) {
  const stock = {}; S.nodes.forEach(n => stock[n.id] = n.stock);
  S.vans.forEach(v => v.stops.forEach(s => { if (s.t <= t + 1e-9) stock[s.node] -= s.delta; }));
  return stock;
}
function vanState(v, t) {
  let pos = view.p(NODES[v.node]), seg = null, angle = null, moving = false, load = v.load;
  for (const s of v.stops) if (s.t <= t + 1e-9) load = s.load;
  for (const s of v.segments) {
    if (t < s.t0) break;
    const a = view.p(NODES[s.u]), b = view.p(NODES[s.v]);
    angle = Math.atan2(b.y - a.y, b.x - a.x);
    if (t < s.t1) {
      const k = (t - s.t0) / Math.max(s.t1 - s.t0, 1e-9);
      pos = { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k }; seg = s; moving = true; break;
    }
    pos = b;
  }
  return { pos, seg, angle, moving, load };
}

// ---------- drawing helpers ----------
function lane(a, b, shift) {
  const dx = b.x - a.x, dy = b.y - a.y, L = Math.hypot(dx, dy) || 1;
  return [{ x: a.x - dy / L * shift, y: a.y + dx / L * shift }, { x: b.x - dy / L * shift, y: b.y + dx / L * shift }];
}
function trafficColor(m) { return m >= 1.65 ? "#7f9aab" : m >= 1.25 ? "#5b778a" : "#3f5a6b"; }
function roundRect(x, y, w, h, r) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
}
function vanVisible(v) { return S.focus === "all" || S.focus === "none" || S.focus === v.id; }
function routeVisible(v) { return S.focus === "all" || S.focus === v.id; }

function drawGrid() {
  ctx.fillStyle = BG; ctx.fillRect(0, 0, W, H);
  ctx.strokeStyle = "rgba(120,160,185,0.07)"; ctx.lineWidth = 1;
  for (let x = 0; x < W; x += 40) { ctx.beginPath(); ctx.moveTo(x + .5, 0); ctx.lineTo(x + .5, H); ctx.stroke(); }
  for (let y = 0; y < H; y += 40) { ctx.beginPath(); ctx.moveTo(0, y + .5); ctx.lineTo(W, y + .5); ctx.stroke(); }
}
function drawRoads(blocked, now) {
  const pulse = 0.6 + 0.4 * Math.sin(now / 280);
  const hovered = mouse ? roadAt(mouse) : null;
  S.roads.forEach(r => {
    const a = view.p(NODES[r.u]), b = view.p(NODES[r.v]);
    const [p, q] = twoWay(r) ? lane(a, b, 2.6) : [a, b];
    const closed = blocked.has(r.id);
    if ((hovered && hovered.id === r.id) || pendingRoad === r.id) {
      ctx.save(); ctx.strokeStyle = pendingRoad === r.id ? "#f5b54a" : "#e3eef4";
      ctx.globalAlpha = 0.3; ctx.lineWidth = 12; ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke(); ctx.restore();
    }
    ctx.save();
    if (closed) {
      ctx.strokeStyle = CLOSED; ctx.lineWidth = 3; ctx.setLineDash([7, 5]);
      ctx.shadowColor = CLOSED; ctx.shadowBlur = 8 * pulse; ctx.globalAlpha = 0.75 + 0.25 * pulse;
    } else {
      ctx.strokeStyle = trafficColor(r.traffic); ctx.lineWidth = r.traffic >= 1.65 ? 3 : 2.2;
    }
    ctx.lineCap = "round"; ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke();
    ctx.restore();
    if (S.directed && !closed && dist(p, q) > 40) {
      // Small chevron shows the direction of travel on each lane.
      const m = { x: p.x + (q.x - p.x) * 0.62, y: p.y + (q.y - p.y) * 0.62 }, ang = Math.atan2(q.y - p.y, q.x - p.x);
      ctx.save(); ctx.translate(m.x, m.y); ctx.rotate(ang); ctx.fillStyle = trafficColor(r.traffic);
      ctx.beginPath(); ctx.moveTo(4, 0); ctx.lineTo(-3, -3); ctx.lineTo(-3, 3); ctx.closePath(); ctx.fill(); ctx.restore();
    }
    if (closed) {
      const m = { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 };
      ctx.save(); ctx.fillStyle = BG; ctx.strokeStyle = CLOSED; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(m.x, m.y, 8, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(m.x - 3.5, m.y - 3.5); ctx.lineTo(m.x + 3.5, m.y + 3.5);
      ctx.moveTo(m.x + 3.5, m.y - 3.5); ctx.lineTo(m.x - 3.5, m.y + 3.5); ctx.stroke(); ctx.restore();
    }
  });
}
function vanShift(i) { return (i - (S.vans.length - 1) / 2) * 3.2; }
function drawRoutes(t, states) {
  S.vans.forEach((v, i) => {
    if (!routeVisible(v)) return;
    const st = states[i], shift = vanShift(i);
    // Remaining path: what is still ahead of the van, including the rest of the current road.
    ctx.save(); ctx.strokeStyle = v.color; ctx.lineWidth = 3.2; ctx.globalAlpha = 0.55;
    ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.setLineDash([]);
    ctx.beginPath();
    v.segments.forEach(s => {
      if (s.t1 <= t) return;
      let a = view.p(NODES[s.u]); const b = view.p(NODES[s.v]);
      if (s === st.seg) a = st.pos;
      const [p, q] = lane(a, b, shift);
      ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y);
    });
    ctx.stroke(); ctx.restore();
    // Recent trail: the last few minutes already driven, fading out.
    ctx.save(); ctx.strokeStyle = v.color; ctx.lineCap = "round";
    v.segments.forEach(s => {
      if (s.t0 > t || s.t1 < t - 12) return;
      const a = view.p(NODES[s.u]); let b = view.p(NODES[s.v]);
      if (s === st.seg) b = st.pos;
      const age = Math.max(0, t - Math.min(s.t1, t));
      ctx.globalAlpha = Math.max(0.12, 0.9 - age / 12); ctx.lineWidth = 4.5;
      const [p, q] = lane(a, b, shift);
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke();
    });
    ctx.restore();
    // Next stop of the van: a dashed ring in its colour.
    const next = v.stops.find(s => s.t > t + 1e-9);
    if (next) {
      const p = view.p(NODES[next.node]);
      ctx.save(); ctx.strokeStyle = v.color; ctx.lineWidth = 2; ctx.setLineDash([4, 3]);
      ctx.lineDashOffset = -performance.now() / 60;
      ctx.beginPath(); ctx.arc(p.x, p.y, view.r + 6 + i * 2.5, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
    }
  });
}
function drawStations(stock) {
  S.nodes.forEach(n => {
    const p = view.p(n);
    if (!n.station) {
      ctx.fillStyle = "#6f8796"; ctx.beginPath(); ctx.arc(p.x, p.y, 3, 0, Math.PI * 2); ctx.fill(); return;
    }
    const delta = stock[n.id] - n.target, r = view.r;
    const fill = delta > 0 ? SURPLUS : delta < 0 ? DEFICIT : BALANCED;
    ctx.save(); ctx.shadowColor = "rgba(0,0,0,.45)"; ctx.shadowBlur = 6;
    ctx.fillStyle = fill; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, Math.PI * 2); ctx.fill(); ctx.restore();
    // Outer arc: share of the target currently in stock.
    if (n.target > 0) {
      const share = Math.min(stock[n.id] / n.target, 1);
      ctx.save(); ctx.strokeStyle = "rgba(227,238,244,.75)"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(p.x, p.y, r + 3, -Math.PI / 2, -Math.PI / 2 + share * Math.PI * 2); ctx.stroke(); ctx.restore();
    }
    ctx.fillStyle = BG; ctx.font = `700 ${dense ? 9 : 11}px "Segoe UI", sans-serif`;
    ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(stock[n.id], p.x, p.y + .5);
    if (!dense) {
      const text = n.label + "  " + (delta > 0 ? "+" : "") + delta;
      ctx.font = `600 11px "Segoe UI", sans-serif`;
      const w = ctx.measureText(text).width + 8, y = p.y + r + 13;
      ctx.fillStyle = "rgba(18,42,58,.85)"; roundRect(p.x - w / 2, y - 8, w, 16, 4); ctx.fill();
      ctx.fillStyle = delta === 0 ? MUTED : TEXT; ctx.fillText(text, p.x, y);
    }
  });
}
function drawVans(states) {
  const order = S.vans.map((v, i) => i).sort((a, b) => states[a].moving - states[b].moving);
  const parked = {};
  order.forEach(i => {
    const v = S.vans[i], st = states[i];
    let { x, y } = st.pos;
    if (!st.moving) {
      // Spread vans that wait on the same node so each label stays readable.
      const key = Math.round(x) + "," + Math.round(y), k = parked[key] || 0; parked[key] = k + 1;
      x += view.r + 15 + k * 30; y -= view.r + 6;
    } else {
      const [p] = lane(st.pos, st.pos, 0); x = p.x; y = p.y;
    }
    const dim = S.focus !== "all" && S.focus !== "none" && S.focus !== v.id;
    ctx.save(); ctx.globalAlpha = dim ? 0.35 : 1;
    if (st.moving) { ctx.shadowColor = v.color; ctx.shadowBlur = 14; }
    const w = 28, h = 17;
    ctx.fillStyle = v.color; roundRect(x - w / 2, y - h / 2, w, h, 4); ctx.fill();
    ctx.shadowBlur = 0;
    if (st.moving && st.angle !== null) {
      // Direction nose in front of the van.
      ctx.save(); ctx.translate(x, y); ctx.rotate(st.angle); ctx.fillStyle = v.color;
      ctx.beginPath(); ctx.moveTo(w / 2 + 7, 0); ctx.lineTo(w / 2 + 1, -4.5); ctx.lineTo(w / 2 + 1, 4.5); ctx.closePath(); ctx.fill();
      ctx.restore();
    }
    ctx.fillStyle = "#10202b"; ctx.font = `800 10px "Segoe UI", sans-serif`;
    ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(v.id, x, y + .5);
    // Load gauge: ten cells, one per seat in the van.
    const cw = 2.6, gap = 0.6, gx = x - (10 * cw + 9 * gap) / 2, gy = y + h / 2 + 3;
    for (let c = 0; c < 10; c++) {
      ctx.fillStyle = c < st.load ? v.color : "rgba(227,238,244,.18)";
      ctx.fillRect(gx + c * (cw + gap), gy, cw, 4);
    }
    ctx.restore();
    st.screen = { x, y };
  });
}
function spawnEffects(prev, t) {
  if (prev === null || t <= prev) return;
  const born = performance.now();
  S.vans.forEach(v => v.stops.forEach(s => {
    if (s.t > prev + 1e-9 && s.t <= t + 1e-9)
      effects.push({ kind: "stop", node: s.node, text: (s.delta > 0 ? "+" : "−") + Math.abs(s.delta), color: v.color, born });
  }));
  const shown = new Set();
  S.road_events.forEach(e => {
    if (e.t > prev + 1e-9 && e.t <= t + 1e-9) {
      const r = S.roads.find(x => x.id === e.road); if (!r) return;
      // Both directions of a road close together; announce the street once.
      const key = [r.u, r.v].sort().join("|") + e.blocked;
      if (shown.has(key)) return; shown.add(key);
      const label = S.directed ? NODES[r.u].label + " ↔ " + NODES[r.v].label : r.id;
      effects.push({ kind: e.blocked ? "closed" : "opened", road: r, label, born });
    }
  });
  S.reroutes.forEach(e => {
    if (e.t > prev + 1e-9 && e.t <= t + 1e-9)
      effects.push({ kind: "reroute", node: e.node, color: (S.vans.find(v => v.id === e.van) || {}).color || "#f5b54a", born });
  });
}
function drawEffects() {
  const now = performance.now();
  effects = effects.filter(e => now - e.born < (e.kind === "reroute" ? 2600 : 1500));
  effects.forEach(e => {
    const k = (now - e.born) / (e.kind === "reroute" ? 2600 : 1500);
    ctx.save();
    if (e.kind === "stop") {
      const p = view.p(NODES[e.node]);
      ctx.strokeStyle = e.color; ctx.lineWidth = 3 * (1 - k); ctx.globalAlpha = 1 - k;
      ctx.beginPath(); ctx.arc(p.x, p.y, view.r + 4 + 22 * k, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = e.color; ctx.font = `800 14px "Segoe UI", sans-serif`; ctx.textAlign = "center";
      ctx.fillText(e.text, p.x, p.y - view.r - 10 - 18 * k);
    } else if (e.kind === "reroute") {
      const p = view.p(NODES[e.node]);
      ctx.globalAlpha = 1 - k * k; ctx.strokeStyle = "#f5b54a"; ctx.lineWidth = 2; ctx.setLineDash([4, 3]);
      ctx.beginPath(); ctx.arc(p.x, p.y, view.r + 10, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = "#f5b54a"; ctx.font = `800 15px "Segoe UI", sans-serif`; ctx.textAlign = "center";
      ctx.fillText("⟳ replan", p.x, p.y - view.r - 16);
    } else {
      const a = view.p(NODES[e.road.u]), b = view.p(NODES[e.road.v]), m = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      const color = e.kind === "closed" ? CLOSED : SURPLUS;
      ctx.globalAlpha = 1 - k; ctx.strokeStyle = color; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(m.x, m.y, 10 + 30 * k, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = color; ctx.font = `800 12px "Segoe UI", sans-serif`; ctx.textAlign = "center";
      ctx.fillText(e.label + (e.kind === "closed" ? " closed" : " reopened"), m.x, m.y - 16 - 10 * k);
    }
    ctx.restore();
  });
}
function drawHud(t, stock) {
  const deficit = S.nodes.reduce((sum, n) => sum + Math.max(0, n.target - stock[n.id]), 0);
  const playing = S.rate > 0 && (S.end === null ? t < S.finish - 1e-9 : t < S.end - 1e-9);
  const parts = [[clockLabel(t), "700 15px"], ["+" + t.toFixed(1) + " min", "500 12px"],
                 [deficit ? deficit + " scooters missing" : "balanced", "600 12px"]];
  if (playing && S.end === null) parts.push(["▶ " + S.rate + " min/s", "600 12px"]);
  ctx.save(); let x = 12;
  ctx.textBaseline = "middle"; ctx.textAlign = "left";
  const widths = parts.map(([s, f]) => { ctx.font = f + ' "Segoe UI", sans-serif'; return ctx.measureText(s).width; });
  const total = widths.reduce((a, b) => a + b, 0) + 18 * parts.length + 6;
  ctx.fillStyle = "rgba(10,28,40,.82)"; roundRect(8, 8, total, 30, 8); ctx.fill();
  parts.forEach(([s, f], i) => {
    ctx.font = f + ' "Segoe UI", sans-serif';
    ctx.fillStyle = i === 2 ? (deficit ? DEFICIT : SURPLUS) : i === 0 ? "#ffffff" : MUTED;
    ctx.fillText(s, x + 6, 23); x += widths[i] + 18;
  });
  // Progress along the remaining run.
  const span = Math.max(S.finish - S.now, 1e-6), share = Math.min(Math.max((t - S.now) / span, 0), 1);
  ctx.fillStyle = "rgba(227,238,244,.12)"; ctx.fillRect(0, H - 3, W, 3);
  ctx.fillStyle = "#4fb8a6"; ctx.fillRect(0, H - 3, W * (S.finish > S.now ? share : 1), 3);
  ctx.restore();
}

// ---------- hover ----------
function roadAt(point) {
  if (!view || S.nodes.some(n => dist(view.p(n), point) <= (n.station ? view.r + 3 : 5))) return null;
  let best = null, bestD = 8;
  S.roads.forEach(r => {
    const a = view.p(NODES[r.u]), b = view.p(NODES[r.v]);
    const [p, q] = twoWay(r) ? lane(a, b, 2.6) : [a, b];
    const dx = q.x - p.x, dy = q.y - p.y, length2 = dx * dx + dy * dy || 1;
    const k = Math.max(0, Math.min(1, ((point.x - p.x) * dx + (point.y - p.y) * dy) / length2));
    const d = Math.hypot(point.x - p.x - k * dx, point.y - p.y - k * dy);
    if (d < bestD) { bestD = d; best = r; }
  });
  return best;
}
canvas.addEventListener("mousemove", e => { const b = canvas.getBoundingClientRect(); mouse = { x: e.clientX - b.left, y: e.clientY - b.top }; });
canvas.addEventListener("mouseleave", () => { mouse = null; tip.style.display = "none"; });
canvas.addEventListener("click", e => {
  if (pendingRoad) return;
  const box = canvas.getBoundingClientRect();
  const road = roadAt({ x: e.clientX - box.left, y: e.clientY - box.top });
  if (!road) return;
  pendingRoad = road.id;
  window.parent.postMessage({ type: "scooter:road", run_id: S.run_id, road: road.id,
    blocked: !blockedAt(simTime()).has(road.id),
    event_id: Date.now() + "-" + Math.random() + "-" + (++clickSequence) }, "*");
});
window.addEventListener("message", e => {
  if (e.source === window.parent && e.data && e.data.type === "scooter:ack") pendingRoad = null;
});
function hover(t, stock, states, blocked) {
  canvas.style.cursor = pendingRoad ? "wait" : mouse && roadAt(mouse) ? "pointer" : "default";
  if (!mouse) return;
  let html = null;
  S.vans.forEach((v, i) => {
    const s = states[i].screen; if (!html && s && Math.abs(mouse.x - s.x) < 16 && Math.abs(mouse.y - s.y) < 12) {
      const next = v.stops.find(x => x.t > t + 1e-9);
      html = `<b>${v.id}</b> · ${states[i].moving ? "driving" : "waiting"}<br>Load ${states[i].load}/10` +
             (next ? `<br>Next: ${next.delta > 0 ? "pick up" : "drop"} ${Math.abs(next.delta)} at ${NODES[next.node].label} (+${next.t.toFixed(1)} min)` : "<br>No more stops");
    }
  });
  if (!html) S.nodes.forEach(n => {
    if (html || dist(view.p(n), mouse) > view.r + 3) return;
    html = n.station ? `<b>${n.label}</b> · ${n.kind}<br>${n.name}<br>${stock[n.id]} scooters · target ${n.target}<br>Balance ${stock[n.id] - n.target > 0 ? "+" : ""}${stock[n.id] - n.target}`
                     : `<b>${n.id}</b> · junction`;
  });
  if (!html) {
    const best = roadAt(mouse);
    if (best) html = `<b>${best.id}</b> · ${blocked.has(best.id) ? "closed" : "open"}<br>${NODES[best.u].label} ${S.directed ? "→" : "↔"} ${NODES[best.v].label}<br>${best.km.toFixed(2)} km · ${best.minutes.toFixed(2)} min · traffic ×${best.traffic.toFixed(2)}<br><b>${pendingRoad ? "Updating road…" : blocked.has(best.id) ? "Click to reopen" : "Click to close"}</b>`;
  }
  if (!html) { tip.style.display = "none"; return; }
  tip.innerHTML = html; tip.style.display = "block";
  const x = Math.min(mouse.x + 14, W - tip.offsetWidth - 6), y = mouse.y + 16 + tip.offsetHeight > H ? mouse.y - tip.offsetHeight - 10 : mouse.y + 16;
  tip.style.left = x + "px"; tip.style.top = y + "px";
}

// ---------- loop ----------
function frame() {
  const t = simTime(), now = performance.now();
  spawnEffects(lastT, t); lastT = t;
  const blocked = blockedAt(t), stock = stockAt(t), states = S.vans.map(v => vanState(v, t));
  drawGrid(); drawRoads(blocked, now); drawRoutes(t, states); drawStations(stock); drawEffects(); drawVans(states);
  drawHud(t, stock); hover(t, stock, states, blocked);
  requestAnimationFrame(frame);
}
window.addEventListener("resize", resize);
resize(); lastT = S.start; requestAnimationFrame(frame);
</script></body></html>
"""
