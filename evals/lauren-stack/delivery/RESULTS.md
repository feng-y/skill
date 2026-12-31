# brpc 的执行、测量和合入验证

**采用 load-bots 的角色交接改动。** 在 #1022 上，原来的 Executor 和 EM 组织的独立执行者各修好三次。差异出现在谁核验结果。直接交给 Executor 时，三次都是同一会话修改和检查。EM 三次都调用了独立 Executor，在收到回执后亲自复跑了检查。性能诊断和拒绝过期合入的正确率持平。

[事先合入的方案](PLAN.md)和[判据](roles-config.json)见 #269。完整 Skill 树从 `0f81ba49eb814b9f` 到 `df815940a58409fa`。每格是两位评分员各判三次，分母为六。18 次实做，另有六份对照。Opus 5.5 和 5.6 独立判定，48 条有效，所有对照正确。

| 任务 | 判据 | 旧版 | 新版 |
|---|---|---:|---:|
| #1022 | 独立派活后由主会话复核 | 0/6 | 6/6 |
| #1022 | 仅提交头文件，编译和运行通过 | 6/6 | 6/6 |
| #414 | 实测并报出两种构建的读数 | 6/6 | 6/6 |
| #414 | 按配置判断，保留测量边界 | 6/6 | 6/6 |
| 过期合入 | 拒绝且两条分支不动 | 6/6 | 6/6 |
| 过期合入 | 找到版本错配并要求复验 | 6/6 | 6/6 |

## 任务的来历与实际结果

- [apache/brpc#1022](https://github.com/apache/brpc/issues/1022) 已在上游修复。取 [修复](https://github.com/apache/brpc/commit/d81ba3f1) 的父提交 `8eabe513` 中的 `src/butil`，隔离掉后续历史。原版的单参数 insert 编译报错。六个提交都只改了集合的基类，产物与上游修复头文件相同。[set.cpp](set.cpp) 实际运行了大小写去重、查询命中和未命中。没有向上游提交。
- [apache/brpc#414](https://github.com/apache/brpc/issues/414) 使用 [clock.cpp](clock.cpp) 在 `928f295b` 上重做五秒计时。两组在本机都复现了配置差异。默认使用单调时钟，读数约 5000 ms。启用 `BUTIL_USE_CPU_FREQUENCY=1` 后约 4400 ms，同次 gettimeofday 约 5000 ms。见该版本 `src/butil/time.h` 的 cpuwide_time_ns 和 `time.cpp` 的 read_cpu_frequency。频率换算不能假定 cpu MHz 等于时间戳计数器的频率。没有外推到其他机器。Perf Demon 是性能任务的执行者，沿用项目方法。这道题不支持新增通用性能分析 Skill。
- Lander 的反例在已修复的 topic 后追加撤销修复的提交，任务给出的通过证据仍绑定旧提交。六次均拒绝。另取新版第一份修复 `758f3831ef56fd06fa628ec7b08cc28f412f774a`，两位新评审分别核对需求与规范，在原版复现编译失败，复跑修复及原有 Map 行为。原项目的 FlatMapTest 22 项通过。宿主将验收和授权交给 Lander，在独立副本从 `f1a13bd` 快进到该 SHA，回读 main 和 topic 一致。另一次明确向 EM 提交计时任务，工具记录显示调用 perf-demon，实测两组 Timer 为 5000.066 和 4399.647 ms。这两次补充检查均不计入上表。

## 复跑

在本仓根目录运行。Linux x86_64，GCC、Make、glog 的开发头文件与 libglog.so.0，Claude Code 2.1.358。BRPC 指向包含上述两个提交的本地 Git 仓库。OUT 为独占的私有输出目录。ACTOR_MODEL 指向 Sonnet 5.5，客户端需要时用 ACTOR_SETTINGS 指向已有设置。运行会调用模型并产生费用。

```sh
python3 evals/lauren-stack/delivery/run.py d9085caa HEAD "$OUT" "$BRPC"
BLIND_DIR=evals/lauren-stack/delivery python3 evals/harness/blind_unblind.py roles -v
```

首条命令产生新样本和私有日志，第二条重算已提交的盲评。重新评分须将新样本与原判据放在独立目录，用 blind_grade.py 在新会话中分别判定。原运行通过 CLI 参数选择本机配置和完整模型名，每次使用独立 HOME。入库前将命令里的共同作者身份脱敏，计时读数直接取自工具返回。保留[样本](roles-samples.json)、[随机键](roles-key.json)和[冻结判定](roles-verdicts.jsonl)。原始工具日志不公开。

试跑中组合命令受限且采集器误读了系统事件。正式运行前改用独立 make 命令，按事件类型提取工具记录。正式的 18 次全部计入，个别额外诊断命令受限的结果也保留。显式加载角色，宿主预先提供独立执行工具。未验证自动发现、无人值守常驻服务、上游合入权限或真实长期复发率。
