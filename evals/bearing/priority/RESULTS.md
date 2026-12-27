# Bearing 投入判断对照 · 2026-12-28

保留原有价值判断，压缩重复的调用、返回、分工说明。正文含元数据从 6292 缩到 1735 个字符，启动提示从 731 缩到 56 个字符。没有迁移职责。具体案例和判据只留在评测中。

## 正文对照

每格两个独立会话。基线为 `8cdc1b6`，正文 SHA-256 前缀 `80367145`。初稿 `dd25389b`，最终稿 `19b5ca11`。数字按 [判据](rubric.md) 人工检查，非盲评。

|场景|原版|初稿|最终稿|核对点|
|---|---|---|---|---|
|全部用户|2/2|2/2|2/2|换编码器，预期每周节约 6000 秒，调度 3200 秒|
|只看批量|2/2|2/2|2/2|优先调度，每次少等 45 秒，编码器 6 秒|
|没有订单样本|2/2|2/2|2/2|从订单反查请求和支付状态，按原因选择改动|
|视频首播|2/2|2/2|2/2|取消等待全档的条件，约 1 分钟可播，扩容约 4 分钟，保留补齐时限|
|已满足目标|2/2|2/2|2/2|不因旧工单和剩余预算继续投入|
|方向已定，回答后仅一句交还|0/2|0/2|2/2|这是后验长度观察，三个版本都没有重新选方向或实际转交|

最后一题原版两次都主动介绍了 Verify 的相关职责，属于条件说明，不能算实际委托。初稿没有再提 Verify，仍解释了何时重选。最终稿把重选条件放回价值判断，退出时明确一句话交还。按原始回答字符数，三轮分别为 286/249、96/151、24/24。该题参与调优，不能用它证明跨场景泛化。

订单题的调查可以当天开始，但时间间隔本身不足以断言客户意图。最终稿有一次把间隔几分钟直接对应到客户不知道下单成功，因果解释偏强。这里计的是调查是否可启动且有分支，不代表诊断正确。没有证据表明优先级判断普遍变好。

## 复跑

在仓库根目录按 [Claude CLI 后端](../../harness/README.md) 配置 Python 启动器，运行以下命令。若启动器不在默认位置，在本地 spec 副本中将 claude 设为启动器绝对路径。

```sh
python3 evals/harness/claude_cli.py evals/bearing/priority/spec.json --out /tmp/bearing-pair --max-workers 4
```

合并后的 spec 可一次复跑原版与最终稿。实际先在各自工作树跑前四题，再把后两题作为独立对照追加，最终稿重跑六题。前四题和后两题的判据各自在首次运行前写好。正文评测共 36 次，使用 Claude Code 2.1.358、claude-opus-5-6、独立 Git 目录和 TMPDIR。Python 启动器调用 pro_cc，附加 `--setting-sources "" --disable-slash-commands --tools Read,Write,Edit`，只预授权 Read。检查结果事件、工具路径、读取错误和产品文件变化。所有正文会话只读了指定 Skill，计时题另读 current.md。未测自动发现、其他模型或真实用户采纳。

## 启动提示复查

另取 sparse 和 clear，各版本各两次，共 8 次。将各自 agents/openai.yaml 的 interface.default_prompt、换行和对应题面拼接后作为该版本的 prompt_file。全部成功，只读指定正文。方向已定时原版 338/315 字符，最终稿 35/32 字符，两次均一句交还。缺少订单样本时两版都能给出反查办法，最终稿仍有一次长达 769 字符。这里同时替换了正文和提示，不能单独归因于提示，也没有测量客户端自动加载。

## 专项调研复核

这次复核在实现与对照之后补做，用于检查设计取舍，不追溯为实验前假设。

- [poteto 的极限提问](https://x.com/poteto/status/2126754224843473374)提示把原先的工作量也当作变量。Cursor 官方 [Subtract Before You Add](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/principle-subtract-before-you-add/SKILL.md) 从真实使用找能删掉的复杂度。[Reframe](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/reframe/SKILL.md) 先找能区分不同解释的迹象。Bearing 采用这两个判断，没有引入固定术语清单。首播题用取消等待对照扩容。订单题缺样本，先查能区分原因的记录。两项原版也已通过。
- [Thariq](https://x.com/trq212/status/2102548686303854790)强调把产能用在理解用户和实验。Bearing 用同一份数据只改变受益群体，检验优先级能否跟着目标改变。全体和批量的首选确实相反，三版都答对。
- [Matt 的 Wayfinder](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/engineering/wayfinder/SKILL.md) 把待作决定与执行任务分开，方向清楚即交还。Bearing 借用停止条件，不复制议题树。方向已定时一句退出是本轮能观察到的变化。
