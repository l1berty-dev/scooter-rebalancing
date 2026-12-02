"""Parallel, discrete-event scooter operations. All times are simulated minutes."""
from __future__ import annotations

from collections import deque
from copy import deepcopy
from dataclasses import dataclass, field
from math import inf, isfinite
from time import perf_counter

from .city import apply_period, graph_from, validate
from .planner import CAPACITY, plan_routes, ucs

GREEDY = "Greedy"
HILL = "Greedy + Hill Climbing"
ALGORITHM_BY_TAG = {"greedy": GREEDY, "hill": HILL}
ALGORITHMS = tuple(ALGORITHM_BY_TAG.values())
EPS = 1e-9


@dataclass
class Visit:
    zone: str
    delta: int  # Change in van load, positive at pickup
    steps: deque[str]


@dataclass(frozen=True)
class Crossing:
    origin: str
    end: str
    road_id: str
    entered: float
    arrives: float
    km: float


@dataclass
class Van:
    id: str
    position: str
    load: int = 0
    visits: deque[Visit] = field(default_factory=deque)
    crossing: Crossing | None = None
    km: float = 0.0
    driving: float = 0.0
    last_activity: float = 0.0
    changed: bool = False
    traversals: list = field(default_factory=list)
    services: list = field(default_factory=list)
    last_service_edge: int = 0
    pending_reroute: dict | None = None


class Engine:
    def __init__(self, scenario, algorithm=HILL):
        validate(scenario)
        if algorithm not in ALGORITHMS:
            raise ValueError(f"Unknown algorithm: {algorithm}")
        self.original = deepcopy(scenario)
        self.scenario = deepcopy(scenario)
        self.algorithm = algorithm
        self.graph = graph_from(self.scenario)
        self.current = {z["id"]: z["current"] for z in self.scenario["zones"]}
        self.target = {z["id"]: z["target"] for z in self.scenario["zones"]}
        self.zone_names = {z["id"]: z["name"] for z in self.scenario["zones"]}
        self.roads = {r["id"]: r for r in self.scenario["roads"]}
        truck_ids = scenario.get("truck_ids", [f"V{i + 1}" for i in range(len(scenario["starts"]))])
        self.vans = [Van(vid, node) for vid, node in zip(truck_ids, scenario["starts"], strict=True)]
        self.schedule = deque(sorted(deepcopy(scenario.get("events", [])), key=lambda e: e["time"]))
        self.time = 0.0
        self.period = scenario["period"]
        self.period_start = 0.0
        self.deadline = scenario["deadline"]
        self.total = sum(self.current.values())
        self.initial_deficit = self.remaining
        self.started = False
        self.events = []
        self.plan_history = []
        self.planning_ms = 0.0
        self.replannings = 0
        self.reroutes = []  # Replans caused by road changes, in the shared visualizer's log format
        self.manual_road_changes = []  # Closures and reopenings entered during the run
        self._announced = None
        self._plan("Initial allocation")
        self._check()

    @property
    def remaining(self):
        return sum(max(0, self.target[z] - count) for z, count in self.current.items())

    @property
    def has_pending_events(self):
        return bool(self.schedule)

    @property
    def status(self):
        if not self.remaining:
            return "Balanced"
        if not any(v.crossing or v.visits for v in self.vans):
            return "Stalled"
        return "Running" if self.started else "Ready"

    @property
    def finished(self):
        return self.status in ("Balanced", "Stalled") and not self.has_pending_events

    def _log(self, kind, message, **details):
        self.events.append(dict(time=self.time, type=kind, message=message, **details))

    def _check(self):
        if min(self.current.values()) < 0 or any(not 0 <= v.load <= CAPACITY for v in self.vans):
            raise RuntimeError("Inventory or van capacity invariant failed")
        if sum(self.current.values()) + sum(v.load for v in self.vans) != self.total:
            raise RuntimeError("Scooter conservation invariant failed")

    @staticmethod
    def _route(v):
        nodes = [v.position]
        if v.crossing:
            nodes.append(v.crossing.end)
        for visit in v.visits:
            nodes.extend(visit.steps)
        return nodes

    @staticmethod
    def _tasks(v):
        return [{"zone": s.zone, "delta": s.delta} for s in v.visits]

    def _booked_stops(self, fleet, fastest):
        """Keep stop assignments if they still cover all demand and can be reached."""
        assignments = {
            van.id: [{"node": stop.zone, "delta": stop.delta} for stop in van.visits]
            for van in self.vans
        }
        deliveries = sum(
            -stop["delta"]
            for stops in assignments.values()
            for stop in stops
            if stop["delta"] < 0
        )
        if deliveries != self.remaining:
            return None
        for van in fleet:
            node = van["node"]
            for stop in assignments[van["id"]]:
                destination = stop["node"]
                if not fastest(node, destination)[0]:
                    return None
                node = destination
        return assignments

    def _road_ids(self, nodes, viewer=False):
        ids = []
        for a, b in zip(nodes, nodes[1:]):
            if a == b:
                continue
            rid = self.graph[a][b]["id"]
            if viewer and not self.graph.is_directed() and self.roads[rid]["u"] != a:
                rid += "~"
            ids.append(rid)
        return ids

    def _plan(self, reason, keep_bookings=False, log_reroutes=False):
        started = perf_counter()
        fleet = []
        for van in self.vans:
            crossing = van.crossing
            fleet.append({
                "id": van.id,
                "node": crossing.end if crossing else van.position,
                "load": van.load,
                "ready": crossing.arrives if crossing else self.time,
            })
        legs_cache = {}

        def fastest(origin, destination):
            key = (origin, destination)
            if key not in legs_cache:
                legs_cache[key] = ucs(self.graph, origin, destination)
            return legs_cache[key]

        # The v2 evaluator has no wait action. Keeping reachable bookings leaves idle vans parked.
        assignments = self._booked_stops(fleet, fastest) if keep_bookings else None
        if assignments is None:
            assignments = plan_routes(self.graph, self.current.copy(), self.target.copy(),
                                      fleet, self.deadline, improve=self.algorithm == HILL)
        sheets = []
        for v, start in zip(self.vans, fleet):
            old = (self._route(v), self._tasks(v))
            old_leg = [start["node"], *v.visits[0].steps] if v.visits else []
            node = start["node"]
            visits = deque()
            legs = []
            for stop in assignments[v.id]:
                destination, delta = stop["node"], stop["delta"]
                path, minutes, km = fastest(node, destination)
                if not path:
                    raise RuntimeError(f"Planner assigned an unreachable leg: {node} to {destination}")
                visits.append(Visit(destination, delta, deque(path[1:])))
                legs.append(dict(zone=destination, delta=delta, path=path, minutes=minutes, km=km))
                node = destination
            v.visits = visits
            v.changed = bool(self.plan_history) and old != (self._route(v), self._tasks(v))
            if v.changed:
                pending = v.pending_reroute
                v.pending_reroute = None
                self._log("Route replanning", f"{v.id} route recalculated.", van=v.id)
                if log_reroutes and legs and self._hits_closure(old[0], v):
                    self._record_reroute(v, start["node"], old[0], old_leg, legs[0])
                    if pending and v.pending_reroute:
                        v.pending_reroute["old_edge_ids"] = pending["old_edge_ids"]
                        v.pending_reroute["closed_edge_ids"] = sorted(set(
                            pending["closed_edge_ids"] + v.pending_reroute["closed_edge_ids"]))
            sheets.append(dict(van=v.id, projected_start=start["node"], ready=start["ready"],
                               initial_load=v.load, legs=legs))
        self.planning_ms += (perf_counter() - started) * 1000
        if self.plan_history:
            self.replannings += 1
        self.plan_history.append(dict(time=self.time, reason=reason, routes=sheets,
                                      inventory=dict(self.current), targets=dict(self.target),
                                      blocked_roads=[r["id"] for r in self.roads.values() if r["blocked"]]))

    def _hits_closure(self, route, van):
        return any(self.roads[rid]["blocked"] for rid in self._road_ids(route[1:] if van.crossing else route))

    def _record_reroute(self, van, node, old_route, old_leg, new_leg):
        stations = {z["id"]: z.get("station_id") or z["id"] for z in self.scenario["zones"]}
        future = old_route[1:] if van.crossing else old_route
        old_roads = self._road_ids(future)
        viewer_roads = self._road_ids(future, viewer=True)
        closed = sorted({view_id for rid, view_id in zip(old_roads, viewer_roads) if self.roads[rid]["blocked"]})
        record = dict(
            at_minute=self.time, truck_id=van.id, node_id=node, station_id=stations[new_leg["zone"]],
            closed_edge_ids=closed, old_edge_ids=self._road_ids(old_leg, viewer=True),
            new_edge_ids=self._road_ids(new_leg["path"], viewer=True))
        if van.crossing:
            # Planning happens now; the changed route takes effect only at this junction.
            # Keep future markers out of the report until the committed crossing ends.
            van.pending_reroute = record
        else:
            self.reroutes.append(record)

    def set_road(self, road_id, blocked):
        """Change road availability for future departures."""
        changed = self._change_roads([(road_id, blocked)])
        if changed:
            self.manual_road_changes.append(dict(time=self.time, road=road_id, blocked=blocked))
        return changed

    def _change_roads(self, changes):
        reasons = []
        directed = self.graph.is_directed()
        for road_id, blocked in changes:
            road = self.roads[road_id]
            if road["blocked"] == blocked:
                continue
            endpoints = (road["u"], road["v"])
            affected = []
            for v in self.vans:
                route = self._route(v)
                future = route[1:] if v.crossing else route
                if any(edge == endpoints or (not directed and edge[::-1] == endpoints)
                       for edge in zip(future, future[1:])):
                    affected.append(v.id)
            road["blocked"] = blocked
            self.graph[road["u"]][road["v"]]["blocked"] = blocked
            action = "blocked" if blocked else "reopened"
            reasons.append(f"{road_id} {action}")
            kind = "Road blocking" if blocked else "Road reopening"
            self._log(kind, f"Road {road_id} {action}.", road=road_id, affected=affected)
        if not reasons:
            return False
        keep_bookings = self.scenario.get("source") == "benchmarks_v2"
        self._plan(", ".join(reasons), keep_bookings=keep_bookings, log_reroutes=True)
        self._announce()
        return True

    def set_period(self, period):
        """Change the forecast and reset the window from now; all actual inventory stays put."""
        if period == self.period:
            return
        self.scenario = apply_period(self.scenario, period)
        self.period = period
        self.period_start = self.time
        self.target = {z["id"]: z["target"] for z in self.scenario["zones"]}
        self.roads = {r["id"]: r for r in self.scenario["roads"]}
        self.graph = graph_from(self.scenario)
        self.deadline = self.time + self.scenario["deadline"]
        self.initial_deficit = self.remaining
        self._log("Traffic update", f"{period} demand and traffic applied.")
        self._plan(f"{period} traffic and targets")
        self._announce()

    def _announce(self):
        status = self.status
        if status != self._announced:
            if status == "Balanced":
                self._log("City balanced", "Rebalancing completed.")
            elif status == "Stalled":
                self._log("Unreachable", f"No reachable transfer remains. {self.remaining} scooters still needed.")
        self._announced = status

    def _dispatch(self):
        for van in self.vans:
            while not van.crossing and van.visits:
                visit = van.visits[0]
                if visit.steps:
                    self._start_crossing(van, visit)
                    break
                self._serve_stop(van, visit)
        self._announce()

    def _start_crossing(self, van, visit):
        origin, end = van.position, visit.steps[0]
        road = self.graph[origin][end]
        if road["blocked"]:
            raise RuntimeError("Attempted to enter a blocked road")
        visit.steps.popleft()
        van.crossing = Crossing(origin, end, road["id"], self.time, self.time + road["time"], road["km"])
        self._log("Van departure", f"{van.id} left {origin} for {end}.", van=van.id, road=road["id"])

    def _serve_stop(self, van, visit):
        zone, delta = visit.zone, visit.delta
        if zone != van.position:
            raise RuntimeError("Transfer attempted away from its destination")
        van.visits.popleft()
        van.load += delta
        self.current[zone] -= delta
        van.last_activity = self.time
        self._check()

        edges = van.traversals[van.last_service_edge:]
        path = [edges[0]["u"], *(edge["v"] for edge in edges)] if edges else [zone]
        van.services.append(dict(
            time=self.time, zone=zone, delta=delta, load_after=van.load, path=path,
            edge_ids=[edge["road"] for edge in edges],
            minutes=sum(edge["minutes"] for edge in edges),
            km=sum(edge["km"] for edge in edges),
        ))
        van.last_service_edge = len(van.traversals)

        name = self.zone_names[zone]
        action = "picked up" if delta > 0 else "delivered"
        event = "Scooter pickup" if delta > 0 else "Scooter drop-off"
        self._log(event, f"{van.id} {action} {abs(delta)} scooters at {name}.", van=van.id)
        self._log("Task completion", f"{van.id} completed service at {zone}.", van=van.id)
        if self.current[zone] == self.target[zone]:
            self._log("Zone balanced", f"{name} is balanced.")

    def _arrivals(self):
        for v in self.vans:
            c = v.crossing
            if c is None or c.arrives > self.time + EPS:
                continue
            minutes = c.arrives - c.entered
            v.traversals.append(dict(road=c.road_id, u=c.origin, v=c.end,
                                     entered=c.entered, arrived=c.arrives, minutes=minutes, km=c.km))
            v.km += c.km
            v.driving += minutes
            v.position = c.end
            v.last_activity = self.time
            v.crossing = None
            if v.pending_reroute:
                v.pending_reroute["at_minute"] = self.time
                self.reroutes.append(v.pending_reroute)
                v.pending_reroute = None
            self._log("Van arrival", f"{v.id} arrived at {c.end}.", van=v.id, road=c.road_id)

    def advance(self, minutes=1.0):
        """Advance all vans on one global clock. An incident at t precedes new entries at t."""
        if not isfinite(minutes) or minutes < 0:
            raise ValueError("Minutes must be finite and non-negative")
        if not minutes:
            return
        self.started = True
        until = self.time + minutes
        while True:
            self._arrivals()
            changes = []
            while self.schedule and self.schedule[0]["time"] <= self.time + EPS:
                e = self.schedule.popleft()
                changes.append((e["road"], e["blocked"]))
            if changes:
                self._change_roads(changes)
            self._dispatch()
            if self.time >= until:
                break
            next_time = self._next_event_time()
            if next_time == inf:
                break
            self.time = min(next_time, until)

    def _next_event_time(self):
        next_arrival = min((van.crossing.arrives for van in self.vans if van.crossing), default=inf)
        next_road_change = self.schedule[0]["time"] if self.schedule else inf
        return min(next_arrival, next_road_change)

    def run(self):
        """Jump between pending events until all routes and scheduled changes finish."""
        while self.has_pending_events or any(v.crossing or v.visits for v in self.vans):
            next_time = self._next_event_time()
            interval = next_time - self.time if next_time != inf else 0
            self.advance(max(0.001, interval))
        self._announce()
        return self

    def _fraction(self, v):
        c = v.crossing
        return min(1., max(0., (self.time - c.entered) / (c.arrives - c.entered))) if c else 0.

    def metrics(self):
        last = max((self.time if v.crossing else v.last_activity for v in self.vans), default=0.)
        distance = sum(v.km + (v.crossing.km * self._fraction(v) if v.crossing else 0.)
                       for v in self.vans)
        driving = sum(v.driving + (self.time - v.crossing.entered if v.crossing else 0.)
                      for v in self.vans)
        completed = not self.remaining
        deadline_met = bool(completed and last <= self.deadline + EPS)
        outcome_time = last if completed else self.time
        if deadline_met:
            deadline_status = "Met"
        elif outcome_time > self.deadline + EPS:
            deadline_status = "Missed"
        else:
            deadline_status = "Unfinished" if self.finished else "Pending"
        lateness = max(0., outcome_time - self.deadline) if deadline_status == "Missed" else 0.
        resolved = 100. * (1. - self.remaining / self.initial_deficit) if self.initial_deficit else 100.
        zones = (sum(z.get("station_id") is not None for z in self.scenario["zones"])
                 if self.scenario.get("source") == "benchmarks_v2" else len(self.current))
        return dict(total_scooters=self.total, active_vans=sum(bool(v.crossing or v.visits) for v in self.vans),
                    zones=zones, makespan=last if completed else None, last_activity=last,
                    total_distance=distance, remaining_imbalance=self.remaining, progress=resolved,
                    deadline_met=deadline_met, deadline_status=deadline_status, lateness_minutes=lateness,
                    replannings=self.replannings, capacity_violations=0, planning_ms=self.planning_ms,
                    fleet_utilization=100. * driving / (last * len(self.vans)) if last else 0.)

    def snapshot(self):
        vans = []
        for v in self.vans:
            c = v.crossing
            fraction = self._fraction(v)
            state = "Driving" if c else ("Assigned" if v.visits else ("Holding cargo" if v.load else "Idle"))
            vans.append(dict(id=v.id, position=v.position, load=v.load,
                             destination=v.visits[0].zone if v.visits else None,
                             route=self._route(v), tasks=self._tasks(v), status=state, changed=v.changed,
                             edge=dict(u=c.origin, v=c.end, road=c.road_id, progress=fraction) if c else None,
                             distance=v.km + (c.km * fraction if c else 0.),
                             elapsed=self.time if c else v.last_activity))
        zones = [dict(z, current=self.current[z["id"]], target=self.target[z["id"]]) for z in self.scenario["zones"]]
        roads = [dict(r, time=self.graph[r["u"]][r["v"]]["time"]) for r in self.scenario["roads"]]
        return dict(time=self.time, period=self.period, period_start=self.period_start, deadline=self.deadline, status=self.status,
                    zones=zones, roads=roads, vans=vans, events=deepcopy(self.events), metrics=self.metrics())

    def report(self):
        return dict(scenario=deepcopy(self.original), algorithm=self.algorithm, status=self.status,
                    time=self.time, period=self.period, finished=self.finished,
                    reroutes=deepcopy(self.reroutes), manual_road_changes=deepcopy(self.manual_road_changes),
                    metrics=self.metrics(), deadline=self.deadline, allocation_plans=deepcopy(self.plan_history),
                    initial_inventory={z["id"]: z["current"] for z in self.original["zones"]},
                    final_inventory=dict(self.current), targets=dict(self.target), events=deepcopy(self.events),
                    route_sheets=[dict(van=v.id, start=self.original["starts"][i], end=v.position,
                                       final_load=v.load, km=v.km, driving_minutes=v.driving,
                                       last_activity=v.last_activity, visited_zones=[s["zone"] for s in v.services],
                                       services=deepcopy(v.services), traversals=deepcopy(v.traversals))
                                  for i, v in enumerate(self.vans)])
