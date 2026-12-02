# Defense outline

The outline leaves 30 seconds for transitions. Confirm speaker assignments and individual contributions before rehearsing. Use the [demo guide](DEMO_GUIDE.md) for click-by-click instructions.

| Time | Speaker and slides | Points to cover |
|---|---|---|
| 0:00–0:30 | Speaker 1, slide 1 | Introduce the team. Riders leave scooters at different stations, and vans move them before the next period. |
| 0:30–1:30 | Speaker 2, slides 2–5 | Show a station's stock and target. Explain why the map stores both travel time and distance. Cover the ten-scooter limit and the team's verified contributions. |
| 1:30–3:30 | Speaker 3, slide 6 | Use a surplus of eight scooters to explain reservations. Once six are assigned, only two remain available. Explain how uniform-cost search chooses a path and how hill climbing moves a whole pickup and delivery pair. |
| 3:30–6:30 | Speaker 4, slide 7 and app | Close R03 at minute 7. Show that V1 still carries eight scooters on R02, then point to the revised path and the event log. Finish the run and read the remaining deficit, fleet distance and makespan. |
| 6:30–8:00 | Speaker 5, slides 8–9 | Both planners finished all 1,000 shared cases by their deadlines. Mean distance fell from 67.14 to 59.42 km. Explain what the explicit road IDs let the evaluator check. On **Heavy traffic**, show that four vans are the smallest tested fleet to finish within 180 minutes. |
| 8:00–9:00 | Speaker 5, slides 10–11 | Route sheets and timestamps make runs replayable. Stocks and traffic are synthetic, and local search can miss better assignments. Describe how observed demand and measured loading times would change the inputs. |
| 9:00–9:30 | Speaker 1, slide 12 | Show the verified source link and open the floor for questions. |

The manual closure demonstrates the planner's response to a new event. In the shared benchmark, event times come from the case file and the evaluator checks the submitted path.
