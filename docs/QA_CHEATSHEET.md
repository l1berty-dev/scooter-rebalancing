# Defense questions

See the [algorithm notes](ALGORITHMS_EXPLAINED_RU.md) for the main loops, examples and complexity.

### What keeps two vans from collecting the same scooters?

When the greedy planner assigns a batch, it subtracts its size from the available surplus and the unassigned deficit. On arrival, the simulator applies the same quantity to station stock and van load with opposite signs.

### Why can a faster path be longer?

Uniform-cost search orders paths by total travel time and uses distance to break ties. Once the planner chooses those legs, hill climbing compares whole plans by remaining deficit, number of late vans, distance and makespan, in that order. It may keep a longer-running plan with lower mileage when the earlier criteria tie.

### What happens if a van is still on a road when it closes?

The van finishes that crossing at its booked arrival time. The closure prevents later entries. If another van reaches a junction at the same time as the closure, the simulator applies the closure before the van can enter its next road.

### What happens if a delivery becomes unreachable?

The load stays in the van, and the scooter still counts toward the destination's deficit. Reopening a road can produce a new route. For a stalled or unfinished run, the simulator reports distance and last activity and leaves makespan unset.

### What can the shared evaluator verify?

It checks each submitted road at the time the van enters it, along with capacity, final stock and the deadline. The evaluator's reroute count stays at zero for explicit paths because it follows the uploaded roads. The simulator records its own replans. The [live demo](DEMO_GUIDE.md) shows a closure introduced after the run starts.

### Which greedy planner is the baseline?

The [results](../results/shared_v2/summary.csv) compare this project's greedy planner with the same planner followed by hill climbing. Both use the same path search and simulator. The archive's separate reference greedy planner uses the evaluator's routing when road IDs are omitted. See the [shared evaluation notes](../shared/uniform_rules_for_everyone.txt).

### Does hill climbing always help?

Each accepted move improves the score on the current graph. Road events can change the distance driven. In the recorded v2 runs, hill climbing reduced distance in 888 cases, tied in 88 and increased it in 24. The search can stop at a local optimum.

### How is fleet size chosen?

The app runs the same scenario with two, three, four and five vans, and shows the smallest tested fleet that balances the city by the deadline. Fleet utilization is driving time divided by the fleet size times the elapsed time to last activity.

### How do we check route quality?

The [planner tests](../tests/test_planner.py) compare path costs and reachability with NetworkX. On a static graph with up to two vans and four missing scooters, `exact_tiny` enumerates feasible moves and gives a reference score. The full planner uses heuristics.

### How do we reproduce a result?

Use the saved case file and the same planner. The [benchmark guide](BENCHMARK_FORMAT.md) shows how to export a v2 solution, evaluate it and replay it in the visualizer. The [demo guide](DEMO_GUIDE.md) records the seed, road and minute for the manual closure.
