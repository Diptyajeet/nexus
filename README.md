# NEXUS

Ask your documents questions, and open the exact page behind every answer. NEXUS runs on your own
computer: the documents, the database and the language model never leave it, and no paid API is needed.

**[Try the recorded demo](https://diptyajeet.github.io/nexus/)**: replay real answers and open their sources. The app itself
runs on your computer, so the demo cannot take your own questions.

![A question, its cited answer, and the highlighted source page](docs/images/ask.png)

## What it does

- **Ask**: add PDFs, Markdown, text or code. Answers stream in with numbered citations, and each one
  opens its page with the passage highlighted. If your documents do not hold the answer, it says so.
- **Review**: summaries and flashcards made from a document, each linked to its page, with spaced
  repetition and Markdown export.
- **Graph**: people, places and things, and how they connect. Every link shows the passage behind it.
- **Research**: plans, searches, checks what is missing, searches at most once more, and writes a
  cited report. It has a time limit and a stop button.
- **Activity**: documents, topics, review progress and search times ([screenshot](docs/images/activity.png)).

| | |
|---|---|
| ![Flashcards](docs/images/review.png) | ![Knowledge graph](docs/images/graph.png) |
| ![Research report](docs/images/research.png) | ![Dark theme](docs/images/dark.png) |

## Set it up

You need [Docker](https://docs.docker.com/get-started/get-docker/), [Ollama](https://ollama.com/download)
and about 25 GB of free disk space. A GPU with 12 GB or more is best for the default model.

1. Install Ollama **on the computer itself, not in Docker**, start it, and fetch the models (about 10 GB):

   ```sh
   ollama pull qwen3:14b
   ollama pull bge-m3
   ```

2. Get the code and start everything:

   ```sh
   git clone https://github.com/Diptyajeet/nexus.git
   cd nexus
   cp .env.example .env
   docker compose up -d --build --wait
   ```

3. Open <http://localhost:3000/health>. Every row should say "Working". Then go to
   <http://localhost:3000> and create an account. It exists only on your computer.

4. To start with sample data, run this. It takes a minute or two and prints a sign-in:

   ```sh
   docker compose --profile demo run --rm demo
   ```

With less than 12 GB of video memory, or no GPU, run `ollama pull qwen3:8b` and set
`CHAT_MODEL=qwen3:8b` in `.env`. To try the interface with no model at all, set `PROVIDER=fake`.

### AMD GPUs

NEXUS was built on a Radeon RX 9070 XT (16 GB) under Windows 11.

- **Windows**: install the current AMD Adrenalin driver and the official Ollama release. Nothing else.
- **Linux**: Ollama needs the AMD ROCm v7 driver. Containers reach Ollama through the Docker bridge, so
  it must listen there: run `sudo systemctl edit ollama.service`, add
  `Environment="OLLAMA_HOST=172.17.0.1:11434"` under `[Service]`, and restart it. Avoid `0.0.0.0`,
  which opens Ollama to your whole network. These Linux steps were not tested for this project.
- **Check it**: ask NEXUS something, then run `ollama ps`. It should say `100% GPU`. If it does not,
  update the driver, close other programs that use video memory, or use `qwen3:8b`.
- You do not need CUDA or `nvidia-smi`. Those are for NVIDIA cards.

### Use it from your phone or laptop

[Tailscale](https://tailscale.com/download) can share NEXUS with your own devices without making it public.
Install it on this computer and on the device, sign in to both with the same account, then run:

```sh
tailscale serve --bg http://127.0.0.1:3000
```

It prints a private HTTPS address and may first ask you to turn on HTTPS certificates. Those list the
computer's Tailscale name in a public log. Do not use Tailscale Funnel: it makes NEXUS public, and anyone
who can open NEXUS can create an account. The computer must be on and awake. To stop sharing, run
`tailscale serve --https=443 off`.

## How it works

```mermaid
flowchart LR
  B[Browser] --> W[Next.js]
  W -->|"/api, streamed"| A[FastAPI]
  A --> P[(PostgreSQL + pgvector)]
  A --> R[(Redis)]
  R --> K[arq worker]
  K --> P
  A --> O[Ollama on the host]
  K --> O
```

**Adding a document.** The worker extracts text with its page numbers, splits it at headings and
paragraphs into chunks of about 500 tokens, embeds them and saves everything in one transaction. A chunk
never crosses a page, so the page on a citation is always exact.

**Answering.** Vector search (pgvector HNSW) and PostgreSQL full-text search each return 30 chunks,
always filtered by user. Reciprocal Rank Fusion merges them, and the best 8 go to the model as numbered
sources. If nothing is similar enough, NEXUS says so without calling the model. Markers that match no
source are removed afterwards. That proves a cited source exists. It does not prove that the source
supports the claim, so faithfulness is measured separately.

There is no RAG framework. The pipeline is in [`ingestion`](apps/api/app/ingestion),
[`retrieval`](apps/api/app/retrieval) and [`generation`](apps/api/app/generation), and the reasons for
each choice are in [`docs/DECISIONS.md`](docs/DECISIONS.md).

**Security.** Argon2 password hashes, random session tokens stored only as hashes, ownership checks on
every route, rate limits, and ports open to this computer only. Uploaded text is treated as untrusted:
it is fenced off in the prompt, cannot trigger anything, and is never served as HTML.

## Measured results

All numbers come from one run on 24 December 2026, on a Radeon RX 9070 XT (16 GB) and a Ryzen 5 7600X.
The test set is 10 original documents and 50 questions, 10 of which the documents cannot answer. With 40
answerable questions, one question moves a score by 2.5 points, so small gaps mean little.

| `qwen3:14b`, `bge-m3` | Vector only | **Hybrid (default)** | Hybrid + reranker |
|---|---|---|---|
| Right passage in the top 8 (Recall@8) | 1.000 | **1.000** | 0.975 |
| Right passage in the top 3 (Recall@3) | 0.988 | **0.912** | 0.963 |
| Mean reciprocal rank | 0.933 | **0.900** | 0.917 |
| Search time, median / 95th percentile | 27 / 39 ms | **27 / 40 ms** | 195 / 329 ms |
| Answers containing the expected facts | 38/40 | **38/40** | 36/40 |
| Unanswerable questions refused | 9/10 | **10/10** | 10/10 |
| Answerable questions wrongly refused | 1/40 | **0/40** | 1/40 |
| Claims judged supported by their source\* | 57/58 | **59/59** | 56/57 |
| First word / full answer, median | 0.5 / 1.0 s | **0.5 / 0.9 s** | 0.7 / 1.3 s |

\* Judged by `qwen3:14b` itself, not by a person, so treat it as a pointer.

What these decided:

- **Hybrid search is the default, narrowly.** Vector search alone ranked passages slightly better. Hybrid
  refused every unanswerable question and wrongly refused none, but that lead is one question each way.
- **The reranker is off.** It made search about seven times slower and answers no better.
- **The 14B model stays the default.** `qwen3:8b` found the facts in 37/40 answers and wrongly refused 2/40,
  but it was faster (0.6 s per answer) and is a good choice for smaller GPUs.
- **The "not found" threshold is 0.40.** It was chosen on these same questions, so it may be less accurate
  on yours. It catches only 2 of the 10 unanswerable questions. The model itself refuses the rest.

**Research mode against normal chat**, on 10 questions that need several passages:

| | Normal chat | Research mode |
|---|---|---|
| Expected facts found | 47/54 (87%) | 51/54 (94%) |
| Questions with every fact | 6/10 | 7/10 |
| Time, median / slowest | 2.3 / 3.7 s | 5.9 / 9.6 s |

**Other checks:** a 100-page PDF was ready in 20 seconds while the library kept answering in under 10 ms. The
graph kept to 17 ms per frame while panning 300 items and 420 links.

Run them yourself. Results go to [`evals/results`](evals/results), with every answer and verdict:

```sh
docker compose --profile evals run --rm evals
docker compose --profile evals run --rm --entrypoint "python /evals/research.py" evals
```

## Limitations

- Scanned PDFs are rejected, because there is no text recognition (OCR).
- Keyword search uses English word forms. Other languages rely on vector search.
- The model can still misread a source. Open the citation when it matters.
- Tables and multi-column PDFs are read as plain lines, so their structure can be lost.
- One answer is generated at a time by default. Building a graph takes a few seconds per passage.
- Graph links are written by the model. Some are clumsy or point the wrong way, so check the passage. When
  many items meet in one spot, link labels can overlap.
- Research mode never needed its second search in the evaluation, so only automated tests cover it.
- Very long documents are sampled evenly for summaries and flashcards, not read in full.
- The evaluation corpus is small and was written for this project, so expect different scores on yours.

## Development

Commands for tests, linting and migrations are in [`CLAUDE.md`](CLAUDE.md). Tests use a real Postgres and
Redis with deterministic fake models, so they need no GPU.

After changing `EMBEDDING_MODEL`, run `docker compose exec api python -m app.ingestion.reembed`.
Vectors from different models are never compared.

## Future work

Offline sync, custom workflows, document version comparison, OCR, team sharing, billing, mobile apps
and cloud deployment.
