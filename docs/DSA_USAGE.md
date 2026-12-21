# Data structures & algorithms in CAMS

All structures are hand-written in `backend/app/dsa/` (no `sorted()`, `bisect` or `heapq`). The table shows where
each one is actually used.

| Structure / algorithm | File | Used in | Endpoint / feature | Complexity |
|---|---|---|---|---|
| Merge sort | `sorting.py` | `services/academy_service.py` (`_build_trial_queue`), `services/dsa_service.py` | order of the trial queue; sorted jersey list | O(n log n) time, O(n) space |
| Binary search | `binary_search.py` | `services/dsa_service.py::lookup_player_by_jersey` | `GET /api/v1/players/lookup?jersey_number=` | O(log n) per lookup (after the O(n log n) sort) |
| Linear search | `linear_search.py` | `services/dsa_service.py::search_players` | `GET /api/v1/players/search?q=` | O(n) |
| FIFO queue (`TrialQueue`) | `trial_queue.py` | `academy_service.get_trial_queue / take_next_trial` | `GET /api/v1/trials/queue`, `POST /api/v1/trials/queue/next`, queue position in `GET /trials` | enqueue / dequeue O(1) |
| Circular queue | `practice_circular_queue.py` | `dsa_service.session_rotation` | `GET /api/v1/training/sessions/{id}/rotation` (station rotation) | enqueue / dequeue / rotate O(1) |
| Stack (`ScoringUndoStack`) | `scoring_stack.py` | scoring undo | `POST /api/v1/matches/{id}/undo` | push / pop O(1) |
| Hash map | `stats_hashmap.py` | `scoring_service` batting / bowling aggregates | `GET /api/v1/matches/{id}/scorecard` | average O(1) put/get |
| Priority queue (heap) | `notification_pq.py` | `services/dsa_service.py::notifications_by_priority` | `GET /api/v1/notifications` (HIGH first, newest first inside a priority) | insert / extract O(log n) |
| Knockout bracket (binary tree) | `tournament_tree.py` | `scoring_service` | `GET /api/v1/tournaments/{id}/bracket` | build O(n), advance O(log n) |

The dashboard has a small **DSA tools** page (Owner, Branch Manager, Coach) that calls the first five endpoints.

## Notes
* **Trial queue order** is first-come-first-served: merge sort on `(application_date, application_id)` fills a `TrialQueue`.
  `queue/next` moves the front application to `UNDER_EVALUATION` with a conditional update, so two coaches pressing
  the button at the same time never get the same applicant.
* **Jersey lookup** sorts the branch players by jersey number with merge sort, then binary searches; if several
  players share a number (different teams) the result widens left and right from the hit.
* **Search** is a plain linear scan on name / email: fine for academy-sized lists and needs no sorted input.
* `binary_search_range` is a linear scan that stops early; it is not used by any endpoint.

## Tests
`backend/tests/test_dsa_units.py` has unit tests for every module (no database needed) and
`backend/tests/test_bookings_and_dsa.py` tests the DSA endpoints end to end.
