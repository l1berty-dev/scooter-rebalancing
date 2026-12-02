# Simulation clock, verification and map controls

The requested changes use the existing Streamlit app and canvas map. Work stays on main. Files under shared/ and benchmarks/ stay unchanged.

- [x] Synchronize playback before pause, road changes, period changes and finishing. Preserve elapsed time at the previous speed when changing speed.
- [x] Verify every crossing and service time, quantities, loads, inventory and fleet totals before offering a benchmark replay. Reject unsupported waiting, reopening and period histories with a useful explanation. Label manual closures as a modified case.
- [x] Offer speeds from 0.1 to 30.0 simulated minutes per second, in increments of 0.1.
- [x] Connect the existing canvas to Streamlit through a local component. Hit-test drawn road lanes, highlight the hovered road and send explicit close/reopen actions. Ignore duplicate events and events from a previous run.
- [x] Run regression tests, the complete suite and browser checks for playback, fine speed changes, map clicks and result verification. Compare protected file hashes.

Regressions cover pauses between refreshes, speed changes below the old timer threshold, delayed departures, matching totals with shifted stops, period round trips, time-zero closures, stale map events after reset, and both directions of directed roads.

Review found two additional failures, reproduced before fixing: the wrapper relabelled queued old clicks with the new run ID, and endpoint matching ignored recorded road IDs. The inner map now supplies its immutable run ID, and verification checks both road identity and endpoints. Reroute markers are committed on arrival at the junction, and internal reverse road IDs match the exported case.

Verification: `.venv/bin/python -m pytest -q` passed 126 tests and 1012 subtests. `node tests/map_component.cjs` passed. Browser checks covered closure/reopening, both directed lanes, speed 0.5, playback/pause, reset and successful strict evaluation. SHA-256 checks found no changes in 3031 protected files.
