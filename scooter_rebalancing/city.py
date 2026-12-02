"""Seeded weekday demand, a small urban road network, and the JSON interchange format."""
from __future__ import annotations

import math
import random
from copy import deepcopy
from itertools import combinations

import networkx as nx

PERIODS = {"Morning": 180, "Daytime": 420, "Evening": 300, "Night": 540}
SCENARIOS = (
    "Easy", "Medium", "Hard", "Road closure", "Multiple closures", "Heavy traffic",
    "Extreme imbalance", "Already balanced", "Unreachable", "Short deadline",
)
KINDS = (
    "Residential", "University", "Transport hub", "Metro station",
    "Business center", "Shopping mall", "Park", "Entertainment",
)
# Targets estimate pickup demand. The night profile sets stock for the next morning.
DEMAND = {
    "Morning": (9, 3, 5, 5, 3, 2, 1, 1),
    "Daytime": (3, 4, 5, 4, 8, 8, 7, 4),
    "Evening": (3, 6, 8, 9, 8, 5, 5, 6),
    "Night": (10, 3, 4, 4, 3, 2, 2, 2),
}
# Typical stock after rider trips, before the next dispatch.
STOCK = {
    "Morning": (2, 8, 8, 7, 8, 3, 2, 2),
    "Daytime": (7, 5, 3, 7, 3, 3, 2, 2),
    "Evening": (9, 3, 3, 2, 3, 6, 6, 8),
    "Night": (4, 3, 5, 4, 5, 5, 5, 7),
}
PLACES = (
    ("West End", 0), ("North Campus", 1), ("Union Station", 2),
    ("East Metro", 3), ("Civic Square", 4), ("Market Hall", 5),
    ("River Park", 6), ("Theatre Row", 7), ("Oak Gardens", 0),
    ("Tech Quarter", 4), ("Southbank", 0), ("Canal Walk", 6),
    ("Science Hall", 1), ("Old Port", 7), ("South Metro", 3),
)
SIX_COORDS = ((0, 1.5), (1.45, 1.9), (3.3, 1.9), (4.8, 1.2), (2.5, 0), (0, 0))
SIX_ROADS = (
    (0, 1, 1.8, 4.1), (1, 2, 1.6, 3.8), (2, 3, 1.5, 3.6), (1, 4, 2.6, 6.3),
    (4, 3, 2.4, 5.9), (0, 5, 2.2, 5.3), (5, 4, 3.2, 7.7),
)


def _split(total, weights):
    """Largest-remainder apportionment, breaking exact ties by zone order."""
    scale = total / sum(weights)
    raw = [weight * scale for weight in weights]
    counts = [math.floor(x) for x in raw]
    order = sorted(range(len(raw)), key=lambda i: raw[i] - counts[i], reverse=True)
    for i in order[:total - sum(counts)]:
        counts[i] += 1
    return counts


def _weights(zones, profile):
    average = sum(profile) / len(profile)
    return [(profile[KINDS.index(z["kind"])] if z["kind"] in KINDS else average)
            * z.get("size", 1.0) for z in zones]


def _traffic(period, index, heavy=False):
    # Different road classes react differently to the time of day.
    profile = {
        "Morning": (1.35, 1.45, 1.30, 1.40, 1.22),
        "Daytime": (1.18, 1.35, 1.55, 1.12, 1.42),
        "Evening": (1.54, 1.27, 1.60, 1.45, 1.35),
        "Night": (1.00, 1.08, 1.04, 1.10, 1.02),
    }
    return round(profile[period][index % 5] * (2.8 if heavy else 1), 3)


def _layout(n, rng):
    if n == 6:
        return SIX_COORDS, SIX_ROADS
    # Staggered street grid, side streets, and alternating diagonals.
    width = 5
    coords = [(1.55 * (i % width) + .28 * ((i // width) % 2) + rng.uniform(-.12, .12),
               1.45 * (i // width) + rng.uniform(-.12, .12)) for i in range(n)]
    links = []
    for a, b in combinations(range(n), 2):
        row, col = divmod(a, width)
        r2, c2 = divmod(b, width)
        if abs(row - r2) + abs(col - c2) == 1 or (r2 == row + 1 and c2 == col + 1 and col % 2 == 0):
            km = round(math.dist(coords[a], coords[b]) * rng.uniform(1.02, 1.23), 2)
            links.append((a, b, km, round(km * rng.uniform(1.65, 2.8), 3)))
    return coords, links


def _start_pool(zones):
    ids = [z["id"] for z in zones]
    indices = [0, len(ids)-1, len(ids)//2, len(ids)//3, 2*len(ids)//3]
    return [ids[i] for i in indices]


def resize_fleet(scenario, n):
    """Keep supplied starts and add the same deterministic starts for every fleet trial."""
    if type(n) is not int or not 2 <= n <= 5:
        raise ValueError("Fleet size must be an integer from 2 to 5.")
    result = deepcopy(scenario)
    existing = list(result["starts"])
    pool = _start_pool(result["zones"])
    additional = [node for node in dict.fromkeys(pool) if node not in existing]
    result["starts"] = (existing + additional + pool)[:n]
    if "truck_ids" in result:
        original = list(result["truck_ids"])
        extra_ids = [f"extra-{i}" for i in range(1, n+len(original)+1) if f"extra-{i}" not in original]
        result["truck_ids"] = (original + extra_ids)[:n]
    return result


def apply_period(scenario, period):
    """Return fresh period-specific targets and traffic; preserve stock, events and closures."""
    if period not in PERIODS:
        raise ValueError("Unknown time period.")
    s = deepcopy(scenario)
    s["period"], s["deadline"] = period, PERIODS[period]
    if s.get("source") == "benchmarks_v2":
        # A v2 case supplies one target distribution and four road-time tables.
        # Other periods' official targets live in other case files.
        for road in s["roads"]:
            road["multiplier"] = road["travel_minutes"][period.lower()] / road["base"]
        return s
    zones = s["zones"]
    rounded = _split(sum(z["target"] for z in zones), _weights(zones, DEMAND[period]))
    for z, count in zip(zones, rounded):
        z["target"] = count
    for i, road in enumerate(s["roads"]):
        road["multiplier"] = _traffic(period, i, s["name"] == "Heavy traffic")
    return s


def generate(name="Medium", seed=42, total=None, vans=None, period="Morning"):
    if name not in SCENARIOS or period not in PERIODS:
        raise ValueError("Unknown internal scenario or time period.")
    defaults = {"Easy": (6, 150, 2), "Hard": (15, 200, 5), "Road closure": (6, 150, 2),
                "Multiple closures": (6, 150, 2)}.get(name, (10, 175, 3))
    n, default_total, default_vans = defaults
    total = default_total if total is None else total
    vans = default_vans if vans is None else vans
    if type(seed) is not int or type(total) is not int or not 150 <= total <= 200:
        raise ValueError("Use an integer seed and 150–200 scooters.")
    rng = random.Random(seed)
    coords, links = _layout(n, rng)
    zones = []
    for i, ((place, kind), (x, y)) in enumerate(zip(PLACES, coords)):
        zones.append(dict(id=f"Z{i+1:02d}", name=place, kind=KINDS[kind], x=round(x, 2),
                          y=round(y, 2), size=round(rng.uniform(.85, 1.15), 3)))
    targets = _split(total, _weights(zones, DEMAND[period]))
    counts = _split(total, [w * rng.uniform(.87, 1.13) for w in _weights(zones, STOCK[period])])
    if name == "Already balanced":
        counts = targets.copy()
    if name in {"Road closure", "Multiple closures", "Unreachable"}:
        counts = targets.copy()
        source, dest = (1, 3) if n == 6 else (0, n-1)
        batch = min(18, counts[dest])
        counts[source] += batch
        counts[dest] -= batch
    if name == "Extreme imbalance":
        counts = [total] + [0] * (n - 1)
    for z, current, target in zip(zones, counts, targets):
        z.update(current=current, target=target)
    roads = []
    for i, (a, b, km, base) in enumerate(links):
        roads.append(dict(id=f"R{i+1:02d}", u=zones[a]["id"], v=zones[b]["id"], km=km, base=base,
                          multiplier=_traffic(period, i, name == "Heavy traffic"),
                          blocked=name == "Unreachable" and n-1 in (a, b)))
    events = []
    if name in {"Road closure", "Multiple closures"}:
        events.append(dict(time=9, road="R03", blocked=True))
    if name == "Multiple closures":
        events += [dict(time=11, road="R05", blocked=True), dict(time=32, road="R05", blocked=False)]
    scenario = dict(name=name, seed=seed, period=period,
                    deadline=1 if name == "Short deadline" else PERIODS[period],
                    zones=zones, roads=roads, starts=_start_pool(zones)[:2], events=events)
    return validate(resize_fleet(scenario, vans))


def graph_from(scenario):
    """Build a road graph with travel times for the selected period."""
    graph = nx.DiGraph() if scenario.get("directed") else nx.Graph()
    for zone in scenario["zones"]:
        graph.add_node(zone["id"], **zone)
    for road in scenario["roads"]:
        minutes = (road["travel_minutes"][scenario["period"].lower()]
                   if "travel_minutes" in road else road["base"] * road["multiplier"])
        attributes = dict(road, time=minutes)
        graph.add_edge(road["u"], road["v"], **attributes)
    return graph


def validate(s):
    """Validate an external JSON object before graph construction. Closed components are valid."""
    def need(check, message):
        if not check:
            raise ValueError(message)
    def finite(x):
        return type(x) in (float, int) and math.isfinite(x)
    def label(x):
        return isinstance(x, str) and bool(x.strip())

    need(isinstance(s, dict), "Scenario must be a JSON object.")
    need(label(s.get("name")) and type(s.get("seed")) is int, "Expected scenario name and integer seed.")
    need(isinstance(s.get("period"), str) and s["period"] in PERIODS, "Unknown time period.")
    need(finite(s.get("deadline")) and s["deadline"] > 0, "Deadline must be positive minutes.")
    zones, roads, starts, events = (s.get(k) for k in ("zones", "roads", "starts", "events"))
    need(isinstance(zones, list) and len(zones) > 0, "Expected a nonempty zones list.")
    ids = set()
    for z in zones:
        need(isinstance(z, dict) and all(label(z.get(k)) for k in ("id", "name", "kind")),
             "Every zone needs a string ID, name and kind.")
        need(z["id"] not in ids, "Duplicate zone ID.")
        ids.add(z["id"])
        need(all(finite(z.get(k)) for k in ("x", "y")), "Zone coordinates must be finite numbers.")
        need(finite(z.get("size", 1)) and z.get("size", 1) > 0, "Zone size must be positive.")
        need(all(type(z.get(k)) is int and z[k] >= 0 for k in ("current", "target")),
             "Zone counts must be nonnegative integers.")
    total = sum(z["current"] for z in zones)
    need(150 <= total <= 200 and total == sum(z["target"] for z in zones),
         "Stock and target totals must match and be in the range 150–200.")
    need(isinstance(starts, list) and 2 <= len(starts) <= 5 and all(label(x) and x in ids for x in starts),
         "Provide 2–5 valid starting zone IDs.")
    need(isinstance(roads, list), "Expected a roads list.")
    need(type(s.get("directed", False)) is bool, "Graph direction must be a boolean.")
    if "truck_ids" in s:
        tids = s["truck_ids"]
        need(isinstance(tids, list) and len(tids) == len(starts) and all(label(t) for t in tids)
             and len(set(tids)) == len(tids), "Truck IDs must be unique and match fleet size.")
    road_ids, pairs = set(), set()
    for r in roads:
        need(isinstance(r, dict) and label(r.get("id")) and r["id"] not in road_ids,
             "Road IDs must be unique strings.")
        need(all(label(r.get(k)) and r[k] in ids for k in ("u", "v")) and r["u"] != r["v"],
             "Road endpoints must be two distinct zone IDs.")
        pair = (r["u"], r["v"]) if s.get("directed") else frozenset((r["u"], r["v"]))
        need(pair not in pairs, "Parallel roads are not supported.")
        pairs.add(pair)
        road_ids.add(r["id"])
        need(all(finite(r.get(k)) and r[k] > 0 for k in ("base", "multiplier", "km")),
             "Road distance, base time and traffic multiplier must be positive.")
        need(finite(r["base"] * r["multiplier"]), "Effective road time must be finite.")
        if "travel_minutes" in r:
            times = r["travel_minutes"]
            need(isinstance(times, dict) and set(times) == {p.lower() for p in PERIODS}
                 and all(finite(t) and t > 0 for t in times.values()), "Invalid period travel times.")
        need(type(r.get("blocked")) is bool, "Road status must be a boolean.")
    need(isinstance(events, list), "Expected an events list (use [] for none).")
    for e in events:
        need(isinstance(e, dict) and finite(e.get("time")) and e["time"] >= 0 and
             label(e.get("road")) and e["road"] in road_ids and type(e.get("blocked")) is bool,
             "Every event needs nonnegative time, a valid road ID and boolean blocked status.")
    return s
