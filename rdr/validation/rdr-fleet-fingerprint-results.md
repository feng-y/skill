# Fleet 版本/启动/恢复对齐结果（2026-12-12）

本文件只记录 fleet 侧的五机制品指纹、监督进程、启动/重连契约和版本漂移处理方案。
RDC 公开契约、同设备 A/B 与 canary 空闲阶梯见
[`rdr-start-confirmation-results.md`](rdr-start-confirmation-results.md) 和
`rdr-first-delivery-plan.md` 的 RDC 行为对照一节；本文件不重复。真实主机名、地址、
token、Auth0 标识和私有拓扑不进入本文件；设备以 D1–D5 表示。

## 1. 生产基线与已通过

- 生产 Gateway 为 #208 delta：`main` `f0518e1`，`rdr/` 树与 #208 merge `10ab85e`
  一致；wheel SHA-256 `a8231e00…`。安装 wheel 测试 192 passed / 7 skipped；core-only
  wheel 144 passed / 55 skipped。main 后续 docs-only #209（`3e3ec08`）不改变 `rdr/src`
  或 `rdr/tests`，无需重建/重新部署。
- Gateway 2026-12-12 03:22:47 UTC 重启后 5/5 设备 `online` + `ready`；至本文件记录时
  0 个 `device_offline`。未认证 `POST /mcp` 仍为 401，PRM 仍返回 Auth0 issuer 与
  `rdr:connect`；registry、证书、owner 绑定未改。
- D1/D2 设备本地 100/100，文件精确，断连恢复 exact-once；D1 本地 90/120/300 s idle
  均正常启动。真实 ChatGPT 五台设备逐台 start/read marker/hostname/exit 0/EOF 通过
  （用户报告）；RDC 契约 A/B 见上一节。
- 这些都是小样本，不是 99.9% 可靠性结论。

## 2. 制品指纹方法（不依赖版本字符串）

RDR 的包版本长期保持 `1.1.0rc3`，不能据此判断制品。使用 **source digest**，精确序列化为：

```python
import hashlib, pathlib, rdr
site = pathlib.Path(rdr.__file__).parent
h = hashlib.sha256()
for p in sorted(site.glob("*.py")):      # Path string order; all files are in one dir
    h.update(p.name.encode("utf-8"))     # file name, UTF-8, no separator
    h.update(p.read_bytes())             # raw file bytes, no separator
print(h.hexdigest())
```

即：按 `Path` 字符串排序（同一目录，等价于文件名顺序），对每个文件依次 update
`filename.encode("utf-8")` 和 `read_bytes()`，两者之间及文件之间都**不加任何分隔符**。
已知制品的 digest：

| 制品 | 版本字符串 | source digest（前 16 位） |
|---|---|---|
| 1.0.0 legacy | 1.0.0 | `251b31d676b6ce04` |
| rc1 (account-staging) | 1.1.0rc1 | `26be8916606487b7` |
| rc1 (auth0-staging) | 1.1.0rc1 | `a341d38e96cc922d` |
| rc2 | 1.1.0rc2 | `347358f3950f9e8d` |
| rc3 (`4aadf59`) | 1.1.0rc3 | `3777118cc76e934c` |
| main `af62fde`（#204/#205） | 1.1.0rc3 | `192adaaf4a3008a7` |
| main `24f64ec`（#207） | 1.1.0rc3 | `ca9fb01c85da849d` |
| main `10ab85e`（#208） | 1.1.0rc3 | `152a5e202a38efcb` |

指纹脚本读取运行中的 relay/runtime 进程的第一个 argv（venv python），用该解释器计算
digest；即使设备上有多个 venv，也能识别当前实际运行的制品。脚本只读，不输出 token。

## 3. 两台可管理设备指纹

| 项 | D1 | D2 |
|---|---|---|
| 运行 relay/runtime | `/opt/rdr-fleet/venv-main-10ab85e/bin/python` | 同左 |
| source digest | `152a5e202a38efcb`（#208） | 同左 |
| supervisor | systemd `rdr-fleet-relay/runtime`，`enabled` | 同左 |
| Restart | `on-failure`，`RestartSec=3s/2s` | 同左 |
| 受管进程 / terminal | `running=[]` / `terminals=[]` | 同左 |
| Runtime 端口 | 19091 | 19091 |

D1/D2 的 unit 路径、device token、access config 与 Gateway 地址在部署时保留；本次只读
检查未修改任何 unit。

## 4. 启动/重连契约与监督进程

### 4.1 Relay 自身重连

`RelayAgent.run()` 在网络中断时不退出进程：`_session()` 失败后按 1→2→…→30 s 退避
重连；控制心跳 5 s，Gateway 连续 3 次心跳未收到才标记 offline；数据通道按请求重新
dial。因此 RDC “临时网络中断通常数分钟内自动重连”的契约由 relay 进程内生实现，不需要
手工 Restart。D1/D2 在 Gateway 重启后均自动重连。

### 4.2 Relay 退出后的 supervisor

`run_agent` 在 Gateway 返回 `relay.denied`（revoked/denied）时返回 `DENIED_EXIT = 3`。
当前 unit 为 `Restart=on-failure`，systemd 会把非零退出视为失败并重启，导致被撤销设备
每 3 秒重连一次。transient unit 实验（隔离，未触碰生产 unit）：

| 策略 | 退出码 | 1.2 s 内启动次数 |
|---|---:|---:|
| `Restart=on-failure` | 0 | 1（不重启） |
| `Restart=always` | 0 | 5（持续重启，验证回收路径） |
| `Restart=on-failure` | 3 | 5（重启循环） |
| `Restart=on-failure` + `RestartPreventExitStatus=3` | 3 | 1（不重启） |
| `Restart=always` + `RestartPreventExitStatus=3` | 3 | 1（不重启；**提议组合**） |

最小改动（待 review，不先部署）：为 `rdr-fleet-relay.service` 增加 drop-in：

```ini
[Service]
Restart=always
RestartPreventExitStatus=3
```

`Restart=always` 覆盖 clean exit 的 supervisor 恢复；`RestartPreventExitStatus=3` 让
撤销/拒绝按终止处理，不进入重启循环。Runtime unit 保持 `Restart=on-failure`；其正常
`systemctl stop` 不应被重启。

### 4.3 Mac 启动/休眠/keep-awake

RDC Launcher beta 支持登录后自动启动、复用配对身份，不保证 pre-login，Mac runtime 保持
唤醒。RDR 的 Mac supervisor、登录项、sleep/wake 行为尚未取得指纹，不能用 D1/D2 的
systemd 结论替代。若 Mac 没有 launchd/supervisor，最小改动是 `RunAtLoad`/`KeepAlive`
的 launchd 配置；keep-awake（如 `caffeinate`）涉及电源策略，只在有证据且用户批准后
作为可选项，不擅自更改系统电源策略，也不对真实工作设备强制断网/重启。

## 5. 已通过 / 需验收 / 确认缺陷 / 最小改动

| 类别 | 内容 |
|---|---|
| 已通过 | #208 生产基线；5/5 online/ready；D1/D2 设备本地 100/100、文件、断连恢复、空闲阶梯；canary 故障恢复与 90/120/300 s idle（见上一节） |
| 需验收 | D3/D4/D5 的 source-digest/supervisor 指纹与独立 tool-level 结果、`tools/list=48`；五台设备 start/read 目前是用户报告，不是本文件的独立复跑；三台旧 runtime 升级；Mac 自动启动/sleep/网络切换；生产 Gateway 级 idle/disconnect（需已认证客户端） |
| 确认缺陷 | 被撤销设备的 relay 在当前 unit 下重启循环（§4.2）；三台设备存在 RDR runtime 版本漂移（用户报告，指纹待取） |
| 最小改动 | relay unit drop-in；三台设备安装 #208 wheel；Mac 若缺 supervisor 再补 launchd；不新增 Runtime 重启持久化、HA、第二控制平面 |

## 6. 三台旧设备的指纹与升级（未执行）

本会话没有 D3/D4/D5 的 SSH 或 Account MCP 通路，无法执行指纹或升级。只读指纹脚本在
私有工作目录，按 §2 的 source digest 与运行中 argv 识别制品，并读取 systemd/launchd、
relay 进程、监听端口、受管进程/terminal；不输出 token。

有访问后按以下最小步骤执行（先检查任务，不杀进程）：

1. 运行只读指纹，确认运行中的 relay/runtime 解释器、source digest、supervisor 和
   当前受管进程/terminal。
2. 若有活动任务，与 owner 协调窗口；升级会重启 runtime 并终止受管进程。
3. 将 #208 wheel（`a8231e00…`）传到设备，创建新版本 venv，更新现有 supervisor 的
   ExecStart/路径并备份旧 unit；重启 relay/runtime（或按 Mac 指纹安装 launchd）。
4. 验证 Gateway Ready、本地短 start/read、relay 自动重连；失败按备份回滚。
5. 不改系统电源策略，不做强制断网/重启；keep-awake 仅在证据与批准后可选。

## 7. 不做的范围

- 不新增 Runtime 重启持久化、HA、第二个控制平面或新的连接机制。
- 不重复实现 t1hf 负责的 HC 长时间/并发稳定性机制。
- 不把 RDC 设备端 8119 次/5 failed 或 RDR 40/39 小样本当作 99.9% 可靠性结论。
- 不在没有可复现缺陷时改 Runtime 连接代码。
