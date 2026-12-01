# to-pages 报告渲染验收

本报告依据仓库内 Report Design System 与 Tables 规范编写。下方的数字和代码是用于验证渲染机制的示例，不代表生产实测。

## 输入与发布

已有完整 HTML 不套壳；Markdown 生成静态 HTML，复杂跨行表格与工程图仍使用原生 HTML fragment。发布返回原始报告链接。

> 数据、单位、未知值与技术状态必须保持原义。

| 输入 | 处理 |
| --- | --- |
| Markdown | 复用统一样式与静态组件 |
| HTML fragment | 保留复杂结构和工程 SVG，组装后核对 |
| 完整 HTML | 保持原始发布通路 |

## 多列比较

| 组件 | 内容 | 范围 | 数量 |
| --- | --- | --- | ---: |
| 代码 | 原始空格、换行及标识不得改变 | 生成阶段 | 2 |
| 公式 | 行内与块级数学表达式 | 原生 MathML | 2 |
| 图表 | 坐标与数据核对 | 静态 SVG | 1 |

## 代码示例

~~~python
def average(values):
    if not values:
        return None
    return sum(values) / len(values)
~~~

~~~unknown-language
opaque  code <tag>
  preserve indentation
~~~

## 数学表达

行内公式 $x^2+y^2=z^2$ 与代码 `average(values)` 不依赖外部 JS。

$$
\bar{x}=\frac{1}{n}\sum_{i=1}^{n}x_i
$$

## 定量图表

以下为合成数据，用于核对零值、缺失值、单位及图例。

~~~report-chart
{"unit":"ms","source":"合成验收数据，不代表生产实测","id":"markdown-bar","type":"bar","title":"延迟对比","categories":["短请求","长请求","特殊请求"],"series":[{"name":"Baseline","values":[12.5,18,0]},{"name":"Optimized","values":[8.2,11,null]}]}
~~~

## 结论

- 手机端的宽表允许局部横向滚动，不能裁切字段。
- 禁用脚本后仍可阅读代码、公式和图表。
- 保留 [Data Charts](https://github.com/feng-y/skill/tree/main/skills/to-pages/references) 的可追溯链接。
