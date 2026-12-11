# RDC 33 项 MCP 工具契约矩阵

基线：现场导出的 RDC connector descriptors（33 项，含 name、description、TypeScript
signature），保存在任务临时目录，不提交。RDR 基线：本分支 `1.1.0rc2` 源码。

状态：`done` 名称/核心行为已实现并有证据；`partial` 名称存在但参数/返回/语义未对齐；
`missing` RDR 尚无该工具；`fail-closed` 无正式宿主能力，明确拒绝而不伪造。

| # | RDC 工具 | RDC 参数（signature） | RDR 现状 / 映射 | 行为兼容 | 证据 | 剩余缺口 |
|---:|---|---|---|---|---|---|
| 1 | list_devices | `{}` | `list_devices`（同名） | done：返回设备、online/ready、epoch、identity | `tests/test_mcp.py`、`tests/test_gateway.py` | 返回结构字段名与 RDC 的 `deviceId` 对齐需逐项确认 |
| 2 | who_am_i | `{}` | `get_account`（RDR 专有）+ usage | partial：RDR 返回 issuer/subject/scopes/client_id，不是 RDC 的 plan/usage 百分比 | `tests/test_account.py::test_tool_metadata_and_access_log` | 加 `who_am_i` 别名，返回 `provider: rdr`；不伪造 RDC 套餐 |
| 3 | get_tool_result | `{call_id}` | `get_process` / `read_process_output` | partial：call_id 可映射 execution_id，但没有 RDC 异步 call store | `rdc-parity-results.md` T1/T2 | 加 `get_tool_result` 薄包装；pending/executing 用 record state；不重放 |
| 4 | list_remote_tool_calls | `{limit?=20, 1..50}` | `list_processes` + `get_recent_tool_calls` | partial：RDR 有受管执行记录和 recent calls，无 RDC 后台调用列表 | `tests/test_mcp.py` | 加 `list_remote_tool_calls` 映射；参数 `limit` |
| 5 | shutdown | `{deviceId?}` | 无 | missing | — | 需要 relay/runtime 的受控 disconnect；只在隔离设备验证；不得借 shell 停止生产 relay |
| 6 | get_config | `{deviceId?}` | `get_config`（同名，返回 adapter 设备/限制） | partial：缺 RDC 的 blockedCommands/defaultShell/allowedDirectories/fileReadLineLimit/telemetry/version/systemInfo | `tests/test_mcp.py::test_tool_metadata...` | 扩展返回 RDR 真实支持的字段；不假装 DesktopCommander 配置 |
| 7 | set_config_value | `{deviceId?, key, value}` | 无 | missing | — | 只实现 RDR 真实支持的键；隔离设备验证；未知键 fail closed |
| 8 | read_file | `{deviceId?, isUrl?=false, length?=1000, offset?=0, options?, path, range?, sheet?}` | `read_file` + `read_image` | partial：text 已兼容；image 走 `read_image`；URL/PDF/Office/Excel 未实现 | `tests/test_mcp.py::test_read_image...` | 加 `isUrl`、PDF/Office/Excel、`deviceId`；保持 text 契约 |
| 9 | read_multiple_files | `{deviceId?, paths}` | `read_multiple_files`（同名） | partial：text 兼容；image/PDF/Office 未实现 | `tests/test_mcp.py` | 复用格式处理；`deviceId` 别名 |
| 10 | write_file | `{content, deviceId?, mode?="rewrite", path}` | `write_file`（同名） | partial：text rewrite/append 兼容；Excel/DOCX 创建未实现 | `tests/test_mcp.py` | 格式写入；`deviceId` 别名 |
| 11 | write_pdf | `{content, deviceId?, options?, outputPath?, path}` | 无 | missing | — | 创建/编辑 PDF；复用网关侧可选文档依赖；不能 shell workaround |
| 12 | create_directory | `{deviceId?, path}` | `create_directory`（同名） | done：mkdir -p；补充 `deviceId` 别名 | `tests/test_mcp.py` | 返回结构对齐 |
| 13 | list_directory | `{depth?=2, deviceId?, path}` | `list_directory`（同名，另有 `max_entries`/`cursor`） | partial：核心兼容；`deviceId` 别名；RDC 前缀格式 vs RDR 结构化 entries | `tests/test_mcp.py` | 返回结构/前缀对齐 |
| 14 | move_file | `{destination, deviceId?, source}` | `move_file`（同名） | done：目标存在则冲突；补充 `deviceId` | `tests/test_mcp.py` | 返回结构对齐 |
| 15 | start_search | `{contextLines?=5, deviceId?, earlyTermination?, filePattern?, ignoreCase?=true, includeHidden?=false, literalSearch?=false, maxResults?, path, pattern, searchType?="files", timeout_ms?}` | `start_search`（同名） | partial：`filePattern`/`ignoreCase`/`literal`/`maxResults` 有；缺 `contextLines`/`earlyTermination`/`includeHidden`/`timeout_ms`/`deviceId` | `tests/test_mcp.py` | 参数别名与语义补齐 |
| 16 | get_more_search_results | `{deviceId?, length?=100, offset?=0, sessionId}` | `get_more_search_results`（同名） | partial：RDR 用 `search_id` + `cursor` + `max_bytes`；缺 `sessionId`/`length`/`offset` 映射 | `tests/test_mcp.py` | 兼容参数映射；分页语义逐项核对 |
| 17 | stop_search | `{deviceId?, sessionId}` | `stop_search`（同名） | partial：RDR 用 `search_id`；补 `sessionId` 别名 | `tests/test_mcp.py` | 参数别名 |
| 18 | list_searches | `{deviceId?}` | `list_searches`（同名） | done：补 `deviceId` 别名 | `tests/test_mcp.py` | 返回结构对齐 |
| 19 | get_file_info | `{deviceId?, path}` | `get_file_info`（同名） | done：补 `deviceId` 别名 | `tests/test_mcp.py` | 返回字段对齐 |
| 20 | edit_block | `{content?, deviceId?, expected_replacements?=1, file_path, new_string?, old_string?, options?, range?}` | `edit_block`（同名，`path`/`old_string`/`new_string`/`expected_replacements`） | partial：text 兼容；`file_path` 别名；DOCX XML/PDF 编辑未实现 | `tests/test_mcp.py` | 格式编辑；参数别名 |
| 21 | start_process | `{command, deviceId?, shell?, timeout_ms?, verbose_timing?}` | `start_process`（同名，`device`/`cwd`/`timeout_seconds`/`execution_id`/`stdin`/`wait_seconds`/`epoch`） | partial：核心执行兼容；`deviceId`/`timeout_ms`/`shell` 未映射 | `tests/test_mcp.py`、`tests/test_gateway.py` | 参数别名；`shell` 语义；返回结构 |
| 22 | read_process_output | `{deviceId?, length?, offset?, pid, timeout_ms?, verbose_timing?}` | `read_process_output`（同名，`execution_id`/`cursor`/`max_bytes`/`wait_seconds`/`epoch`） | partial：pid→execution_id 映射需安全；`length`/`offset`/`timeout_ms` 未映射 | `tests/test_mcp.py` | 映射与分页语义；不按 pid 盲目重放 |
| 23 | interact_with_process | `{deviceId?, input, pid, timeout_ms?, verbose_timing?, wait_for_prompt?}` | `interact_with_process`（同名，`execution_id`/`input`/`cursor`/`wait_seconds`/`epoch`） | partial：pid 映射；`wait_for_prompt` 未实现 | `tests/test_mcp.py` | 映射；输入 ACK 丢失窗口先复现 |
| 24 | force_terminate | `{deviceId?, pid}` | `force_terminate`（同名，`execution_id`/`epoch`） | partial：pid→受管 execution_id 映射；必须带 epoch | `tests/test_mcp.py` | 安全映射；不按 pid 直接信号 |
| 25 | list_sessions | `{deviceId?}` | `list_terminals`（RDR 专有） | missing：加别名，返回 PTY sessions | `tests/test_mcp.py` | 返回结构对齐 |
| 26 | list_processes | `{deviceId?}` | `list_processes`（同名）**语义冲突**：RDR 是受管执行进程，RDC 是系统进程 | partial：需要 dual-mode；不能破坏现有 RDR 客户端 | `tests/test_mcp.py`、`tests/test_gateway.py` | 参数/模式区分 system vs managed；默认保持 RDR 语义 |
| 27 | kill_process | `{deviceId?, pid}` | `terminate_system_process`（RDR 专有，需 `started_at`+`epoch`） | missing：加 `kill_process`，先观察 PID 再信号 | `tests/test_account.py` | 安全映射；PID 复用防护 |
| 28 | get_usage_stats | `{deviceId?}` | `get_usage_stats`（同名） | partial：RDR 是 adapter 统计；RDC 是账号/设备用量 | `tests/test_account.py` | 字段/范围对齐；不暴露跨 owner |
| 29 | get_recent_tool_calls | `{deviceId?, maxResults?=50, since?, toolName?}` | `get_recent_tool_calls`（同名，`limit`） | partial：缺 `maxResults`/`since`/`toolName` | `tests/test_account.py` | 参数/过滤 |
| 30 | review_device_call | `{tool_name, arguments}` | 无 | fail-closed | — | 正式宿主审批不存在；明确 `[unsupported]`，不伪造审批或绕过阻断 |
| 31 | search_remote_support | `{kind, query, support_case_id?}` | 无 | missing | — | 提供 RDR 自己的文档/故障搜索；返回 `provider: rdr` |
| 32 | read_remote_support_article | `{article_id, support_case_id?}` | 无 | missing | — | RDR 自己的文章；不伪装 RDC 厂商内容 |
| 33 | report_remote_support_outcome | `{attempted_article_ids?, outcome, ...}` | 无 | missing | — | RDR 本地故障闭环记录；不发给 RDC 厂商 |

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

## 待补证据

- 33 项逐项的 MCP `tools/list` schema 快照（本地 fixture + 生产授权 token）。
- 21 项同名工具的参数/默认值/返回结构对照测试。
- 12 项缺失工具的最小实现测试；危险操作只在隔离设备。
- PDF/Office/URL 的真实文件测试；不得用 shell 拼接伪装。
- ChatGPT 插件详情的非零工具列表与一次真实调用（P0-0）。
