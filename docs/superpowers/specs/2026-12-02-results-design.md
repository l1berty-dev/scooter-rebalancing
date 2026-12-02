# Deadline status and downloadable results

Implement the three changes approved in the chat: explicit deadline status,
completed route sheets, and downloadable results. Keep the existing planners,
simulator movement rules, supplied benchmarks, and third-party visualizer.

Deadline information is independent of inventory balance. Show Pending while
work can still finish, Met after completion within the deadline, Missed after
late completion or an unfinished run past its deadline, and Unfinished for a
terminal stalled run before the deadline. Show lateness in simulated minutes.
A run completed in time stays Met when later scheduled events advance the clock.

Route sheets show actually served stops, quantities, load after service, roads,
travel time, and distance for each van. They remain visible after completion.
Keep pending assignments separately. At an intermediate snapshot, label the
served history as partial and include the current state in the JSON report.

Offer report JSON and completed-stop CSV for every dataset. Preserve the raw
v2 input in our adapter, allowing its download without reconstructing the case.
Offer solution and evaluation JSON only after a finished v2 run passes the
unchanged evaluator and its distance and makespan match our simulator.
Manual changes that cannot be replayed against that input must not produce an
apparently verified export. Reports and CSV remain downloadable in those cases.

Use the existing Streamlit layout and dependencies. Downloads must not advance,
reset, or otherwise mutate a run. Reroute-log export and algorithm improvements
are outside this change. The earlier options were preparing the existing
prototype or expanding optimization; the user chose these presentation and
export changes first.
