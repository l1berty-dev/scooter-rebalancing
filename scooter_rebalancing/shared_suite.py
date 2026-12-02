"""Score every manifest case through the supplied v2 explicit-route evaluator."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from math import isclose
from pathlib import Path

from shared.benchmarks_v2.benchmark import evaluate

from .benchmark import write_json
from .engine import ALGORITHM_BY_TAG, Engine
from .shared import DATA, convert_case, load_manifest, solution_from_report

EXAMPLE_CASES = {"edge_closure_detour", "easy_daytime_s11", "medium_morning_s11", "hard_morning_s11"}


def score_case(entry):
    raw = (DATA / entry["file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError(f"Case hash mismatch: {entry['id']}")
    case = json.loads(raw)
    scenario = convert_case(case)
    results = []
    for tag, algorithm in ALGORITHM_BY_TAG.items():
        sim = Engine(scenario, algorithm).run()
        run = sim.report()
        native = run["metrics"]
        solution = solution_from_report(case, run)
        if any("edge_ids" not in s for r in solution["routes"] for s in r["stops"]):
            raise ValueError("Shared results require explicit edge_ids on every stop")
        scored = None
        error = ""
        try:
            scored = evaluate(case, solution)
        except ValueError as exc:
            error = str(exc)
        complete = bool(scored and scored["complete"])
        matches_run = bool(complete and native["deadline_met"]
                           and isclose(scored["distance_km"], native["total_distance"], abs_tol=1e-8)
                           and isclose(scored["makespan_minutes"], native["makespan"], abs_tol=1e-8))
        summary = dict(case_id=case["id"], difficulty=entry["difficulty"], period=case["period"],
                       algorithm=algorithm, tag=tag, vans=len(case["trucks"]), stations=len(case["stations"]),
                       deadline=case["deadline_minutes"], complete=complete, matches_run=matches_run,
                       unmet_target=scored["unmet_target"] if scored else native["remaining_imbalance"],
                       distance_km=scored["distance_km"] if scored else None,
                       makespan_minutes=scored["makespan_minutes"] if complete else None,
                       replannings=native["replannings"], planning_ms=native["planning_ms"],
                       capacity_violations=native["capacity_violations"], error=error)
        results.append((summary, solution, scored, run["allocation_plans"]))
    return results


def run_shared(out="results/shared_v2", jobs=1):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()
    rows = []
    with ProcessPoolExecutor(max_workers=jobs) as pool, gzip.open(
        out / "routes.jsonl.gz", "wt", encoding="utf-8", compresslevel=4
    ) as sheets:
        for i, batch in enumerate(pool.map(score_case, manifest["cases"], chunksize=4), 1):
            for row, solution, scored, plans in batch:
                rows.append(row)
                record = dict(case_id=row["case_id"], algorithm=row["algorithm"],
                              allocation_plans=plans, solution=solution, evaluator=scored)
                sheets.write(json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
                if row["case_id"] in EXAMPLE_CASES and row["tag"] == "hill":
                    write_json(out / "examples" / f"{row['case_id']}.solution.json", solution)
                    write_json(out / "examples" / f"{row['case_id']}.evaluation.json", scored)
            if i % 100 == 0:
                print(f"Evaluated {i}/{manifest['total_cases']} cases", flush=True)
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    write_json(out / "summary.json", rows)
    return rows
