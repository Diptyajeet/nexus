# Progress

## Phase 0: Foundation

| Done when | State |
|---|---|
| `docker compose up` starts everything from a clean clone | Passed 2026-12-24, in a fresh clone on separate ports |
| Health page shows database, Redis and Ollama | Passed 2026-12-24 |
| CI passes | Not run on GitHub yet: waiting for the repository address. API and web checks pass locally |

GPU check, 2026-12-24: `qwen3:14b` with an 8192 context, `ollama ps` reported 100% GPU (10 GB).
One 151-token answer ran at 56.9 tokens per second. That is a single run, not a benchmark.

## Next

- Push to GitHub and confirm CI, then Phase 1

## Known problems

- None
