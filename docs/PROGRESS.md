# Progress

## Phase 0: Foundation

| Done when | State |
|---|---|
| `docker compose up` starts everything from a clean clone | Passed 2026-12-24, in a fresh clone on separate ports |
| Health page shows database, Redis and Ollama | Passed 2026-12-24 |
| CI passes | Passed 2026-12-24 on GitHub, all three jobs, [first run](https://github.com/Diptyajeet/nexus/actions/runs/51643659379) |

GPU check, 2026-12-24: `qwen3:14b` with an 8192 context, `ollama ps` reported 100% GPU (10 GB).

## Phase 1: Core RAG

| Done when | State |
|---|---|
| A 100-page PDF processes in the background while the app stays responsive | Passed: ready in 20.1 s. 79 library requests made meanwhile took 7 ms median, 9 ms at most |
| Clicking a citation opens the correct page | Passed: end-to-end test, and page 73 of the 100-page PDF with real models |
| An unanswerable question gets an honest "not found" | Passed: both by the similarity threshold and by the model itself |
| Tests prove one user cannot reach another user's data | Passed: `test_one_user_cannot_reach_another_users_data` |
| The end-to-end test passes | Passed locally with fake models |

## Phase 2: Evaluation

| Done when | State |
|---|---|
| One command reproduces the results table | Passed: `docker compose --profile evals run --rm evals` |
| Defaults are chosen from it, and reranking is off if it does not help | Passed: hybrid, no reranker, threshold 0.40. See `docs/DECISIONS.md` |

## Phase 3: Study tools

| Done when | State |
|---|---|
| Every flashcard links to its source | Passed: tests, and all 12 demo cards |
| Review progress survives a restart | Passed: same progress after `docker compose restart` |

## Phase 4: Knowledge graph

| Done when | State |
|---|---|
| Clicking a relationship shows its passage | Passed: with the real model on the demo data |
| Smooth with 300 visible nodes | Passed: median frame 16.7 ms while panning, 420 links |

## Phase 5: Research mode

| Done when | State |
|---|---|
| Produces a cited report | Passed: end-to-end test and real model |
| Always stops within its limits | Passed: tests for the round limit, the time limit and cancelling |
| Compared with normal chat on 10 complex questions | Passed: 51/54 facts against 47/54, see `evals/results/research.md` |

## Phase 6: Portfolio finish

| Done when | State |
|---|---|
| A stranger can run the project using only the README | Passed 2026-12-24 on the build machine: fresh clone, empty volumes, README steps, demo data, then a cited answer in the browser. CI also starts it on a clean Linux machine with fake models. Not yet tried with real models on another computer: Docker reused cached layers and the models were already downloaded |

## Next

Every phase is done. Ideas for later are under "Future work" in the README.

## Known problems

- Graph links come from the model, and some are clumsy ("keepers kept blankets"). Labels can overlap.
- The second research round never ran with the real model. Only scripted tests cover it.
- Evaluation question q13 is badly worded ("kept"). It was left as it is, so the scores are not tuned.
- The Linux setup steps in the README are untested.

- The first question after a cold start waited 29 s for models to load. They now load when the API
  starts, but a question asked within the first half minute still waits.
