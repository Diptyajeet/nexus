# NEXUS

Local-first RAG workspace: upload documents, ask questions, open the page behind each citation.
The full brief is `docs/BRIEF.md`. Resume from `docs/PROGRESS.md`. Choices go in `docs/DECISIONS.md`.

## Commands

```sh
cp .env.example .env && docker compose up -d --build --wait   # app on http://localhost:3000
docker compose --profile demo run --rm demo     # sample data and a sign-in
docker compose --profile evals run --rm evals   # evaluation, needs Ollama (--retrieval-only for search)

# apps/api (tests need: docker compose up -d db redis)
uv sync
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest -n 4 -m "not ollama"    # real Postgres and Redis, fake models
uv run pytest -m ollama               # real models, needs Ollama
uv run alembic revision --autogenerate -m "what changed"

# apps/web
pnpm install
pnpm typecheck && pnpm lint && pnpm test
pnpm e2e                              # needs the stack running with PROVIDER=fake
```

## Layout

- `apps/api/app/api`: routes only, no business logic
- `apps/api/app/{core,models,ingestion,retrieval,generation,study,graph,research,providers,workers}`: the logic
- `apps/api/migrations`, `apps/api/tests`
- `apps/web`: Next.js. The browser calls `/api/*`, and `app/api/[...path]/route.ts` passes it to FastAPI
- `site`: the public demo page. It replays recorded answers, and `.github/workflows/pages.yml` publishes it
- `evals`: corpus, questions, runner, results

## Rules

- Never add Claude as a contributor: no `Co-Authored-By` lines and no "Generated with" text in
  commits, pull requests or merges.
- Small commits with clear messages. Push only when the user asks.
- Never commit secrets, uploads or model files. Keep `.env.example` current.
- Never invent benchmark numbers, test results or screenshots. If something was not measured, say so.
- Never weaken or delete a test just to make it pass.
- No feature may need a paid API.
- AMD GPU: no CUDA packages, no `nvidia-smi`. Ollama runs on the host, not in Docker.
- Do not add Qdrant, MinIO, Prisma, LangChain or WebSockets.
- Every query on user data filters by `user_id`. Another user's item returns 404.
- Do not log document text or prompts.
- Build the phases in order. A phase is finished only when each "Done when" item is checked.
