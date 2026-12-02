# to-pages 性能优化验收

两项优化已经合入。实测收益分别来自不同的执行场景；目前不能据此承诺生产端到端加速。

```report-component
{
  "id": "measured-speedup",
  "type": "metrics",
  "title": "已测得的局部加速",
  "items": [
    {
      "label": "Pele 批量渲染",
      "value": "11.94x",
      "note": "20 张图 · 禁用缓存"
    },
    {
      "label": "TLC 证据复用",
      "value": "26.34x",
      "note": "相同闭合确定性模型"
    }
  ]
}
```

## 可复核的运行耗时

| 工作负载 | 原始耗时 (ms) | 优化后 (ms) | 验收对象 |
|---|---:|---:|---|
| Pele 独立 / 批量 | 1237.12 | 103.65 | 80 个输出文件字节一致 |
| TLC 首次 / 复用 | 3186.16 | 120.94 | 上游原始证据完整一致 |

```report-component
{
  "id": "pele-source",
  "type": "citation",
  "title": "Pele 结论依据",
  "claim": "在禁用缓存的 20 张图对照中，所有 80 个文件均保持一致。",
  "sources": [
    {
      "label": "Pele CI Benchmark",
      "url": "https://github.com/feng-y/skill/actions/runs/46810679716/job/143219802534",
      "locator": "PELE_BATCH_BENCHMARK"
    }
  ]
}
```

```report-component
{
  "id": "tlc-source",
  "type": "citation",
  "title": "TLC 结论依据",
  "claim": "传递依赖改变和证据损坏均重新执行 TLC；破坏不变量返回 1。复用历史证据不等于本次重新检查。",
  "sources": [
    {
      "label": "TLC CI Benchmark",
      "url": "https://github.com/feng-y/skill/actions/runs/46812851594/job/143227146848",
      "locator": "TLC_EVIDENCE_BENCHMARK"
    }
  ]
}
```

## 决策与边界

保留当前两项优化；TLC 仅用于依赖闭合、确定性的模型。不能相乘两项加速比，不能将 CI 数据当作生产端到端结果。下一步若要判断真实用户收益，需要测量生产发布耗时与复用命中率；这些证据当前缺失。
