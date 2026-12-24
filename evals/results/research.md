# Research mode compared with normal chat

Run on 2026-12-24 18:10 UTC. 10 complex questions, model `qwen3:14b`. Research used a second retrieval round on 0 of them.

| Measure | Normal chat | Research mode |
|---|---|---|
| Expected facts found | 47/54 (87%) | 51/54 (94%) |
| Questions with every expected fact | 6/10 | 7/10 |
| Distinct sources cited, mean | 3.1 | 3.2 |
| Claims judged supported (automated) | 35/38 (92%) | 49/51 (96%) |
| Time, median | 2.3 s | 5.9 s |
| Time, slowest | 3.7 s | 9.6 s |

| Question | Facts, chat | Facts, research | Missing from research |
|---|---|---|---|
| Compare the crane limits at all four harbours: safe working load and the wind speed at which lifting stops. | 8/8 | 8/8 | - |
| Which harbour is cheapest for a 20 metre vessel per night, and what does each of the four charge per metre? | 5/5 | 5/5 | - |
| List the VHF working channel and the backup channel of every harbour. | 8/8 | 8/8 | - |
| Which rules in the Eastmere manual were not followed before the Pelican Star accident, and what changed afterwards? | 1/5 | 4/5 | two people |
| Who inspects the crane at each harbour, and in which month? | 6/6 | 6/6 | - |
| How has the light source of the Skarholm lighthouse changed over time, with dates? | 3/4 | 4/4 | - |
| A storm with 3.2 metre waves is forecast. Which harbours close, and how many hours before must each of them start to prepare? | 4/4 | 3/4 | 36 |
| What do staff get if they work during a storm closure, how long may they work, and when does Northpoint close? | 4/4 | 4/4 | - |
| How do the tide gauges measure the sea, how often is data sent, and why are long records kept? | 2/3 | 3/3 | - |
| Which harbours share a fuel supplier or a crane maker? | 6/7 | 6/7 | Liebmann |

One run. Facts are matched as plain text. The judge is the same small local model that wrote the answers, so its verdicts are unreliable. See `research-details.jsonl`.
