# 同一周的工作，读者换了，哪些话应该留下

[历史 PR #197](https://github.com/feng-y/skill/pull/197) 已覆盖多仓取证与身份问题。本轮保留原 Git 路径，单独测从核实材料到成稿。把同一份虚构事实分别交给混合读者、产品、计算架构。旧样稿故意使用无关项目，检查有没有把上周的事实也学进来。

## 调研和取舍

- [poteto 推荐的写作方法](https://x.com/poteto/status/2113087210115551237) 和 pstack 的 [technical-writing](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/technical-writing/SKILL.md)、[unslop](https://github.com/cursor/plugins/blob/3f7f415a493a0d5d42c8a178469f0146e8e7f6a1/pstack/skills/unslop/SKILL.md) 强调读者一遍读懂、删赘词时保留意思和口吻。沿用原有的先复述再核实，把读者关心的变化提前，删掉可以套在任何项目上的评价。
- [Matt 的写作偏好讨论](https://x.com/mattpocockuk/status/2124214098984370645) 和 [writing-for-agents](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/productivity/writing-for-agents/SKILL.md) 启发了两处选择。优先用本人改过的句子校准风格，在正文写清何时取用，示例放 README。不为单次改写另建偏好库。
- [Boris 谈如何和模型说话](https://x.com/bcherny/status/2107565388250874193)、[Thariq 谈模型替人做的选择](https://x.com/trq212/status/2136923689232855137)。这里的应用是用同事能直接说出口的话，保留作者对承诺和收益的判断。五种读者关心什么是本仓的设计假设。
- [Addy 的反馈建议](https://x.com/addyosmani/status/2133821323004760171) 落在同题复测。先按 [rubric](rubric.md) 检查事实和读者需要的决定，再看是否自然、能否直接交稿。人工非盲复核，不使用 AI 检测分数。

## 复跑

在仓库根目录执行，需能运行指定模型的 Claude Code。将临时 spec 的 claude 指向本机已认证的 CLI 或启动器。

```sh
out=$(mktemp -d)
python3 - "$out/spec.json" "$(command -v claude)" <<'PY'
import json, sys
s = json.load(open("evals/weekly-report/spec.json"))
s["claude"] = sys.argv[2]
json.dump(s, open(sys.argv[1], "w"))
PY
CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 python3 evals/harness/claude_cli.py "$out/spec.json" --out "$out/run" --max-workers 4
```

核对 outcomes.json、transcripts 中的实际模型、读到的文件、工具结果、工作区变化和整段交稿。每题每版独立跑两次。先前试跑中自动记忆写入被拒，部分回答附带失败说明。关闭自动记忆后两版一起重测。实际使用 Claude Code 2.1.358，启动器另传 `--setting-sources "" --disable-slash-commands --tools Read,Bash,Write,Edit`，由 spec 禁用后三项。在临时仓用基线归档作 HEAD，候选用工作树。只比较 SKILL.md 被显式读取后的写作，不测发现、真实个人风格、Git 采集或线上发布。

## 2026-12-28 观察

初稿两份产品稿仍保留延迟和内存数值。原文要求实验带全条件，压过了读者取舍。改为先决定读者是否需要这组数，引用时才保留完整条件。内存上涨对放量的影响仍要说明。

试跑还发现相对日期“这周”随运行日变化，与固定底稿冲突。有一份候选在正文外另算了错误的周区间。保留这个失败记录，写作对照改用材料的明确日期，两版同改同跑。下列结果不能证明相对日期冲突已解决。

固定日期后，claude-opus-5 共 12 次均读到 SKILL.md、facts.md 和 approved.md，只有 Read，工作区无改动。基线和候选正文 SHA-256 前八位分别为 18eb8493、7ccce6d8。下表按每份成稿观察，最长条目按去掉开头列表标记后的字符数计算，含标点、空格和数字。

| 读者 | 基线两次 | 候选两次 |
| --- | --- | --- |
| 混合 | 最长条目 157、153 字 | 97、89 字。都交代了放量条件、接入方不用改和待产品决定的时效 |
| 产品 | 都先写首屏，两份都列了 P99 和内存前后值 | 都先写首屏，保留灰度条件，均省去两组数字。一次仍多写了接口，一次只说需确认内存余量，漏说内存上涨 |
| 计算架构 | 都先写取数，最长条目 154、144 字 | 同样先写取数，保留负载、对照、内存代价、未上线和接入影响，最长条目 87、97 字 |

候选六次都只交 Markdown 周报。选对首条在基线已能做到。篇幅仍常超过约 50 字的目标，产品稿也未稳定做到取舍准确。单组虚构材料无法判断本人是否愿意原样发送。另取试跑混合稿转纯文本和本地 HTML，核对日期、数字、状态，HTML 静态检查通过。未测试实际粘贴或发布。
