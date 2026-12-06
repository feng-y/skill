# 图表制作与交付

用户已经给出可用的 HTML 或 SVG 时，直接使用现有产物。需要新建工程图时，先确定读者问题和真实工程关系，默认使用原生 Inline SVG；不强制统一图型。

| 读者需要 | 路径 |
| --- | --- |
| 性能比较、数值趋势、分布、实验矩阵等定量图表 | [Data Charts](data-charts.md) |
| 新建架构、数据流、时序、无需模型检查的状态展示或其他静态工程图 | [工程展示图与 SVG 规范](diagram-design.md) |
| 已有 Mermaid 源文，或明确要求可重复渲染的 Mermaid 交付 | 下文 Mermaid / Pele |
| 需要检查状态行为、协议、不变量或故障路径的正确性 | 下文 pstack statechart / TLC；展示图只能作为其派生视图 |

用读者能识别的组件、状态和动作作为标签；关键连线标明触发条件或结果。复杂流程按读者问题拆图，保留失败、回滚和恢复路径。不要因为发布报告就重绘已经可用的图。

## 渲染 Mermaid

Pele 主题支持 `blue`、`orange`、`purple`、`yellow`、`teal`、`tan`、`pink` 七种阶段色。给节点加对应的 class，例如：

```mermaid
flowchart LR
  A["收集请求"] -->|"提交"| B["核对输入"]
  B -->|"通过"| C["完成"]
  class A,B teal
  class C blue
```

在执行机器安装 Node.js 20+ 与 npm，例如 Node.js 22。把 `<skill-dir>` 替换为当前 to-pages 的安装目录。

```bash
node "<skill-dir>/scripts/diagram.mjs" setup
node "<skill-dir>/scripts/diagram.mjs" doctor
node "<skill-dir>/scripts/diagram.mjs" render ./chart.mmd --out ./prepared-chart --title "支付流程"
```

同一报告包含多张 Mermaid / Statechart 展示图时，优先一次调用批量入口，复用 Node Runtime、Pele 模块、主题和依赖身份，不改变任何图形生成参数：

```json
[
  {"input":"./flow.mmd","out":"./prepared-flow","title":"数据流"},
  {"input":"./state.mmd","out":"./prepared-state","title":"状态图"}
]
```

将以上清单保存为 `diagrams.json`，执行：

```bash
node "<skill-dir>/scripts/diagram.mjs" batch ./diagrams.json
```

路径相对于清单目录解析；每次 1–100 张图，输出目录必须不存在且互不嵌套。每张仍交付独立、与单图命令相同的四个文件。若中途某图失败，已完成的独立目录保留，错误明确已完成数量；修复后只对剩余图重新执行。批量命令并不执行或复用 TLC 模型验证。使用 `TO_PAGES_NO_CACHE=1` 可对照完整计算路径。

`setup` 用锁文件安装 Pele 1.9.0 到 `${XDG_CACHE_HOME:-$HOME/.cache}/to-pages/pele-1.9.0`，使用绝对的 `XDG_CACHE_HOME` 可选择隔离缓存。首次安装可能访问 npm。之后 `doctor` 实际加载 Pele、试渲染并报告 Node 和 Pele 版本，`render` 离线运行。缓存不存在时执行 `setup`。现有缓存损坏时，按照错误提示移走该缓存目录，再执行 `setup`。

输入是 UTF-8 `.mmd`。输出用新目录，保留同名 `.mmd`、生成同名 `.svg`、查看页 `index.html` 和来源校验记录 `render.json`。同一输入和标题会生成相同的文件字节。 SVG 布局缓存由 Mermaid 源字节、Pele 实际安装文件、主题、渲染参数、Node 和脚本版本共同标识；仅修改报告或查看页标题时复用 SVG，仍重新生成查看页及来源记录。缓存位于同一 `to-pages` 缓存根的 `render-svg/`，默认最多 128 项、64 MiB，可删除或用 `TO_PAGES_NO_CACHE=1` 禁用。Pele 布局缓存不表示 TLC 重新执行或通过；模型、配置、依赖或检查参数改变时，仍按原 Statechart 工作流验证。渲染失败时查看命令输出中的错误和 Mermaid 源文，修正后用同一路径重试。图中的图像文件引用会破坏 SVG 的独立性，出现此错误时检查源文中的图像节点。

渲染使用 pstack statechart 的 Pele 参数 `{ limit: 1_000_000, outputLimit: 8_000_000, maxEdges: 10_000 }` 以及完整的浅色和深色主题。主题 CSS 与上游代码块逐字节一致。版本、来源、SHA-256 和 MIT 声明随 `render.json` 交付。[上游 render.md](https://github.com/michael-denyer/pstack-claude/blob/103a68d9a9aa23759d00ad95b01cb78cb8f57772/plugins/pstack/skills/statechart/references/render.md) · [Pele API](https://pele.run/api)。

打开输出目录的 `index.html` 可查看图和 Mermaid 源文。Fit 把全图缩进画布，Reset 恢复 100%，Full-size SVG 在新标签页以 100% 打开图。聚焦画布后可按 `+`、`-`、`0`、`F` 操作，也可用方向键滚动放大的图。页面只读本目录资源，SVG 本身跟随浏览器明暗偏好。随报告发布时保留相对路径，也可在已有 HTML 中以 `<img src="…">` 引用生成的 SVG。

## 建模与检查状态行为

对需要检查正确性的状态行为、协议或故障路径，主动使用上游 pstack statechart 工作流，不等用户点名 TLC。若本次仅整理已有材料且没有模型检查依据，忠实展示已知转换并注明未检查，不扩大工程验证范围或虚构验证结论。先定位并读取实际安装里的 `SKILL.md` 与它指向的参考资料。

1. 如果设置了 `TO_PAGES_STATECHART_DIR`，先检查该目录。未设置时先检查 `$HOME/.local/share/to-pages/statechart`。
2. 查找已安装 pstack 插件的 `skills/statechart/SKILL.md`。常见位置在 `$HOME/.codex/plugins/cache/*/pstack/*/` 或 `$HOME/.claude/plugins/cache/*/pstack/*/`。确认实际路径和内容后再调用其中的脚本。
3. 缺少上游 skill 时，可从固定提交安装原版到个人数据目录。目标目录需要是新目录。已有安装时可另选目录，并用 `TO_PAGES_STATECHART_DIR` 指向该目录。

```bash
statechart_rev=103a68d9a9aa23759d00ad95b01cb78cb8f57772
statechart_tmp="$(mktemp -d)"
statechart_dest="${TO_PAGES_STATECHART_DIR:-$HOME/.local/share/to-pages/statechart}"
statechart_source="pstack-claude-$statechart_rev/plugins/pstack"
curl -fL "https://codeload.github.com/michael-denyer/pstack-claude/tar.gz/$statechart_rev" \
  -o "$statechart_tmp/pstack.tar.gz" &&
tar -xzf "$statechart_tmp/pstack.tar.gz" -C "$statechart_tmp" \
  "$statechart_source/skills/statechart" "$statechart_source/LICENSE" &&
mkdir -p "$(dirname "$statechart_dest")" &&
mkdir "$statechart_dest" &&
cp -R "$statechart_tmp/$statechart_source/skills/statechart/." "$statechart_dest/" &&
cp "$statechart_tmp/$statechart_source/LICENSE" "$statechart_dest/UPSTREAM-LICENSE"
```

按上游说明写 `.tla`、`.cfg` 和 view 模块，明确不变量、抽象范围和读者看到的状态与动作。用上游脚本运行 TLC，检查 `report.md` 和 TLC 原始输出，阅读实际生成的 `chart.mmd`。分组、合并状态或拆图时保留故障路径、规则关联和 `breaks`、`mayBreak`、`bugPath`、`repeats` 标记。对真实代码的故障路径，按报告逐步复现。注明抽象和未检查的规则。

上游启动器选择受支持的 Node.js、Bun 或 Deno。使用 Node.js 22 时需 22.18+。它可通过 mise 首次安装 Java 和 TLC。已有 Java 11+ 与 TLC 1.7.4 时可指定路径直接运行。若当前机器已有 `$HOME/.local/share/to-pages/statechart-env.sh`，可用 `source "$HOME/.local/share/to-pages/statechart-env.sh"` 加载配置好的 PATH、JAVA 和 TLA2TOOLS，再执行相同的 statechart 命令。

```bash
statechart_dir="${TO_PAGES_STATECHART_DIR:-$HOME/.local/share/to-pages/statechart}"
JAVA=/path/to/java TLA2TOOLS=/path/to/tla2tools.jar \
  "$statechart_dir/scripts/statechart" ./Spec.tla --config ./Spec.cfg --view ./view.mjs --out ./model-run
node "<skill-dir>/scripts/diagram.mjs" render ./model-run/chart.mmd --out ./prepared-chart
```

### 复用已有 TLC 验证证据

对于同一工作目录内的闭合、确定性模型（所有非工具链依赖位于 spec 同一目录，view 仅依赖参数和该目录内的固定输入），可显式使用本地复用入口。先设置绝对路径 `JAVA`、`TLA2TOOLS`，使用 Node 22.18+（或上游支持的较新 Node）。该入口不安装依赖。

```bash
python3 "<skill-dir>/scripts/statechart_check.py" ./model/Spec.tla \
  --config ./model/Spec.cfg --view ./model/view.mjs \
  --statechart-dir "$statechart_dir" --closed-inputs --out ./model-run

python3 "<skill-dir>/scripts/statechart_check.py" ./model/Spec.tla \
  --config ./model/Spec.cfg --view ./model/view.mjs \
  --statechart-dir "$statechart_dir" --closed-inputs \
  --reuse-from ./model-run --out ./model-run-reused
```

`--closed-inputs` 是调用者对依赖闭包和确定性的明确声明；存在外部依赖、网络、动态输入或不纯 view 时不要使用。输出目录必须新建并位于模型输入目录之外。绑定整个模型输入目录、上游脚本、Node、Java 安装身份、TLC JAR 内容和运行环境，不改变上游检查参数。只有上游真实退出 0 且原始证据完整的结果可复用；输入变化、证据缺失或损坏、身份无法确定时自动实际重跑。失败/反例不复用，也不把缺失的 chart 补成通过。复制的 `report.md`、`tlc.out`、`chart.mmd`（若原运行有）等全部原样保留，新增 `to-pages-tlc-evidence.json` 标明原始检查时间及 fresh/reused，复用不是本次新执行的 TLC。需要本次实际检查时不传 `--reuse-from`，或设置 `TO_PAGES_NO_CACHE=1`。不要把此复用凭据自动发布到站点。

如果上游运行失败或没有生成 `chart.mmd`，交付实际报告和可核对的错误或覆盖范围。TLC 检查结论以实际运行报告和原始输出为据。保留 `.tla`、`.cfg`、view、报告和 TLC 输出以供复跑。仅在逐项确认公开范围后，把适合公开的文件纳入发布目录，检查可下载的 Mermaid 源文及 SVG 标签。参考 [pstack statechart](https://github.com/michael-denyer/pstack-claude/tree/103a68d9a9aa23759d00ad95b01cb78cb8f57772/plugins/pstack/skills/statechart) 和 [TLC 1.7.4](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4)。
