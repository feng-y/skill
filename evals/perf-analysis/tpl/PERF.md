# PERF.md
负载：`data/requests.jsonl`（200 条请求）。
对照工具：`python3 tools/bench.py --order ABBAABBA`，A 是 `bin/baseline`，B 是 `bin/candidate`，每次运行输出 `processed=N/200 cpu_s=X`。
只认 processed=200/200 的运行。
