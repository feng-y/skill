# RDC 33 项 MCP 工具契约矩阵

基线：现场导出的 RDC connector descriptors（33 项，含 name、description、TypeScript
signature），保存在任务临时目录，不提交。RDR 基线：本分支 `1.1.0rc2` 源码。

状态：`covered-real`（真实 ChatGPT 证据）、`covered-local`（本地回归）、`partial-local`（部分行为/参数明确拒绝）、`fail-closed`（明确拒绝，不伪造）、`unverified`（未验收）。首表保留契约基线分析；当前唯一状态以 `状态` 列为准。

| # | RDC 工具 | 状态 | RDC 参数（signature） | RDR 现状 / 映射 | 行为兼容 | 证据 | 剩余缺口 |
|---:|---|---|---|---|---|---|---|
| 1 | list_devices | covered-real | `{}` | `list_devices`（同名） | done：返回设备、online/ready、epoch、identity | `tests/test_mcp.py`、`tests/test_gateway.py` | 返回结构字段名与 RDC 的 `deviceId` 对齐需逐项确认 |
| 2 | who_am_i | covered-local | `{}` | `get_account`（RDR 专有）+ usage | partial：RDR 返回 issuer/subject/scopes/client_id，不是 RDC 的 plan/usage 百分比 | `tests/test_account.py::test_tool_metadata_and_access_log` | 加 `who_am_i` 别名，返回 `provider: rdr`；不伪造 RDC 套餐 |
| 3 | get_tool_result | covered-local | `{call_id}` | `get_process` / `read_process_output` | partial：call_id 可映射 execution_id，但没有 RDC 异步 call store | `rdc-parity-results.md` T1/T2 | 加 `get_tool_result` 薄包装；pending/executing 用 record state；不重放 |
| 4 | list_remote_tool_calls | covered-local | `{limit?=20, 1..50}` | `list_processes` + `get_recent_tool_calls` | partial：RDR 有受管执行记录和 recent calls，无 RDC 后台调用列表 | `tests/test_mcp.py` | 加 `list_remote_tool_calls` 映射；参数 `limit` |
| 5 | shutdown | fail-closed | `{deviceId?}` | 无 | missing | — | 需要 relay/runtime 的受控 disconnect；只在隔离设备验证；不得借 shell 停止生产 relay |
| 6 | get_config | partial-local | `{deviceId?}` | `get_config`（同名，返回 adapter 设备/限制） | partial：缺 RDC 的 blockedCommands/defaultShell/allowedDirectories/fileReadLineLimit/telemetry/version/systemInfo | `tests/test_mcp.py::test_tool_metadata...` | 扩展返回 RDR 真实支持的字段；不假装 DesktopCommander 配置 |
| 7 | set_config_value | fail-closed | `{deviceId?, key, value}` | 无 | missing | — | 只实现 RDR 真实支持的键；隔离设备验证；未知键 fail closed |
| 8 | read_file | partial-local | `{deviceId?, isUrl?=false, length?=1000, offset?=0, options?, path, range?, sheet?}` | `read_file` + `read_image` | partial：text 已兼容；image 走 `read_image`；URL/PDF/Office/Excel 未实现 | `tests/test_mcp.py::test_read_image...` | 加 `isUrl`、PDF/Office/Excel、`deviceId`；保持 text 契约 |
| 9 | read_multiple_files | partial-local | `{deviceId?, paths}` | `read_multiple_files`（同名） | partial：text 兼容；image/PDF/Office 未实现 | `tests/test_mcp.py` | 复用格式处理；`deviceId` 别名 |
| 10 | write_file | partial-local | `{content, deviceId?, mode?="rewrite", path}` | `write_file`（同名） | partial：text rewrite/append 兼容；Excel/DOCX 创建未实现 | `tests/test_mcp.py` | 格式写入；`deviceId` 别名 |
| 11 | write_pdf | fail-closed | `{content, deviceId?, options?, outputPath?, path}` | 无 | missing | — | 创建/编辑 PDF；复用网关侧可选文档依赖；不能 shell workaround |
| 12 | create_directory | covered-local | `{deviceId?, path}` | `create_directory`（同名） | done：mkdir -p；补充 `deviceId` 别名 | `tests/test_mcp.py` | 返回结构对齐 |
| 13 | list_directory | covered-local | `{depth?=2, deviceId?, path}` | `list_directory`（同名，另有 `max_entries`/`cursor`） | partial：核心兼容；`deviceId` 别名；RDC 前缀格式 vs RDR 结构化 entries | `tests/test_mcp.py` | 返回结构/前缀对齐 |
| 14 | move_file | covered-local | `{destination, deviceId?, source}` | `move_file`（同名） | done：目标存在则冲突；补充 `deviceId` | `tests/test_mcp.py` | 返回结构对齐 |
| 15 | start_search | partial-local | `{contextLines?=5, deviceId?, earlyTermination?, filePattern?, ignoreCase?=true, includeHidden?=false, literalSearch?=false, maxResults?, path, pattern, searchType?="files", timeout_ms?}` | `start_search`（同名） | partial：`filePattern`/`ignoreCase`/`literal`/`maxResults` 有；缺 `contextLines`/`earlyTermination`/`includeHidden`/`timeout_ms`/`deviceId` | `tests/test_mcp.py` | 参数别名与语义补齐 |
| 16 | get_more_search_results | partial-local | `{deviceId?, length?=100, offset?=0, sessionId}` | `get_more_search_results`（同名） | partial：RDR 用 `search_id` + `cursor` + `max_bytes`；缺 `sessionId`/`length`/`offset` 映射 | `tests/test_mcp.py` | 兼容参数映射；分页语义逐项核对 |
| 17 | stop_search | covered-local | `{deviceId?, sessionId}` | `stop_search`（同名） | partial：RDR 用 `search_id`；补 `sessionId` 别名 | `tests/test_mcp.py` | 参数别名 |
| 18 | list_searches | covered-local | `{deviceId?}` | `list_searches`（同名） | done：补 `deviceId` 别名 | `tests/test_mcp.py` | 返回结构对齐 |
| 19 | get_file_info | covered-local | `{deviceId?, path}` | `get_file_info`（同名） | done：补 `deviceId` 别名 | `tests/test_mcp.py` | 返回字段对齐 |
| 20 | edit_block | partial-local | `{content?, deviceId?, expected_replacements?=1, file_path, new_string?, old_string?, options?, range?}` | `edit_block`（同名，`path`/`old_string`/`new_string`/`expected_replacements`） | partial：text 兼容；`file_path` 别名；DOCX XML/PDF 编辑未实现 | `tests/test_mcp.py` | 格式编辑；参数别名 |
| 21 | start_process | covered-real | `{command, deviceId?, shell?, timeout_ms?, verbose_timing?}` | `start_process`（同名，`device`/`cwd`/`timeout_seconds`/`execution_id`/`stdin`/`wait_seconds`/`epoch`） | partial：核心执行兼容；`deviceId`/`timeout_ms`/`shell` 未映射 | `tests/test_mcp.py`、`tests/test_gateway.py` | 参数别名；`shell` 语义；返回结构 |
| 22 | read_process_output | covered-real | `{deviceId?, length?, offset?, pid, timeout_ms?, verbose_timing?}` | `read_process_output`（同名，`execution_id`/`cursor`/`max_bytes`/`wait_seconds`/`epoch`） | partial：pid→execution_id 映射需安全；`length`/`offset`/`timeout_ms` 未映射 | `tests/test_mcp.py` | 映射与分页语义；不按 pid 盲目重放 |
| 23 | interact_with_process | partial-local | `{deviceId?, input, pid, timeout_ms?, verbose_timing?, wait_for_prompt?}` | `interact_with_process`（同名，`execution_id`/`input`/`cursor`/`wait_seconds`/`epoch`） | partial：pid 映射；`wait_for_prompt` 未实现 | `tests/test_mcp.py` | 映射；输入 ACK 丢失窗口先复现 |
| 24 | force_terminate | covered-local | `{deviceId?, pid}` | `force_terminate`（同名，`execution_id`/`epoch`） | partial：pid→受管 execution_id 映射；必须带 epoch | `tests/test_mcp.py` | 安全映射；不按 pid 直接信号 |
| 25 | list_sessions | covered-local | `{deviceId?}` | `list_terminals`（RDR 专有） | missing：加别名，返回 PTY sessions | `tests/test_mcp.py` | 返回结构对齐 |
| 26 | list_processes | partial-local | `{deviceId?}` | `list_processes`（同名）**语义冲突**：RDR 是受管执行进程，RDC 是系统进程 | partial：需要 dual-mode；不能破坏现有 RDR 客户端 | `tests/test_mcp.py`、`tests/test_gateway.py` | 参数/模式区分 system vs managed；默认保持 RDR 语义 |
| 27 | kill_process | covered-local | `{deviceId?, pid}` | `terminate_system_process`（RDR 专有，需 `started_at`+`epoch`） | missing：加 `kill_process`，先观察 PID 再信号 | `tests/test_account.py` | 安全映射；PID 复用防护 |
| 28 | get_usage_stats | partial-local | `{deviceId?}` | `get_usage_stats`（同名） | partial：RDR 是 adapter 统计；RDC 是账号/设备用量 | `tests/test_account.py` | 字段/范围对齐；不暴露跨 owner |
| 29 | get_recent_tool_calls | partial-local | `{deviceId?, maxResults?=50, since?, toolName?}` | `get_recent_tool_calls`（同名，`limit`） | partial：缺 `maxResults`/`since`/`toolName` | `tests/test_account.py` | 参数/过滤 |
| 30 | review_device_call | fail-closed | `{tool_name, arguments}` | 无 | fail-closed | — | 正式宿主审批不存在；明确 `[unsupported]`，不伪造审批或绕过阻断 |
| 31 | search_remote_support | covered-local | `{kind, query, support_case_id?}` | 无 | missing | — | 提供 RDR 自己的文档/故障搜索；返回 `provider: rdr` |
| 32 | read_remote_support_article | covered-local | `{article_id, support_case_id?}` | 无 | missing | — | RDR 自己的文章；不伪装 RDC 厂商内容 |
| 33 | report_remote_support_outcome | covered-local | `{attempted_article_ids?, outcome, ...}` | 无 | missing | — | RDR 本地故障闭环记录；不发给 RDC 厂商 |

## 同名 21 项参数核对要点

除表中逐项缺口外，统一处理：

- `deviceId` 与 `device` 同时接受；二者互斥时以显式 `device` 为准，`deviceId` 作为 RDC 兼容别名。
- `pid` 只作为 RDC 兼容输入；内部必须先解析到受管 `execution_id` + `epoch` 或系统 PID +
  `started_at` + epoch，再执行。找不到或歧义时 fail closed，不按裸 PID 发信号。
- 返回结构保留 RDR 现有字段（`execution_id`、`epoch`、`truncated`、`next`、`eof` 等），
  同时增加 RDC 兼容字段；不删除现有客户端依赖的字段。
- 分页参数：RDR 的 `cursor`/`next` 是 byte cursor；RDC 的 `offset`/`length` 是行/结果页。
  映射必须明确单位，不能把 byte cursor 当行偏移。
- 错误类别继续使用 `[offline]`/`[denied]`/`[stale]`/`[not_found]` 等，RDC 兼容工具额外
  返回 `provider: rdr` 与 `compat: rdc`，避免客户端误判厂商。

## 当前实现状态（2026-12-11，rc3 baseline）

33/33 工具名已注册（另有 RDR 专有工具）。按契约状态分四类：

**已覆盖（工具名、主要参数、真实本地 runtime 测试）**

- `list_devices`、`who_am_i`、`get_tool_result`、`list_remote_tool_calls`、`list_sessions`、
  `kill_process`、`list_processes`（`deviceId` 默认 system；`device` 保持 managed；`scope` 显式选择）、
  `start_process`（`deviceId`/`timeout_ms`/`shell`）、`read_process_output`（`deviceId`/`pid`/
  `offset`/`length`/`timeout_ms`）、`interact_with_process`（`deviceId`/`pid`/`timeout_ms`）、
  `force_terminate`（`deviceId`/`pid` 安全映射）、`read_file`（text）、`read_multiple_files`（text）、
  `write_file`（text）、`create_directory`、`list_directory`、`move_file`、`edit_block`（text，
  `file_path` 别名）、`get_file_info`、`start_search`（RDC 参数别名）、`get_more_search_results`
  （`sessionId`；`offset`/`length` 明确拒绝）、`stop_search`（`sessionId`）、`list_searches`、
  `get_usage_stats`、`get_recent_tool_calls`（`maxResults`/`since`/`toolName`）、
  `search_remote_support`/`read_remote_support_article`/`report_remote_support_outcome`
  （RDR 自己的文档，`provider=rdr`）。

**部分兼容（工具存在，能力或单位有限）**

- `read_file`：图片需 `read_image`；`isUrl`/`range`/`sheet`/`options` 返回 `[unsupported]`；
  PDF/Office/Excel 未实现。
- `read_multiple_files`：仅 text；图片/PDF/Office 未实现。
- `write_file`：仅 text；Excel/DOCX 创建未实现。
- `edit_block`：仅 text；DOCX/PDF/`content`/`range`/`options` 未实现。
- `start_search`：`contextLines`/`earlyTermination`/`includeHidden` 接受但未实现。
- `read_process_output`：RDC `offset`/`length` 作为 cursor/max_bytes 别名，单位不等价。
- `list_processes` system 模式：需要设备安装 `system.process.v1`（psutil）；缺失时
  `[unsupported]`。
- `get_config`：返回 RDR adapter 配置；不实现 blockedCommands/defaultShell/allowedDirectories/
  telemetry。
- `who_am_i`：RDR 身份与 usage，不含 RDC 套餐/百分比。

**外部依赖 / fail-closed（不伪造）**

- `write_pdf`：`[unsupported]`，本 build 未引入 PDF 依赖。
- `set_config_value`：`[unsupported]`，RDR 不拥有 DesktopCommander 配置键。
- `shutdown`：`[unsupported]`，RDR 没有 relay shutdown 控制；不得用 shell 停生产 relay。
- `review_device_call`：`[unsupported]`，没有正式宿主审批能力；不伪造用户审批或绕过平台阻断。

**未验收**

- 真实 ChatGPT 的 33 项逐项 workflow（当前仅 P0 的 list_devices/doctor/start_process/
  read_process_output 通过）。
- host-A/host-B 设备接入。
- 图片/文件/UI 的真实客户端显示。
- 真实 hc agent 管理与跨会话恢复。
- RDR First / RDC fallback 的真实故障演练。

回归：`tests/test_rdc_compat.py` 7 项通过；`tests/test_mcp.py` 与 relay agent scenario 16 passed /
1 skipped（rc3 baseline）。已有 P0 测试不重复。
