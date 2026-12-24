# Decisions

## Machine this was built on

Detected 2026-12-24: Windows 11 Enterprise (build 26200), Ryzen 5 7600X (6 cores, 12 threads),
32 GB RAM, Radeon RX 9070 XT 16 GB (driver 32.0.31041.1004), Docker Desktop 4.103.0 on WSL2
(16 GB available to containers), Ollama 0.40.25 on the host.

## Choices

| Choice | Reason |
|---|---|
| Next.js route handler as the API proxy, not `rewrites` | The API address is read at run time, streams pass through, and closing the page cancels the request |
| Response compression off in Next.js | Compression buffers streamed answers |
| Postgres 18 with pgvector 1.0.0 | Current stable release, and has `hnsw.iterative_scan` |
| Migrations run when the `api` container starts | One command starts a clean clone. The worker waits for the API to be healthy |
| ESLint 9 and TypeScript 6.0 | `eslint-config-next` 16 and its plugins do not support ESLint 10 or TypeScript 7 yet |
| Schibsted Grotesk for the interface, Literata for answers and sources | Literata was drawn for long reading on screens. The switch of typeface separates the tool from the text |
| Highlighter pink as the only accent | It always means "this came from your source" |
| Ports are published on 127.0.0.1 only | The app is for one computer, so nothing is exposed to the network |
| `clock_timestamp()` for `created_at` | Rows saved in one transaction keep their order |
| Tests use one database and one Redis index per pytest worker | They can run in parallel without affecting each other |
| A chunk never crosses a PDF page | The page on a citation is always exact. The cost is some shorter chunks |
| Uploads send the raw file as the request body | The size limit applies while the file is arriving, not after it is stored. The name travels in a header |
| Vector and keyword search run as two queries, fused in Python | Fusion can be unit-tested and explained on its own, and Phase 2 can switch each part on and off |
| Token counts are estimated from characters and words | No tokenizer to ship per model. The estimate errs high, and prompt budgets leave room |
| Generation runs in its own task | A closed page cancels the model at once, and the partial answer is still saved |
| Anything but a PDF is served as `text/plain` | An uploaded HTML file can never run in the app's origin |
| Phase 1 started before CI ran on GitHub | Approved by the project owner on 2026-12-24, because the repository did not exist yet |
| Hybrid search is the default | Same answer score as vector search (38/40), but it refused all 10 unanswerable questions and wrongly refused none. The lead is within noise |
| Reranking is off | It took search from 27 to 195 ms (median) and answers fell from 38/40 to 36/40. The code stays, so the evaluation can compare it |
| Similarity threshold 0.40 | It blocks no answerable question. 0.45 blocked one. It was tuned on the questions it is measured on |
| `qwen3:14b` stays the default model | `qwen3:8b` scored 37/40 and wrongly refused 2/40. It is the documented choice for smaller GPUs and the fallback if the main model is missing |
| Equal keyword scores are ordered by position and text | Ordering by random id made the evaluation change between runs |
| The database clock decides which cards are due | The app and database clocks differ slightly, so new cards were briefly "not due" |
| Flashcards use the SM-2 method | Simple, well known and easy to test. No extra dependency |
| The graph is built when the user asks, per document | It takes a few seconds of GPU time per passage, which would delay every upload |
| Entities merge at 0.92 similarity, and never when their numbers differ | Codes such as TG-114 and TG-208 look alike to an embedding model |
| Graph positions come from d3-force and are computed once | React Flow draws but does not arrange. A still picture is easier to read |
| Research runs in the worker and the page polls it | It survives a closed tab. A step list does not need streaming |
| The demo command makes its own account with a random password | No fixed password ships with the project |
| Models load when the API starts | The first question after a cold start took 29 s |
| Private access goes through Tailscale Serve, not a public deployment | Documents and models stay on the owner's computer, at no cost. Chosen by the project owner on 2026-12-25 |
| The public demo is a static recording on GitHub Pages | Always online and free, and no stranger uses the owner's computer. Answers, sources and timing were recorded from the real app, and the page says it is a recording |
