# Evaluation results

Run on 2026-12-24 18:08 UTC. 50 questions (10 unanswerable), 10 documents. Chat: `qwen3:8b`. Judge: `qwen3:14b`. Embeddings: `bge-m3`. Reranker: `Xenova/ms-marco-MiniLM-L-6-v2` on the CPU. Similarity threshold: 0.4.

| Measure | `hybrid` |
|---|---|
| Recall@8 | 1.000 |
| Recall@3 | 0.912 |
| MRR | 0.900 |
| Retrieval latency, median | 30 ms |
| Retrieval latency, p95 | 58 ms |
| Answers with the expected facts | 37/40 (92%) |
| Unanswerable questions refused | 10/10 (100%) |
| Answerable questions wrongly refused | 2/40 (5%) |
| Answers with at least one citation | 38/38 (100%) |
| Claims judged supported (automated) | 56/56 (100%) |
| First token, median | 342 ms |
| Full answer, median | 639 ms |
| Full answer, p95 | 1270 ms |

## Similarity threshold

The best cosine similarity for each question, which decides whether the model is called at all.

- Answerable: lowest 0.440, median 0.605
- Unanswerable: median 0.543, highest 0.636

| Threshold | Answerable blocked | Unanswerable blocked |
|---|---|---|
| 0.35 | 0/40 | 2/10 |
| 0.40 | 0/40 | 2/10 |
| 0.45 | 1/40 | 3/10 |
| 0.50 | 3/40 | 3/10 |
| 0.55 | 11/40 | 6/10 |
| 0.60 | 20/40 | 7/10 |

## How to read this

- One run on one computer. With 40 answerable questions, one question moves a score by 2.5 points.
- `Expected facts` is a plain text match against the labelled facts.
- `Claims judged supported` comes from a small local model, not from a person. It is unreliable, so treat it as a pointer. Every verdict is in the `-judgements.jsonl` file for review.
