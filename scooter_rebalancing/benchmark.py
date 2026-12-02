"""Run internal benchmarks and write their reports."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .city import SCENARIOS, generate, resize_fleet, validate
from .engine import ALGORITHM_BY_TAG, Engine, HILL


def load_scenario(path):
    return parse_scenario(json.loads(Path(path).read_text(encoding="utf-8")))


def parse_scenario(raw):
    """Read either the shared version 2 schema or the internal interchange schema."""
    if isinstance(raw, dict) and raw.get("version") == 2:
        from .shared import convert_case
        return convert_case(raw)
    if isinstance(raw, dict) and "source_case" in raw:
        # Only the v2 adapter can attach the input used for verified exports.
        raw = {key: value for key, value in raw.items() if key != "source_case"}
    return validate(raw)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _row(sim):
    return dict(scenario=sim.original["name"], algorithm=sim.algorithm, seed=sim.original["seed"],
                vans=len(sim.vans), status=sim.status, deadline=sim.deadline, **sim.metrics())


def _fleet_trials(scenario, algorithm):
    return [Engine(resize_fleet(scenario, n), algorithm).run() for n in range(2, 6)]


def _recommend(rows):
    return next((r["vans"] for r in rows if r["deadline_met"] and r["remaining_imbalance"] == 0), None)


def fleet_comparison(scenario, algorithm=HILL):
    """Use one city, inventory, deadline and incident schedule for every fleet."""
    rows = [_row(sim) for sim in _fleet_trials(scenario, algorithm)]
    return rows, _recommend(rows)


def _write_rows(out, name, rows):
    with (out / f"{name}.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    write_json(out / f"{name}.json", rows)


def run_suite(out="results", fixtures="benchmarks", seed=42):
    """Run both algorithms, then compare fleets of two to five vans."""
    out, fixtures = Path(out), Path(fixtures)
    out.mkdir(parents=True, exist_ok=True)
    rows, fleet_rows = [], []
    for name in SCENARIOS:
        slug = name.lower().replace(" ", "_")
        scenario = generate(name, seed=seed)
        write_json(fixtures / f"{slug}.json", scenario)
        for tag, algorithm in ALGORITHM_BY_TAG.items():
            sim = Engine(scenario, algorithm).run()
            write_json(out / "reports" / f"{slug}_{tag}.json", sim.report())
            rows.append(_row(sim))
        runs = _fleet_trials(scenario, HILL)
        this_fleet = [_row(sim) for sim in runs]
        recommended = _recommend(this_fleet)
        for sim, row in zip(runs, this_fleet):
            row["recommended_vans"] = recommended
            fleet_rows.append(row)
            write_json(out / "fleet_reports" / f"{slug}_{len(sim.vans)}v.json", sim.report())
    _write_rows(out, "summary", rows)
    _write_rows(out, "fleet", fleet_rows)
    return rows, fleet_rows
