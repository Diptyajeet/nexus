# Evaluation results

Run on 2026-12-24 18:02 UTC. 50 questions (10 unanswerable), 10 documents. Chat and judge: `qwen3:14b`. Embeddings: `bge-m3`. Reranker: `Xenova/ms-marco-MiniLM-L-6-v2` on the CPU. Similarity threshold: 0.4.

| Measure | `vector` | `hybrid` | `hybrid_rerank` |
|---|---|---|---|
| Recall@8 | 1.000 | 1.000 | 0.975 |
| Recall@3 | 0.988 | 0.912 | 0.963 |
| MRR | 0.933 | 0.900 | 0.917 |
| Retrieval latency, median | 27 ms | 27 ms | 195 ms |
| Retrieval latency, p95 | 39 ms | 40 ms | 329 ms |
| Answers with the expected facts | 38/40 (95%) | 38/40 (95%) | 36/40 (90%) |
| Unanswerable questions refused | 9/10 (90%) | 10/10 (100%) | 10/10 (100%) |
| Answerable questions wrongly refused | 1/40 (2%) | 0/40 (0%) | 1/40 (2%) |
| Answers with at least one citation | 40/40 (100%) | 39/40 (98%) | 38/39 (97%) |
| Claims judged supported (automated) | 57/58 (98%) | 59/59 (100%) | 56/57 (98%) |
| First token, median | 525 ms | 503 ms | 748 ms |
| Full answer, median | 968 ms | 932 ms | 1291 ms |
| Full answer, p95 | 1588 ms | 1624 ms | 2254 ms |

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
- `Claims judged supported` comes from a small local model, the same one that wrote the answers. It is unreliable, so treat it as a pointer. Every verdict is in the `-judgements.jsonl` file for review.
