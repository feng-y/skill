# RDR 长连接恢复结果（2026-12-13）

基线：`origin/main` `b8ac581`。本文件记录脱密后的生产观测、隔离复现、最小修复、测试与
仍未验证的边界。设备名、账号、凭据与部署细节不进入本文件。

## 1. 生产观测（脱敏）

- 控制链日志：主设备（下称 Mac）`gateway.device_offline` 48 次，其中 45 次原因为心跳
  `TimeoutError`；`relay_sessions` 49。同一窗口另外三台约各 2 次，另一台 0 次。
- Runtime epoch 在窗口内未变化，说明 Runtime 没有重启；Relay 每次掉线后都重新建立控制
  连接（sessions = offline + 1）。
- Mac 由 launchd 自动启动并保活，另有独立的 `caffeinate` assertion；本轮没有取得 Mac 侧
  的 sleep/wake、网络切换或进程日志，不能证明 RDR 能管理该 assertion，也不修改全局电源
  策略。

## 2. 机制判断

Gateway 的 `_control` 以 `3 × heartbeat`（默认 15 s）为静默窗口：窗口内没有
`relay.status` 就记录 `TimeoutError` 并关闭该控制连接。生产观测只能证明“Gateway 在 15 s
内没有收到控制帧”，它同时符合以下两类原因：

1. 设备进程整体冻结：主机休眠、进程被挂起或网络路径中断。此时 Relay 无法发送任何帧，
   Gateway 的掉线判断是事实，不是协议缺陷。
2. 旧实现的协议缺陷：Relay 的心跳发送被本地 readiness `probe()` 串行阻塞。`probe()` 每次
   新建一个本地 client，最长等待 10 s；当它比 Gateway 静默窗口更慢时，控制连接仍然健康，
   设备却被判离线并反复重连。

第 2 类已在本机复现。第 1 类无法从 Gateway 单侧日志区分，需要设备侧 sleep/wake 或网络
日志；本轮没有取得。

## 3. 本地复现（修复前）

Fixture：真实 `rdr-gateway` + `rdr-server` + 进程内 `RelayAgent`，Gateway heartbeat 0.5 s
（静默窗口 1.5 s）。只把 `RelayAgent.probe()` 放慢到 2 s，Runtime 与 TCP 控制连接均正常。

修复前观测：

```text
{'device': 'slow', 'online': False, 'ready': False, 'relay_sessions': 2}
```

设备在 Runtime 可用、控制连接可建立的情况下被判离线，并发生第二次连接。根因是
`heartbeat()` 先 `await self.probe()` 再发送 `relay.status`，第一次状态帧已经晚于静默窗口。

## 4. 修复

`rdr/src/rdr/relay.py`：

- readiness probe 与心跳发送解耦。`probe_loop()` 按自己的节奏采样 Runtime，保存最近一次
  `{ready, error, identity, epoch}`；`heartbeat()` 每 `interval` 发送最近一次状态。
- 首帧最多等待 `interval`：probe 很快时首帧仍带真实 readiness；probe 更慢时先发送
  `ready=false, error="no probe yet"`，presence 不再被阻塞。
- 断开时同时取消并回收 heartbeat 与 probe 任务。
- 该 probe 只读，不重放业务命令；at-most-once 与 epoch fencing 不变。

`rdr/src/rdr/gateway.py`：

- `gateway.device_offline` 增加 `session_seconds`、`last_seen_seconds`、`beats`（本次会话
  收到的 `relay.status` 数）。部署后，若仍出现 `TimeoutError` 且 `beats` 很高，说明整个
  Relay 进程或网络路径在此前一直正常、随后整体静默，指向主机休眠/网络中断；若 `beats`
  很少，则指向连接建立后从未上报 readiness。日志不含命令、输出、文件内容或凭据。

修复后同一复现：

```text
online=True, ready=True, relay_sessions=1; gateway.device_offline beats>0
```

## 5. Token 与刷新边界

- ChatGPT 的 OAuth access token 由 ChatGPT 自己持有和刷新；Gateway 只做无状态 JWT 校验
  （iss/aud/exp/signature）。RDR 不在服务端刷新 ChatGPT token。token 过期时 Gateway 返回
  401，客户端应刷新后重试；刷新失败或缺少 `offline_access` 时需要重新授权。该路径本轮
  没有用真实 1/8/24 h ChatGPT 会话验证。
- 本地 `Account._current()` 只在自己的 profile 上刷新：`expires_at > now + 15` 时直接复用；
  进入 15 s 窗口后刷新一次并先保存轮换后的 refresh token。`private_directory` 对 profile
  目录持有 `flock`，同一进程的并发调用和跨进程调用都会串行化，因此不会用同一个 refresh
  token 并发刷新。
- 新增 `tests/test_account.py::AccountRefreshWindowTest`：
  - `test_access_token_lifetimes_reuse_until_the_skew_window`：1 h / 8 h / 24 h 三种
    `expires_at` 都不刷新；`expires_at == now + 15` 时刷新一次，并持久化轮换后的
    refresh token。
  - `test_concurrent_expiry_refreshes_once`：两个并发 `_current()` 只触发一次 refresh，
    两者都拿到新 token。
- 这些是用可控时钟模拟的过期逻辑，不是 1/8/24 h 真实长期在线验证。

## 6. 执行恢复（沿用 #208）

`start_process` 断连后的 fresh-channel `get_process(execution_id, epoch)` 恢复、`not_found`
只表示查询时刻无记录、epoch 变化不重放、at-most-once 语义已在 #208 实现并由
`tests/test_start_recovery.py`、`tests/test_start_registration.py`、
`tests/test_data_channel_fault.py` 覆盖。本轮没有新增重试或重放路径。

## 7. 测试

本机 Python 3.10，`pip install -e 'rdr[mcp]'` 的临时 venv：

```text
PYTHONPATH=src python -m pytest -q
193 passed, 8 skipped, 1 failed, 9 subtests passed
```

唯一失败为 `tests/test_rdc_compat.py::RDCCompatTest::test_device_id_and_pid_aliases`
（`[unsupported] server does not support system.process.v1`）。用 `git archive origin/main`
的干净源码在同一 venv 重跑，同样失败，确认是当前 venv 缺少 system 能力造成的既有环境
差异，不是本次改动引入。

CI（`rdr-platforms`）四组 job 全部通过：Ubuntu 3.10/3.12（约 1m46s/1m54s）、macOS
3.10/3.12（约 2m28s/2m51s）。CI 安装 `rdr[mcp,system]` 并对安装后的 wheel 运行
`tests -q --ignore=tests/test_conpty_contract.py`。

新增 / 变更的 focused tests：

- `tests/test_relay_heartbeat.py::SlowProbeHeartbeatTest::test_slow_probe_keeps_control_presence`
  （修复前失败，修复后通过；同时断言 offline 事件带 `beats`）。
- `tests/test_account.py::AccountRefreshWindowTest`（2 passed）。

## 8. 未验证 / 边界

- 没有 Mac 侧日志，无法证明 45 次 `TimeoutError` 的具体原因是休眠还是网络中断。本修复
  不保证休眠主机保持在线；它消除的是“本地 probe 慢导致健康控制连接被判离线”这一类
  误判，并让下次掉线事件能按 `beats` 与时长区分。
- 没有在真实主设备执行修复后的 100 次无副作用短命令与断连注入；没有生产部署。
- 没有用真实 ChatGPT 会话验证 1/8/24 h token 过期、重新登录、刷新失败。
- 生产观测里的 1037/1038 是 Gateway 请求层统计，不等于端到端 SLO。

## 9. 2026-12-13 追加诊断

控制方通过现有 RDR 连接 macbook，执行只读 `pmset -g log` 的 sleep/wake 窄筛选，没有
匹配。因此 45 次 `TimeoutError` 的休眠/网络成因仍未确认。本轮只补 Mac 侧缺失的诊断
记录，不改变心跳间隔、认证、电源策略或控制连接。

### 9.1 现有日志缺口

- `relay.connected` 会记录控制连接建立。但 Gateway 正常关闭连接时，`_session` 捕获
  `IncompleteReadError` 后直接返回，不写任何会话结束事件。Mac 只能看到“连接过”，
  看不到“何时、为何结束”。
- 没有每会话心跳数、最后一次心跳距结束的时间、心跳发送间隔的最大缺口。
- 没有本地 readiness probe 的耗时和失败计数。慢 probe 在 #214 后不会再导致掉线，
  但无法从 Mac 侧判断唤醒后 Runtime 是否迟迟不响应。
- 没有事件循环整体停摆的证据。主机休眠或进程挂起时，Relay 无法执行任何代码，只能
  在恢复后通过前后两次日志的墙钟时间差看出来。

### 9.2 新增的低成本事件（仅 Relay 侧）

- `relay.probe_slow`：单次 probe 超过 1 秒时记录 `seconds`、`ready`、`error`。正常
  本机 probe 在毫秒级，不会产生该事件。
- `relay.heartbeat_gap`：相邻两次心跳的墙钟间隔超过 `2 × interval` 时记录
  `gap_seconds`。进程被休眠、挂起或事件循环长时间停摆后，恢复时的第一次心跳会触发。
- `relay.session_closed`：每个控制会话结束时记录 `reason`、`welcomed`、
  `session_seconds`、`beats`、`last_beat_age_seconds`、`max_gap_seconds`、`probes`、
  `probe_failures`、`max_probe_ms`、`last_ready`、`last_error`。正常关闭、Gateway
  超时、网络异常和本地取消都会留下结束原因。

这些事件只包含设备名、数值、异常类型和本地 runtime 错误；不记录命令、输出、文件
内容、token 或凭据。

### 9.3 只读采集与关联方法

Mac 侧按 launchd 实际配置读取 Relay 的 stderr 日志：

```bash
launchctl list | grep -i rdr
launchctl print gui/$(id -u)/<label> | grep -iE 'program|stdout|stderr'
tail -n 300 <StandardErrorPath>
grep -E 'relay\.(connected|disconnected|session_closed|probe_slow|heartbeat_gap)' <log>
# 若 launchd 没有配置 StandardErrorPath，改读统一日志：
log show --last 24h --style compact --predicate 'process == "rdr-relay"' | tail -300
```

休眠与网络事件使用更宽的只读筛选，不修改电源策略：

```bash
pmset -g log | grep -iE 'Sleep|Wake|DarkWake|Power|Network' | tail -n 200
pmset -g assertions | grep -iE 'caffeinate|rdr|PreventUserIdleSystemSleep'
log show --last 24h --style compact \
  --predicate 'eventMessage CONTAINS[c] "sleep" OR eventMessage CONTAINS[c] "wake"' | tail -200
log show --last 24h --style compact \
  --predicate 'process == "configd" AND eventMessage CONTAINS[c] "network"' | tail -100
```

Relay 事件的 `at` 是 epoch 秒；Gateway `device_offline` 也带 `at`、`session_seconds`、
`last_seen_seconds` 和 `beats`。用 Gateway 的 offline 时刻减去 `last_seen_seconds`
得到最后一帧时间，再与 Mac 日志、`pmset` 和 `log show` 的同刻记录对齐。若
`relay.heartbeat_gap` 出现在 offline 前，指向主机休眠或事件循环停摆；若日志显示心跳
持续到 offline，而 Gateway 仍超时，指向网络路径或 Gateway 侧问题。

### 9.4 测试与构建

- `tests/test_relay_heartbeat.py` 扩展为同时断言 `relay.probe_slow`、
  `relay.heartbeat_gap` 和 `relay.session_closed` 的字段；通过可控墙钟跳变模拟
  3 秒事件循环停摆。该测试在本轮通过。
- 全量本地测试（忽略已知环境差异 `test_rdc_compat.py`）：
  `187 passed, 1 failed`。失败项为
  `tests/test_process.py::ProcessRuntimeTest::test_stalled_attachment_does_not_block_terminal`，
  单跑通过，属于高负载下的时序抖动，与本轮 Relay 改动无关；以 CI 四平台结果为准。

### 9.5 部署阻塞

- Gateway 主机从本机和一台已接入设备均返回 `Permission denied
  (publickey,password)`，无法读取 journal、部署新 wheel 或重启 Gateway。
- 本会话没有 macbook 的 SSH 或 RDR account 凭据；只能由当前持有 RDR 控制连接的一方
  执行只读采集或受控重启。
- 未部署、未重启任何生产进程，未修改电源策略。候选 wheel 与 SHA 记录在
  `.scratch/rdr-long-connection-recovery-20261213/dist/`，回滚沿用现有
  `deploy_gateway.sh` / `rollback_gateway.sh` 与设备脚本。

## 10. 部署与真实设备验证准备（未执行）

### 10.1 候选制品

- 源码：`origin/main` `823f417`（#214 + 本轮 Relay 诊断）。
- wheel：`rdr_runtime-1.1.0rc3-py3-none-any.whl`，SHA256
  `c9caafbc9118cbc1adc957e7c0667cb01b27fe830ff3c90f2fa78067973ae0d1`。
- 版本字符串仍是 `1.1.0rc3`，与生产相同；部署和回滚都必须以 SHA256 识别制品，不能只看
  版本号。
- 本轮只改 Relay。Gateway 若要同时获得 #214 的 `beats` / `session_seconds` /
  `last_seen_seconds`，需要同一个 wheel；只部署 Mac Relay 也能得到本轮新增的
  `relay.session_closed` / `heartbeat_gap` / `probe_slow`。

### 10.2 回滚准备

Gateway（沿用既有脚本，实际执行前先确认 unit 与备份路径）：

```bash
bash deploy_gateway.sh <wheel> <sha256> <commit>   # 自动保存 unit 备份
bash rollback_gateway.sh /var/backups/rdr-auth0/rdr-account-gateway.before-main-<commit>.service
```

设备（沿用 `deploy_fleet_device.sh` / `rollback_fleet_device.sh` 的同一契约）。Mac 使用
launchd 时，回滚点是旧 venv 路径和旧 plist：

```bash
# 部署前
launchctl print gui/$(id -u)/<label> | grep -iE 'program|stdout|stderr'
cp <plist> /var/backups/rdr-relay/<plist>.before-main-<commit>
# 部署：新 venv 安装 wheel，plist 指向新 venv，kickstart
# 回滚：恢复 plist，launchctl kickstart -k gui/$(id -u)/<label>
```

不要覆盖旧 venv。旧 venv 和旧 plist 备份是回滚依据。

### 10.3 真实设备验证顺序（需 Mac 控制权）

1. 只读采集：按 9.3 读取当前 Relay 日志路径、已有 `relay.connected` /
   `relay.disconnected`、`pmset` 与 `log show`；记录当前 `epoch`、`identity`。
2. 计算并核对 wheel SHA256，不匹配就停止。
3. 在非活跃窗口部署新 Relay，重启后确认 `online/ready`，执行一条无副作用
   `start_process` + `read_process_output`，确认 `exit_code=0` 和完整输出。
4. 等待一次自然空闲或休眠周期。读取 `relay.session_closed`、`relay.heartbeat_gap`、
   `relay.probe_slow`，与 Gateway 的 `device_offline` 及 `pmset` / `log show` 对齐。
5. 如需复测断连恢复：按原 `execution_id` 与 epoch 查询，不重发有副作用命令；确认
   `not_found` 只表示查询时刻无记录。
6. 回滚演练：恢复旧 plist，重启 Relay，确认 `online/ready` 和一条短命令通过。

### 10.4 当前阻塞与需要用户执行的动作

- Gateway 主机拒绝本机和已接入设备的 SSH publickey，不能部署 Gateway 或读取其 journal。
- 本会话没有 Mac 的 SSH 或 RDR account 凭据。当前持有 RDR 控制连接的一方需要执行 10.3
  的只读步骤；部署步骤会短暂中断该控制连接，必须在允许中断的窗口执行。
- 本轮没有部署、没有重启、没有修改电源策略，也没有绕过 SSH 拒绝。

需要用户执行的最小动作：

1. 通过当前 RDR 会话在 Mac 上运行 9.3 的只读命令，返回 Relay 日志路径和最近事件。
2. 决定是否在受控窗口部署 10.1 的 wheel，并提供可用的传输/重启入口。
3. 若希望同时更新 Gateway，提供 Gateway 的合法部署入口；否则只部署 Mac Relay。
