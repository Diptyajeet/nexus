# NEXUS: project brief for Claude Code

NEXUS is a local-first knowledge workspace. A user uploads PDFs, notes and code, asks questions about them, and gets streamed answers whose citations open the exact source page. It is a portfolio project, so working features, measured quality and a polished interface matter more than feature count.

## 1. How to work

1. Read this whole file, then create a short `CLAUDE.md` (under 80 lines) with the run, test and lint commands, the repo layout, and the rules in section 2. Keep it current.
2. Build the phases in section 9 in order. Do not start a phase until every "Done when" item of the previous one passes.
3. Do not stop to ask questions about details. Choose the simplest option that fits this brief and record it in `docs/DECISIONS.md` with a one-line reason.
4. Stop and report only if you need a credential, a paid service, admin rights or a system driver change, or would delete data you did not create.
5. Keep `docs/PROGRESS.md` updated with what is done, what is next and any known problems, so a new session can resume from it.
6. Use current stable versions of dependencies, check their docs when unsure of an API, and commit lockfiles.

## 2. Rules

- **Git attribution:** never add Claude as a contributor. No `Co-Authored-By` lines and no "Generated with" text in commits, pull requests or merges. Before the first commit, turn attribution off in `.claude/settings.json` (check the current docs for the setting), then inspect the first commit with `git log -1 --format=full`.
- Make small commits with clear messages. Do not push or create a remote unless asked.
- Never commit secrets, uploads or model files. Provide `.env.example`.
- Never invent benchmark numbers, test results or screenshots. If something was not measured, say so.
- Never weaken or delete a test just to make it pass.
- No paid API is required for any feature.

## 3. Hardware and local AI

**GPU:** AMD Radeon RX 9070 XT, 16 GB VRAM, RDNA 4 (`gfx1201`). **OS and system RAM:** detect these first and record them in `docs/DECISIONS.md`.

- This is an AMD card. Do not use CUDA packages, `nvidia-smi` or the NVIDIA container toolkit.
- Run Ollama **directly on the host**, not in Docker. Containers reach it through `OLLAMA_BASE_URL`, by default `http://host.docker.internal:11434`. On Linux, add `extra_hosts: ["host.docker.internal:host-gateway"]` and make sure Ollama listens on an address the containers can reach, without exposing it to the wider network.
- **Linux:** Ollama lists this card as supported and needs the AMD ROCm v7 driver.
- **Windows:** Ollama's ROCm table did not list this card when this brief was written. Use the current official Ollama release with an up-to-date AMD driver, and let it use its Vulkan backend if ROCm does not pick up the card. Do not install unofficial Ollama builds.
- **Check it:** load the chat model, send a prompt, then run `ollama ps`. It should report 100% GPU. If it does not, continue on CPU with a smaller model, and record the problem in `docs/PROGRESS.md`.

| Job | Default | Notes |
|---|---|---|
| Chat | `qwen3:14b` | About 9 GB at 4-bit, leaving room for context. Turn thinking off for normal chat |
| Embeddings | `bge-m3` through Ollama | 1024 dimensions |
| Reranking | Small cross-encoder through FastEmbed (ONNX) | Runs on CPU, so it uses no VRAM and avoids PyTorch |
| Fallback chat | `qwen3:8b` | For low memory or CPU |

- Confirm these tags exist before pulling. If a better model that fits in 16 GB is available, compare it in Phase 2 rather than swapping it in on reputation.
- Set the context length explicitly (start at 8192). Ollama can silently truncate prompts that exceed it.
- Put all model names in config. Limit concurrent chat generations to 1 by default.

## 4. Stack

| Layer | Choice |
|---|---|
| Web | Next.js (App Router), TypeScript strict, Tailwind CSS, shadcn/ui, Motion |
| API | FastAPI, Pydantic, SQLAlchemy 2 async, Alembic |
| Data | PostgreSQL with pgvector 0.8 or later |
| Jobs | Redis + arq |
| PDF | pdfplumber for extraction, pdf.js for viewing |
| Streaming | Server-Sent Events |
| Python tooling | uv, Ruff, mypy, pytest |
| Web tooling | pnpm, ESLint, Vitest, Playwright |
| Infrastructure | Docker Compose, GitHub Actions |

Do not add Qdrant, MinIO, Prisma, LangChain or WebSockets. Write the RAG pipeline directly, so its author can explain every step in an interview.

## 5. Repository layout

```text
nexus/
  CLAUDE.md
  README.md
  docker-compose.yml        # db, redis, api, worker, web
  .env.example
  apps/
    web/
    api/
      app/
        api/                # routes only, no business logic
        core/               # config, auth, db, logging
        models/
        ingestion/          # extract, chunk, embed
        retrieval/          # search, fusion, rerank
        generation/         # prompts, streaming, citations
        providers/          # ChatProvider, EmbeddingProvider
        workers/
      migrations/
      tests/
  evals/                    # corpus, questions, runner, results
  docs/
```

## 6. Data model

Use UUID keys and `created_at` on every table.

| Table | Main columns |
|---|---|
| `users` | email (unique), password_hash |
| `sessions` | user_id, token_hash, expires_at |
| `documents` | user_id, title, mime, storage_path, file_hash, status, error, page_count |
| `chunks` | document_id, user_id, ordinal, text, page_start, page_end, heading, token_count, embedding `vector(1024)`, embedding_model, tsv (generated) |
| `conversations` | user_id, title |
| `messages` | conversation_id, role, content, status, model, latency_ms |
| `citations` | message_id, chunk_id, marker, document_title, page, quoted_text |

- `documents` is unique on `(user_id, file_hash)`. Status is `queued`, `processing`, `ready` or `failed`.
- `citations` keeps its own copy of the title, page and text. If a document is deleted, set `chunk_id` to null so old answers still make sense.
- Index `embedding` with HNSW (cosine), `tsv` with GIN, and `user_id` with a B-tree.
- Changing the embedding model requires re-embedding everything. Provide a command for it, and never compare vectors from different models.

## 7. RAG pipeline

### Ingestion (worker)

1. Validate file type by content as well as extension. Default limit is 50 MB. Accept PDF, Markdown, plain text and common code files.
2. Store the file under a generated name, never the uploaded name.
3. Extract text and keep page numbers. For a PDF with no extractable text, mark it `failed` with a message that scanned PDFs are not supported yet.
4. Split on headings and paragraphs into about 500 tokens with 10-15% overlap. Split code by function or class, falling back to lines.
5. Embed in batches, then save all chunks and set the status to `ready` in one transaction.
6. Make jobs safe to retry: a second run must not create duplicate chunks.

### Retrieval

1. Run vector search and keyword search, taking the top 30 from each, always filtered by `user_id`.
2. Merge with Reciprocal Rank Fusion, `k = 60`.
3. Rerank the top 20 and keep the best 6-8 within the token budget.
4. For follow-up questions, first rewrite the question so it stands alone.

Starting query:

```sql
WITH q AS (
  SELECT replace(plainto_tsquery('english', :query)::text, '&', '|')::tsquery AS ts
),
vec AS (
  SELECT id, row_number() OVER (ORDER BY dist) AS r
  FROM (
    SELECT id, embedding <=> CAST(:embedding AS vector) AS dist
    FROM chunks
    WHERE user_id = :user_id
    ORDER BY dist
    LIMIT 30
  ) v
),
kw AS (
  SELECT id, row_number() OVER (ORDER BY score DESC) AS r
  FROM (
    SELECT c.id, ts_rank_cd(c.tsv, q.ts) AS score
    FROM chunks c, q
    WHERE c.user_id = :user_id AND c.tsv @@ q.ts
    ORDER BY score DESC
    LIMIT 30
  ) k
)
SELECT id,
       coalesce(1.0 / (60 + vec.r), 0) + coalesce(1.0 / (60 + kw.r), 0) AS score
FROM vec FULL OUTER JOIN kw USING (id)
ORDER BY score DESC
LIMIT 20;
```

- Keyword terms are joined with OR on purpose. With AND, a full-sentence question often matches nothing.
- Filtering can make HNSW return too few rows, so test `hnsw.iterative_scan`.
- This is PostgreSQL full-text ranking, not BM25. Do not call it BM25 in the README.

### Generation and citations

1. Send the numbered chunks and instruct the model to cite `[n]` after each claim, use only the sources, and say when they do not contain the answer.
2. If retrieval finds nothing relevant, say so without calling the model. Set that threshold from Phase 2 data.
3. Stream SSE events: `sources`, `token`, `done`, `error`. Support cancelling, and save partial answers with a matching status.
4. After generation, remove any `[n]` that does not match a supplied chunk, and save the valid ones as citations. This proves that a source exists, not that it supports the claim, so faithfulness is measured separately.
5. Treat uploaded text as untrusted data. Delimit it clearly in the prompt, and never let it trigger tools or change instructions. Render model output as sanitized Markdown.

## 8. Security, interface and quality

**Security**

- Email and password login with Argon2 hashing. Use random session tokens in `HttpOnly`, `SameSite=Lax` cookies, with only their hashes stored.
- Check ownership on every document, chunk, conversation and file route. Return 404 for another user's item.
- Rate-limit login, upload and chat. Do not log document text or prompts by default.

**Interface**

- The main screen has three panes: library, conversation and source viewer. Clicking a citation opens the page and highlights the passage when it can be located.
- Make it visually distinctive: a deliberate type pairing, one strong accent colour, and dark and light themes. Avoid the default shadcn look, purple gradients and generic hero cards.
- Use motion to explain change, such as a citation leading into its source. Respect `prefers-reduced-motion`.
- Design the empty, loading, processing, failed and Ollama-offline states.
- Support keyboard use, visible focus, WCAG AA contrast and phone widths.

**Tests**

- Unit tests: chunking, fusion, citation parsing, permissions.
- Integration tests: a real Postgres with pgvector.
- End-to-end test: sign up, upload, ask, click a citation.
- CI has no GPU, so use deterministic fake providers there. Keep real-model tests in a separate command.

## 9. Phases

### Phase 0: Foundation

Repo, Compose, database migrations, login, health checks, CI, provider interfaces, Ollama GPU check.

**Done when:**
- `docker compose up` starts everything from a clean clone after copying `.env.example`.
- The health page shows the database, Redis and Ollama status.
- CI passes.

### Phase 1: Core RAG

Upload, ingestion, hybrid retrieval, streamed chat, citations, source viewer.

**Done when:**
- A 100-page PDF processes in the background while the app stays responsive.
- Clicking a citation opens the correct page.
- A question the documents cannot answer gets an honest "not found".
- Tests prove one user cannot reach another user's data.
- The end-to-end test passes.

### Phase 2: Evaluation

- Build a small corpus of openly licensed or original documents, and record each licence.
- Write 50 questions with the correct source passages, including at least 8 that cannot be answered. Label passages by document and quoted text rather than chunk ID, so labels survive changes to chunking.
- Measure Recall@8, MRR, faithfulness, correct refusals and latency.
- Compare vector only, hybrid, and hybrid with reranking.
- An automated judge using a small local model is unreliable. Save its verdicts for review, and label them as automated.

**Done when:** one command reproduces the results table in `evals/results/`, and the default settings are chosen from it. If reranking does not help, turn it off and say so.

### Phase 3: Study tools

Document summaries and flashcards with source links, spaced-repetition review, and Markdown export. Validate model output against a JSON schema and retry once if it fails.

**Done when:** every flashcard links to its source, and review progress survives a restart.

### Phase 4: Knowledge graph

Extract entities and relationships per chunk in the background. Merge duplicates by normalized name and embedding similarity, and keep the evidence for each link. Show the graph with React Flow, limited to a readable neighbourhood around the selected item.

**Done when:** clicking a relationship shows the passage it came from, and the graph stays smooth with 300 visible nodes.

### Phase 5: Research mode

A fixed sequence: plan, retrieve, critique, write. Allow at most 2 retrieval rounds, with a time limit and a cancel button. Show each step's progress. It searches the user's documents only.

**Done when:** it produces a cited report, always stops within its limits, and is compared with normal chat on 10 complex questions.

### Phase 6: Portfolio finish

Analytics page (documents, topics, review progress, retrieval latency), sample data with a demo command, and a README with the architecture diagram, real evaluation results, real screenshots, limitations and setup steps for AMD GPUs.

**Done when:** a stranger can run the project using only the README.

## 10. Out of scope

Offline sync, custom workflows, document version comparison, OCR, team sharing, billing, mobile apps and cloud deployment. List them under "Future work" in the README, and do not build partial versions.

## 11. Start here

1. Detect the OS, RAM, Docker, Ollama and GPU status.
2. Create `CLAUDE.md`, `docs/DECISIONS.md` and `docs/PROGRESS.md`.
3. Turn off git attribution.
4. Build Phase 0.
