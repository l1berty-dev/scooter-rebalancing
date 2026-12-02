"""Find paths, assign transfers and improve the initial plan.

A stop contains a node ID and a signed change in the van's load.
For vans already on a road, planning starts at the end of that crossing.
"""
from __future__ import annotations

from heapq import heappop, heappush
from itertools import chain
from math import inf

CAPACITY = 10


def _search(graph, source, goal=None):
    """Minimum (travel time, distance) to each settled node, with predecessors."""
    best = {source: (0.0, 0.0)}
    parents = {}
    queue = [(0.0, 0.0, source)]
    while queue:
        minutes, km, node = heappop(queue)
        if (minutes, km) != best[node]:
            continue
        if node == goal:
            break
        for neighbor, road in graph[node].items():
            if road["blocked"]:
                continue
            cost = (minutes + road["time"], km + road["km"])
            if cost < best.get(neighbor, (inf, inf)):
                best[neighbor] = cost
                parents[neighbor] = node
                heappush(queue, (*cost, neighbor))
    return best, parents


def ucs(graph, u, v):
    """Return the fastest open path, minutes and km. Ties use lower distance."""
    if u not in graph or v not in graph:
        return [], inf, inf
    costs, parents = _search(graph, u, v)
    if v not in costs:
        return [], inf, inf
    path = [v]
    while path[-1] != u:
        path.append(parents[path[-1]])
    return path[::-1], *costs[v]


class _Costs:
    """Lazy single-source tables. The whole cache expires after each planning call."""

    def __init__(self, graph):
        self.graph = graph
        self.tables = {}

    def __call__(self, a, b):
        if a not in self.tables:
            self.tables[a], _ = _search(self.graph, a)
        return self.tables[a].get(b, (inf, inf))


def _stop(node, delta):
    return {"node": node, "delta": delta}


def _greedy(costs, current, target, fleet, deadline):
    surplus = {z: n - target[z] for z, n in current.items() if n > target[z]}
    deficit = {z: target[z] - n for z, n in current.items() if n < target[z]}
    prefix = {v["id"]: [] for v in fleet}
    trips = {v["id"]: [] for v in fleet}
    projected = [v.copy() for v in fleet]

    # Assign already-carried stock first. An unreachable load stays on its van.
    for v in projected:
        while v["load"]:
            reachable = [(costs(v["node"], z), z) for z, need in deficit.items()
                         if need and costs(v["node"], z)[0] < inf]
            if not reachable:
                break
            (minutes, _), z = min(reachable)
            qty = min(deficit[z], v["load"])
            prefix[v["id"]].append(_stop(z, -qty))
            v["node"], v["ready"], v["load"] = z, v["ready"] + minutes, v["load"] - qty
            deficit[z] -= qty

    while any(surplus.values()) and any(deficit.values()):
        choice = None
        best = None
        for i, v in enumerate(projected):
            for src, extra in surplus.items():
                if not extra:
                    continue
                dead_time, dead_km = costs(v["node"], src)
                if dead_time == inf:
                    continue
                for dst, need in deficit.items():
                    qty = min(CAPACITY - v["load"], extra, need)
                    if qty == 0:
                        continue
                    travel, km = costs(src, dst)
                    if travel == inf:
                        continue
                    finish = v["ready"] + dead_time + travel
                    # The heuristic trades 0.18 km for each minute to projected finish.
                    rank = (max(0.0, finish-deadline), (dead_km + km + .18*finish) / qty,
                            finish, i, src, dst)
                    if best is None or rank < best:
                        best, choice = rank, (v, src, dst, qty, finish)
        if choice is None:
            break
        v, src, dst, qty, finish = choice
        trips[v["id"]].append((_stop(src, qty), _stop(dst, -qty)))
        surplus[src] -= qty
        deficit[dst] -= qty
        v["node"], v["ready"] = dst, finish
    return prefix, trips


def _join(prefix, trips):
    return {i: prefix[i] + list(chain.from_iterable(batch)) for i, batch in trips.items()}


def _score(costs, current, target, fleet, routes, deadline):
    """Check all reservations and state invariants; return None for an infeasible route."""
    stock = current.copy()
    distance, finish, late, cargo = 0.0, 0.0, 0, 0
    for v in fleet:
        node, clock, load = v["node"], v["ready"], v["load"]
        if not 0 <= load <= CAPACITY:
            return None
        for stop in routes[v["id"]]:
            dst, delta = stop["node"], stop["delta"]
            travel, km = costs(node, dst)
            if travel == inf or not 0 <= load + delta <= CAPACITY:
                return None
            # All actions at a zone move its stock toward the target.
            # This also makes the global ledger valid for arbitrary concurrent arrivals.
            gap = stock[dst] - target[dst]
            if delta == 0 or delta*gap <= 0 or abs(delta) > abs(gap):
                return None
            load += delta
            stock[dst] -= delta
            clock += travel
            distance += km
            node = dst
        cargo += load
        finish = max(finish, clock)
        late += int(clock > deadline + 1e-9)
    if sum(stock.values()) + cargo != sum(target.values()):
        return None
    remaining = sum(max(0, target[z] - n) for z, n in stock.items())
    return remaining, late, round(distance, 9), round(finish, 9)


def evaluate_plan(graph, current, target, fleet, routes, deadline):
    """Return (unmet scooters, late vans, km, makespan) or None for infeasibility."""
    return _score(_Costs(graph), current, target, fleet, routes, deadline)


def _neighbors(trips):
    """Relocate one whole pickup/delivery pair within or across vans."""
    for origin, batches in trips.items():
        for i, batch in enumerate(batches):
            for dest, other in trips.items():
                count = len(other) - (origin == dest)
                for j in range(count + 1):
                    if origin == dest and i == j:
                        continue
                    trial = trips.copy()
                    trial[origin] = batches[:i] + batches[i+1:]
                    dest_batches = trial[dest]
                    trial[dest] = dest_batches[:j] + [batch] + dest_batches[j:]
                    yield trial


def hill_climb(costs, current, target, fleet, deadline, prefix, trips, max_rounds=18):
    """Best improving single-pair relocation. Fixed onboard deliveries precede all pairs."""
    score = _score(costs, current, target, fleet, _join(prefix, trips), deadline)
    if score is None:
        raise ValueError("Invalid starting fleet, stock, or greedy route.")
    for _ in range(max_rounds):
        winner, best_score = None, score
        for trial in _neighbors(trips):
            trial_score = _score(costs, current, target, fleet, _join(prefix, trial), deadline)
            if trial_score is not None and trial_score < best_score:
                winner, best_score = trial, trial_score
        if winner is None:
            break
        trips, score = winner, best_score
    return _join(prefix, trips)


def plan_routes(graph, current, target, fleet, deadline, improve=True):
    """Reserve batches globally and plan from each van's actual/projected node and load."""
    costs = _Costs(graph)
    prefix, trips = _greedy(costs, current, target, fleet, deadline)
    if improve:
        return hill_climb(costs, current, target, fleet, deadline, prefix, trips)
    return _join(prefix, trips)


def exact_tiny(graph, current, target, fleet, deadline):
    """Exhaustively optimize monotone pickup/drop actions on a tiny static instance.

    Accepts at most two vans and four deficit scooters. Vans may mix loads and split
    deliveries. No arbitrary parking, time-dependent traffic, or scheduled events.
    """
    if len(fleet) > 2 or sum(max(0, target[z] - n) for z, n in current.items()) > 4:
        raise ValueError("Exact search supports at most two vans and four missing scooters.")
    costs = _Costs(graph)
    routes = {v["id"]: [] for v in fleet}
    stock = current.copy()
    best_score = _score(costs, current, target, fleet, routes, deadline)
    if best_score is None:
        raise ValueError("Invalid initial state.")
    best_routes = {key: [] for key in routes}

    def visit(i, node, load):
        nonlocal best_routes, best_score
        if i == len(fleet):
            score = _score(costs, current, target, fleet, routes, deadline)
            if score is not None and score < best_score:
                best_score = score
                best_routes = {key: list(stops) for key, stops in routes.items()}
            return
        next_van = fleet[i+1] if i+1 < len(fleet) else None
        visit(i+1, next_van["node"] if next_van else None, next_van["load"] if next_van else 0)
        stops = routes[fleet[i]["id"]]
        for z, count in stock.items():
            gap = count - target[z]
            bound = min(gap, CAPACITY-load) if gap > 0 else min(-gap, load)
            if bound == 0 or costs(node, z)[0] == inf:
                continue
            for qty in range(1, bound+1):
                delta = qty if gap > 0 else -qty
                stock[z] -= delta
                stops.append(_stop(z, delta))
                visit(i, z, load+delta)
                stops.pop()
                stock[z] += delta

    if fleet:
        visit(0, fleet[0]["node"], fleet[0]["load"])
    return best_routes, best_score
