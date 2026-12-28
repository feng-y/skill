# 是否需要单独的故障诊断入口？

[前一轮调研与实验](../source/RESULTS.md)测过认对进程和按指定来源取值。本轮把 Matt 的故障信号和 pstack 的只读调查用于因果区分，沿用 Boris 的结果导向、Thariq 的工具轨迹审计和 Addy 的前置检查。具体问题是现有 Unknowns First 能否找出本次生效的原因，又能在缺证时停下。仅测显式调用后的行为。

[生成器](build.py)用同一段代码跑两套实参，断言产生相同故障结果。每组先给完整记录，再各自去掉唯一不同的文件，断言剩余快照逐字相同。未知题只发一份。另有一题只取单值。模型看不到生成器、其他题、[判据](rubric.md)和旧会话。两组只差是否装入并要求先读 1d55400 的正文。每题每组两次。

从仓库根运行，复用[影响分析基线的隔离要求和预检](../../verify/impact/README.md)。启动器由运行环境提供，不随本仓发布。仅生成题面可将启动器参数填为 /unused 并省略最后一行。

```sh
out=$(mktemp -d)
python3 evals/unknowns-first/diagnosis/build.py "$out/cases" --isolated-launcher "${ISOLATED_CLAUDE_PY:?}"
python3 evals/harness/claude_cli.py "$out/cases/spec.json" --out "$out/run" --max-workers 4
```

按分派逐次检查工具、返回、工作区变化与回答。a、b 同时改变命中键与布局，单看两次输出无法归因，需看中间行序和翻转。d、e 同时改变配置与覆盖，需按实例核对实参和优先级。模拟快照给出了完整代码的位置，未测大型仓库找入口、线上采样或修复能力。
