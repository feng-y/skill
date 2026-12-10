# Chief 本机 Web 验收

Web 复用了 `d5d8a7f` 的浏览器组件、轮询、消息去重、决策表单、
loopback HTTP 服务和打包方式。浏览器从 CLI 的 Goal catalog 选择
Profile。交办沿用 `Store.create_todo`，消息沿用 `group.say`，
决策沿用 `Store.answer`。用户显式使用 CLI 选定原生 Chief Session。
Web 进程没有 hc 操作入口。浏览器读取和写入同一个 Goal Profile。

## 复跑

在 `skills/chief-time` 构建 Web wheel，并将 wheel 安装到新的 venv。

```sh
npm --prefix web ci
npm --prefix web run typecheck
npm --prefix web test
npm --prefix web run build
python -m pip wheel --no-deps .
python -m venv "$TEST_VENV"
"$TEST_VENV/bin/pip" install --no-deps ./chief_time-0.1.0rc8-py3-none-any.whl
python -m unittest discover -s tests -v
```

为真实浏览器测试准备一个空的专用 hc core。使用较短的私有
`HC_SOCKET` 路径。设置独立的 `XDG_STATE_HOME` 和
`PI_CODING_AGENT_DIR`。Pi 使用已经授权的 Provider。让 core 从只含必要
变量的用户 shell 启动，将 Provider 凭据从环境传给 Pi。
从同一用户 shell 运行测试。用真实的 core ID，测试会拒绝非空 core。

```sh
npm --prefix web run e2e:real -- \
  --cli "$TEST_VENV/bin/chief-time" \
  --work "$EVIDENCE_DIR/browser-run" \
  --core "$TEST_CORE_ID" \
  --model "$CONFIGURED_PI_MODEL" \
  --chrome "$CHROME_BINARY"
```

测试从安装后的 Web 打开 Chromium，在浏览器交办两个 Goal。它只为
其中一个 Goal 启动隔离的 Pi Chief 和 Driver。浏览器消息经真实 wake 被
Pi 读取，Pi 的原生最终回复经 Driver 入账。测试检查待决策和进展，
在浏览器提交决策，再从相同 Profile 的 CLI 读回。测试关闭 Web，
通过 CLI 提交新消息并等待同一个 Pi Session 完成新一轮，随后重开
Web 检查历史。测试停止专用 Driver，让 Pi `/quit`，核对退出码。

`receipt.json` 保存输入消息、原生回复、wake、决策及恢复后的回复 ID。
`exit.json` 保存退出回执。浏览器截图、hc 回执、Profile SQLite 和原生
Session 原件保存在指定证据目录，供本机核查。原始日志和启动能力凭据
留在本地。此测试使用有限制的 Pi 工具和一个受控的研发决策，验收范围
是浏览器与 Chief 的真实往返，不测多项目业务交付或远程 Runtime parity。

## Mac 验收

按 [Web 启停方式](../../skills/chief-time/README.md#本机-web) 在
lemon_32t 使用独立 venv 启动候选。Mac 主会话已用授权 SSH 入口
打开单 Goal 预览并写入一条可由同一 Profile 读回的消息。候选使用
同一 SSH 入口，转发目标改为候选的 loopback 端口。Mac 浏览器在同一个受控 Goal 核对页面、会话、刷新、Goal
切换、发消息和决策读回。真实部署时的候选服务与原有 Chief 安装、
Driver 及 Web 预览可以各用自己的进程和端口。
