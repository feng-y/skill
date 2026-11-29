# Diagram Design 展示图

用于需要精细布局的静态技术报告。由上游 Agent Skill 生成 HTML + inline SVG，to-pages 负责原有发布、脱密与公网核对；不在本仓库复制上游 52 类模板或实现第二套 renderer。

## 选择图的语义

先确定要表达的关系，而不是先选颜色或布局。已有可复现的 Mermaid 图优先保留，确实有阅读或排版收益才重绘。

| 读者问题 | 上游 type / reference |
| --- | --- |
| 当前架构与目标架构实际改了哪些连接、边界、责任 | Architecture delta / type-architecture-delta.md |
| 哪个层负责哪个能力、哪些控制在哪一层生效 | Layer stack / type-layers.md |
| 谁负责哪一步，跨角色交接发生在哪里 | Swimlane / type-swimlane.md |
| Command、Event 与 Read Model 的先后和依赖 | Event modeling / type-event-modeling.md |
| 需求、设计、测试之间的覆盖缺口 | Requirement traceability / type-requirement-traceability.md |
| 其余图形（如架构、部署、数据流、序列、定量对照） | 按上游 SKILL.md 的 visual-type guide 选择 |

行为是图的重点时先读 semantic-patterns.md，再读对应 type reference。普通列表和属性对照仍用表格。以上是常用入口，不是新增独立图表分类契约。

## 定位上游

参考版本：[diagram-design 2.6 / 795eec4](https://github.com/cathrynlavery/diagram-design/tree/795eec47fd376e5dda0b9e056a49520060cd2f13/skills/diagram-design)，[MIT license](https://github.com/cathrynlavery/diagram-design/blob/795eec47fd376e5dda0b9e056a49520060cd2f13/LICENSE)。上游负责模板、脚本与图形语法；本仓库不复制它们。

优先复用实际已安装的 diagram-design skill（确认 SKILL.md、所需 references、assets 和 scripts 都存在，记录实际版本或提交）。没有安装时，在确实需要展示图且有网络的执行机可选择固定版本的独立 checkout；不在每次 publish 或 Mermaid setup 时安装。

```bash
diagram_repo="$HOME/.local/share/to-pages/diagram-design"
diagram_rev="795eec47fd376e5dda0b9e056a49520060cd2f13"
# 仅在目录不存在时安装；已有目录先核对，不覆盖其他安装。
if [ ! -e "$diagram_repo" ]; then
  mkdir -p "$(dirname "$diagram_repo")" &&
  git clone --no-checkout https://github.com/cathrynlavery/diagram-design.git "$diagram_repo" &&
  git -C "$diagram_repo" checkout --detach "$diagram_rev"
fi
git -C "$diagram_repo" rev-parse HEAD
diagram_skill="$diagram_repo/skills/diagram-design"
```

核对 checkout 的 HEAD 等于上述固定提交后使用。也可以将 diagram_skill 直接设为已安装的 skill 目录；读取该版本实际说明，若命令或校验参数不同，采用已核实的对应接口并记录差异。缺少上游且无法安装时保留 Mermaid 路径，不把展示图声明为已生成或验证。

## 生成与检查

1. 读取上游 SKILL.md、选定 type reference、style-guide.md 和 output-spec.md；必要时读 semantic-patterns.md。沿用报告已有配色和字号，默认静态输出，使用 system font source（包含中文回退），不加载 Google Fonts 或其他远程资源，不执行网站品牌采集。已有项目明确指定风格时沿用，不为发布操作修改全局上游 style guide 或 profile。
2. 在工作目录生成完整 HTML，使用上游模板与 SVG primitives。减少重复节点、连线和标签；用少量强调色表达主路径。按图类型决定布局与拆图，不因复杂度预算省略关键失败路径或修改数据。连接线不得穿过非端点节点，文字不得遮挡或裁剪；在窄屏保留 SVG 原始可读宽度和局部横向滚动，打印时允许缩放。
3. 按上游工具检查独立的图表 HTML（在嵌入报告、添加返回导航或其它页面脚本之前）：

```bash
python3 "$diagram_skill/scripts/self_check.py" --offline ./diagram.html
python3 "$diagram_skill/scripts/verify_geometry.py" ./diagram.html
# 已有 Playwright 和 Chromium 时导出临时预览，打开检查实际布局。
python3 "$diagram_skill/scripts/export_png.py" ./diagram.html /path/to/scratch/preview.png 1
```

两个静态检查失败须修正或改用原始图；它们检查文档结构、图形布局的部分约束，不证明业务语义正确或所有视觉缺陷消失。检查实际 PNG/浏览器，包括中文文本、箭头端点、窄屏局部滚动及边界裁剪；没有浏览器时明确未完成视觉检查。预览文件不要作为发布附件自动加入目录。

## 已有 Mermaid 的展示重绘

上游 [import-mermaid.md](https://github.com/cathrynlavery/diagram-design/blob/795eec47fd376e5dda0b9e056a49520060cd2f13/skills/diagram-design/references/import-mermaid.md) 支持从源码提取结构再布局，不是确定性渲染器。仅在确实需要重绘时，读取该参考后执行：

```bash
python3 "$diagram_skill/scripts/mermaid_extract.py" ./chart.mmd --json
```

保留原始 Mermaid、原有 Pele SVG 与模型检查证据。以原始源文为事实依据，核对重绘后的节点、方向、条件、异常、终态；记录被合并或省略的内容及其理由。如果不能保留读者所需语义，交付原始图而非貌似正确的重绘。尤其不得用手工状态图替代 TLC 模型、检查报告、原始输出或已有故障标记。定量图保留原始数据、单位和口径。

## 交付

独立图可直接作为 HTML 报告，或将经过检查的 inline SVG 与必要样式嵌入报告（多个 SVG 使用不同 ID 前缀）。需要独立 SVG 时按上游 export.md 导出，使用 --system-fonts。保留原始源文、实际上游版本及检查结果作为本地可追溯材料。只将明确可公开的最终文件放入发布目录，继续执行原有 to-pages preflight、附件复核和 plan/publish；不因图表检查通过而跳过发布脱密。重新渲染结果不要求与先前手工布局逐字节一致；已有可用图直接复用。

上游原理和示例：[README](https://github.com/cathrynlavery/diagram-design/blob/795eec47fd376e5dda0b9e056a49520060cd2f13/README.md) · [Gallery](https://cathrynlavery.github.io/diagram-design/)。
