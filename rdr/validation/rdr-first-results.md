# RDR First / RDC Fallback — 证据记录

对应计划：[`rdr-first-delivery-plan.md`](rdr-first-delivery-plan.md)。本文件只记录实际运行
过什么、在哪个 artifact 上运行、看到了什么。私有主机名、账号、client ID、subject、token
和部署路径不进入本文件；原始输出保存在任务私有目录。

## 2026-12-11 接手基线

| 检查 | 命令 / artifact | 结果 |
|---|---|---|
| 工作树 | `origin/main` `5e9c1d5`，独立 worktree | clean |
| RDR 开发 suite | `cd rdr && PYTHONPATH=src python3 -m pytest -q`（Python 3.10.12） | 127 passed, 23 skipped |
| 跳过原因 | 未安装可选 `mcp` 依赖 | MCP / gateway 测试按设计跳过 |
| 公网未认证 MCP | `POST $PUBLIC_URL/mcp` | `401`，`WWW-Authenticate` 带 `resource_metadata` |
| RFC 9728 文档 | `GET $PUBLIC_URL/.well-known/oauth-protected-resource/mcp` | `resource` 与 `$PUBLIC_URL` 一致；`authorization_servers` 为配置的 Auth0 issuer；`scopes_supported=["rdr:connect"]` |
| 生产 Gateway unit | systemd `active/running` | MCP loopback HTTPS；Relay 公网 TLS；未认证请求 401 |
| 生产 registry | 只读统计 | 3 台设备，均有 owner，未撤销 |
| 设备在线 | Gateway journal | 3 台设备 `gateway.device_online`；无 `device_offline` |
| Token 拒绝 | Gateway journal | 切换后出现 `gateway.token_rejected`，`reason=DecodeError` |
| Auth0 client 探测 | `/authorize`（错误 redirect URI） | 返回 callback URL mismatch，说明 client 存在；不是 unknown client |
| Auth0 device grant 探测 | `/oauth/device/code` | `unauthorized_client`；未知 client 返回同样错误，不能据此判断 app 类型 |
| yhn | SSH 只读 | Debian 12；旧版 `rdr`；无运行中 Runtime；无 account CLI |
| yhn2 | SSH 只读 | Gateway 主机；无 Runtime；account registry 无 yhn/yhn2 |

### 解释与边界

- `DecodeError` 发生在 JWT 解码/验签阶段。现有日志没有记录 token 形状，因此无法区分
  opaque token、audience 不匹配、issuer 不匹配或非 JWT bearer。T1.1 增加非 secret 形状
  诊断后再判断。
- 未认证 discovery 正常，不代表 ChatGPT 已能加载工具。`tools/list` 需要有效 bearer；
  在 T1.2/T1.3 完成前，ChatGPT 真实客户端验收保持 `blocked`。
- 生产只读检查没有修改 unit、registry、证书、设备绑定或入口。

## 已有验收记录对照

| 能力 | 已有证据 | 本次是否重做 |
|---|---|---|
| Runtime exec / PTY / 文件 / 搜索 / 断连恢复 | `rdc-parity-results.md` T1、`agent-native-results.md` | 否；只在真实设备 workflow 上复验 |
| MCP stdio 工具面 | `rdc-parity-results.md` T2、`tests/test_mcp.py` | 否；新增诊断用例 |
| Gateway / Relay / OIDC / owner 隔离 / 撤销 / 重连 | `rdc-parity-results.md` T3、`account-pairing-results.md`、`account-staging-results.md` | 否；只补真实 ChatGPT 客户端与生产只读核对 |
| 真实 hc fixture | `tests/test_mcp.py::test_real_hc_fixture`（opt-in） | 否；用于 workflow A 的本地基线 |
| Agent workflow（搜索/编辑/进程/PTY/重连） | `tests/agent_scenario.py` | 否；映射到 workflow A/B |

## 待填

- T1.1 token 拒绝诊断的测试与生产观测。
- T2.x 真实 PNG/JPEG 的 ImageContent 证据。
- T3.x yhn 隔离 Runtime / relay / 配对证据；yhn2 拓扑决策。
- A–E 真实 workflow 的调用次数、耗时、失败类别。
- T4–T6 的策略、恢复窗口复现与账号诊断证据。

## 2026-12-11 P0-0：工具注册为 0

用户确认 ChatGPT 插件详情为 0 个已发现接口，不是模型不选择工具。按 OpenAI 官方
`connect-chatgpt` / `build/auth` / `reference` 核对后，先做最小兼容与可观测性，不开放
任何执行、文件、设备数据，也不移除 JWT/owner 鉴权。

缺少 `securitySchemes` 或 metadata 改造本身不是已证实的根因；本 PR 不宣称修复成功。
真实 ChatGPT 请求出现后才能定根因。

| 检查 / 变更 | 证据 | 结果 |
|---|---|---|
| 每个工具带 `_meta.securitySchemes=[{"type":"oauth2","scopes":["rdr:connect"]}]` | `tests/test_account.py::test_tool_metadata_and_access_log` | pass；stdio adapter 不声明 OAuth；不作为根因修复声明 |
| 工具注解 `readOnlyHint`/`destructiveHint`/`openWorldHint` | 同上、`tests/test_mcp.py::test_tool_metadata_for_direct_adapter` | pass；读工具只读，命令/PTY 输入 open-world + destructive |
| `gateway.http`：认证前有界读取 method；request_id/status/rpc/rpc_state/UA/elapsed；无 header/body/params/result | `test_tool_metadata_and_access_log`、`test_unauthenticated_request_still_logs_rpc_method` | pass；无 token 的 `initialize` 请求返回 401 仍记录 `rpc=["initialize"]`、`rpc_state="body"` |
| `tools/list` 实际数量与请求关联 | `test_tool_metadata_and_access_log` | pass；`gateway.http` 的 `tools_count == len(listed)`，按 `request_id` 关联；空数组 vs 非空可区分 |
| token 拒绝诊断：固定 reason、封顶 segment、固定 header 类别、claim 存在性、allowlist 布尔；无库异常原文/header/claim 值 | `tests/test_account.py::test_rejected_token_diagnostics_are_non_secret` | pass；opaque、native profile、wrong audience、other client、非字符串 client_id/sub 均 401 |
| 诊断不影响认证结论 | 同上 | pass；非字符串 claim fail closed，不出现 500；`_shape` 异常被吞掉并标记 `shape_error` |
| 纯 OAuth 决策 | 本文件与计划 T0.4 | 保持服务端 JWT；未实现混合 OAuth |
| 全量回归 | core: `PYTHONPATH=src python3 -m pytest -q`；mcp: `PYTHONPATH=src /tmp/rdr-mcp-venv/bin/python -m pytest -q --ignore=tests/test_conpty_contract.py` | core 127 passed / 27 skipped；mcp 145 passed / 7 skipped |

尚未完成（真实客户端）：

- 用受授权 token 对生产执行 `initialize` + `tools/list` + `list_devices`。当前没有可用的
  真实 access token；模拟 JWT 不作为验收。
- ChatGPT 插件详情非零工具与成功调用。需要用户按 Refresh 流程操作。
- 生产 `gateway.http` 观测：待部署后确认 ChatGPT 是否到达 `tools/list` 以及 status。

本轮可部署 artifact（未部署，需批准）：

| 项目 | 值 |
|---|---|
| 部署 commit | `6c17135e731f2f8ce61d18b9978d7dc8f1b96f22` |
| wheel | `rdr/dist/rdr_runtime-1.1.0rc2-py3-none-any.whl` |
| wheel SHA-256 | `02554335460b596a9634963ccde55cba995a47ac36c70a2e24e47a6eda31acfd` |
| sdist SHA-256 | `79f3c4d2f6673b436700a51b0aaffc1597665659bce86a975043bc8c634e0ad7` |
| `build.sh` | rc=0；core wheel venv 125 passed / 27 skipped；`wheel[mcp]` 146 passed / 6 skipped；`version: 1.1.0rc2` |
| wheel 源文件核对 | 25/25 个 `rdr/*.py` 与 commit `6c17135` 逐字节一致；无缺失/多余；无 tests；METADATA version 1.1.0rc2 |
| 工具数 | 34（21 同名 + 13 RDR 专有；本 P0-0 commit 不新增工具；`get_account`/`read_image` 在后续分支） |
| 工具元数据快照 | 34/34 带 `_meta.securitySchemes=[{"type":"oauth2","scopes":["rdr:connect"]}]` 与 annotations |

部署风险 / 回滚：

- 生产操作由 controller 审核后执行；本分支未部署。
- 风险：Gateway 重启期间 MCP 请求短暂不可用；设备 Relay 自动重连，registry 不变；只新增日志与
  工具 metadata，JWT/owner/scope 鉴权逻辑不变。AccessLog 只对 `POST /mcp` 做最多 64 KiB / 1 s
  的认证前有界读取，其余请求直接透传；不记录 token、header、参数或结果正文。
- 回滚：恢复原 unit 的 rc1 `ExecStart` 并重启；registry、证书、设备绑定、client ID/subject
  allowlist 均未改动，无需数据迁移。

最短刷新步骤（部署/重启后）：

1. ChatGPT → Plugins/Connectors → RDR 连接 → **Refresh**（官方 `connect-chatgpt` 的更新流程）。
2. 若无 Refresh 或列表仍为 0：删除并重新添加 connector（清除空工具列表缓存；可能需要重新
   OAuth 同意）。不要先改 Auth0 或协议。
3. 新建会话（旧会话会缓存工具列表），打开插件详情确认真实工具数非零。
4. 若仍为 0：查 Gateway journal 的 `gateway.http`：
   - 没有 `initialize`/`tools/list` 请求 → 客户端未发起，继续检查连接/缓存。
   - 有请求但 status=401，且伴随 `gateway.token_rejected` → 按 `reason`/`segments`/`aud_matches`/
     `client_id_allowed` 判断 Auth0 API profile/audience 或 client allowlist。
   - status=200 但 ChatGPT 仍 0 → 继续核对 `securitySchemes`/annotations/客户端版本。

## 2026-12-11 生产部署回执（controller）

controller 已把 commit `6c17135` 对应、wheel SHA-256
`02554335460b596a9634963ccde55cba995a47ac36c70a2e24e47a6eda31acfd` 的 rc2 安装并切换到
生产 Gateway。以下为脱敏证据：

| 检查 | 结果 |
|---|---|
| 部署 | rc2 wheel installed/switched；旧运行环境和 unit backup 保留 |
| Relay | 3/3 `online/ready` |
| public PRM | 200 |
| 未认证 `initialize` | 401；`gateway.http` 记录 `rpc=["initialize"]`, `status=401` |
| registry | 内容不变 |
| Auth0 / owner | 未改；ChatGPT Primary 连接和 `rdr:connect` 仍存在 |
| ChatGPT 工具 | 本会话仍无 RDR 工具；升级后日志只有 controller probe 与无关爬虫请求，尚无真实 ChatGPT `initialize`/`tools/list` |
| 浏览器刷新 | existing-profile grant 缺失，无法由浏览器控制执行；等待用户触发一次实际 Refresh |
| 真实 E2E | 未验收；根因未定，不宣称修复成功 |

这条回执证明新的认证前 method peek 在生产可用：未认证 `initialize` 在 401 时仍被记录。它不证明
ChatGPT 会重新发现工具；需要用户实际 Refresh 后看 `tools_list` 的 `tools_count`。

## 2026-12-11 33 项 RDC 契约

逐项矩阵见 [`rdc-33-tool-matrix.md`](rdc-33-tool-matrix.md)。当前 21 项同名、12 项缺失；
`list_processes` 的 system vs managed 语义冲突、`pid`↔`execution_id`/`epoch` 安全映射、
PDF/Office/URL、`review_device_call` fail-closed 和 RDR-native support 已列入矩阵。
