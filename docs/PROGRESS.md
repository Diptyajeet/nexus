# Progress

## Phase 0: Foundation

| Done when | State |
|---|---|
| `docker compose up` starts everything from a clean clone | Passed 2026-12-24, in a fresh clone on separate ports |
| Health page shows database, Redis and Ollama | Passed 2026-12-24 |
| CI passes | Not run on GitHub yet: waiting for the repository address. The same checks pass locally |

GPU check, 2026-12-24: `qwen3:14b` with an 8192 context, `ollama ps` reported 100% GPU (10 GB).

## Phase 1: Core RAG

| Done when | State |
|---|---|
| A 100-page PDF processes in the background while the app stays responsive | Passed: ready in 20.1 s. 79 library requests made meanwhile took 7 ms median, 9 ms at most |
| Clicking a citation opens the correct page | Passed: end-to-end test, and page 73 of the 100-page PDF with real models |
| An unanswerable question gets an honest "not found" | Passed: both by the similarity threshold and by the model itself |
| Tests prove one user cannot reach another user's data | Passed: `test_one_user_cannot_reach_another_users_data` |
| The end-to-end test passes | Passed locally, 3 of 3, with fake models |

## Known problems

- The first question after a cold start waited 29 s for models to load. They now load when the API
  starts, but a question asked within the first half minute still waits.
