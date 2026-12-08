# Chief Time

Chief Time 是基于原生 Claude Code / Codex 与 hc 的个人研发主管产品。
群聊、Todos、Memory 共享同一持久状态；不依赖 Rook 或独立 Chat Server。

## 安装发行包

产品发布为 `chief-time-<version>.tar.gz`，不包含用户状态或认证配置。
运行环境需 Python 3.10+、hc 及用户已配置的原生 Agent Provider。
发行包内附现有 hc-session 的未修改副本作为备用解析器；优先调用环境中的工具。

```sh
tar xzf chief-time-<version>.tar.gz
cd chief-time
python3 install.py
chief-time doctor
```

默认安装 `~/.local/share/chief-time/releases/<version>-<hash>`，
通过 `current` 和 `~/.local/bin/chief-time` 进入；安装器同时建立
Agents/Claude/Codex 原生 Skill 链接。XDG 可配置，安装不启动 Agent、
不修改 Provider、不接管任何 Worker。升级前停止相应 Profile。安装器拒绝
覆盖不属于本产品的 Skill 或 executable。

## 使用

在原生 hc 会话中显式调用 Chief Skill，或从用户终端：
```sh
chief-time profile-add my-runtime '["claude"]'
chief-time start --profile my-runtime
chief-time doctor --runtime-profile my-runtime
chief-time chat
chief-time stop
```
也可以 `chief-time start --terminal <hc address>` 选定已有会话。
Provider wrapper 通过显式 argv 注册，例如已有 zsh function 使用
`["zsh","-ic","pro_cc"]`。启动失败时查看实际 hc 会话，不绕过原生确认。
默认 stop 只停止自动管理/Driver，不杀 Worker。已有普通用户会话的授权范围
由用户明确提供。仍需登记目标和授权，安装、启动不会授权合入或发布。

## Herdr 桌面

在桌面机器解包相同发行包，执行：

```sh
python3 install.py --desktop-only --machine <hc-machine-alias> \
  --remote-script /absolute/chief-host/current/scripts/chief.py
```

本机控制可用 `python3 install.py --desktop`。远程模式的代码路径与可选
`--profile-root` 属于 Chief 主机，非桌面路径。在 Herdr 命令面板搜索
Chief Time。Mod 通过现有 Herdr exec 与同一个 CLI 通信。

## 迁移 Profile（私有数据）

源端执行：
```sh
chief-time stop
chief-time profile-export /private/chief-profile.zip
```
传输私有 ZIP 至新主机。新主机安装相同或支持该 schema 的发行包，执行：
```sh
chief-time --root /new/private/profile profile-import /private/chief-profile.zip
chief-time --root /new/private/profile doctor
chief-time --root /new/private/profile start --profile my-runtime
```

导出后源 Profile 封存，不再允许启动；失败可重复导出同一 transfer。
导入只能进入不存在的新目录，目标默认为 stopped。用户只导入并启用一个目标。
逻辑成员、任务、授权、决策、Memory、群聊、已发动作及未知动作均保留。
原物理会话先 detached；若原 hc Core 仍可达，Chief 以核心身份与真实 Session/
成员标签自动匹配；否则用户确认新环境的实际 Worker 后执行
`chief-time --root /new/private/profile attach <logical-member-id> <hc-address>`。
已发送动作不重发；未知动作必须使用实际证据结算。
工程仓库、工作目录、Provider 登录和原生 Runtime 文件独立迁移，
不是复制 SQLite 就可以代替。私有 Profile 不应发布 Pages 或提交 Git。
旧工作目录/方案引用保留为事实，需要在目标环境更新。

`service-spec --platform linux|macos --out PATH` 可生成可选 Driver
监督配置。是否有可用 systemd user/launchd、原生 hc 恢复与 Provider
可用性须在目标机器验证。生成配置不启用服务，不承诺无人值守主机重启恢复。

- [操作契约](references/operations.md)
- [Chief Skill](SKILL.md)
