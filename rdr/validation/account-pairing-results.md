# RDR 1.1.0rc1 账号配对结果

## 本地变更

基线为 `3650349`。控制方持有 [配对计划](account-pairing-plan.md)。

| 阶段 | 本地提交 | 实现与证据 |
| --- | --- | --- |
| P1 | `8667fdd` | `rdr account login/status/list/logout` 和 MCP SDK。Gateway 验证 API access token，并保留 `iss`、`sub` 和 API scope。P1 的账号和 Gateway 测试共 9 项通过。 |
| P2 | `2ce16c6` | `rdr account pair/revoke`、独立 Relay token、registry 写锁、管理员 `bind-owner`。P2 的账号和 Gateway 测试共 11 项通过。 |
| P3 | 当前结果文件所在提交 | Keycloak 浏览器 device grant、loopback 回归、Linux/macOS installed-wheel CI 和 `1.1.0rc1` 候选包。 |

## 验证

| 检查 | 结果 |
| --- | --- |
| HTTPS 签名 fixture | 两个 subject 共用同一邮箱，各自登录和操作自己的设备。Gateway 拒绝未知 subject、错误 issuer/audience/signature、过期 token、ID token、machine token、缺少 API scope 的请求，以及跨 owner 调用。 |
| Device grant | 测试覆盖 `authorization_pending`、`slow_down`、到期和可选 audience 参数。CLI 用 access token 登录并 refresh。测试核对目录及文件权限和日志。 |
| Registry 与 Relay | 并发运行 Gateway 登记、重复登记、本地管理员登记、撤销和绑定。registry 保留所有成功写入，冲突只有一个登记成功。管理员绑定保留原 Relay token。Gateway 重启后，Relay 重连并读回原 Runtime 执行记录。撤销关闭连接并拒绝重连。测试通过本机 Runtime 连接继续给已启动的进程写入 stdin，并读回输出。 |
| 真实 Keycloak 26.0.8 | 安装后的 Linux Python 3.12 wheel 上，Keycloak fixture 4 项通过、1 项跳过。Chromium 驱动两个测试用户通过实际浏览器表单登录和同意。CLI 使用 Keycloak 的 JWT access token，并完成 refresh、配对、owner 隔离和撤销。原有 client-credentials fixture 同时通过。跳过项是 Keycloak 子类里由默认 Gateway 测试覆盖的传输测试。 |
| Linux POSIX suite | Python 3.10.12 与 3.12.11 各通过 141 项，跳过 6 项可选 fixture，各通过 9 项 subtest。包括 legacy 直连 MCP stdio、loopback no-auth 和 legacy OIDC scope。 |
| MCP 依赖下限 | Python 3.13 的已安装 wheel 使用 MCP SDK 1.26.0。账号登录与 access token 验证 2 项通过。 |
| Core wheel | Python 3.10 在全新 venv 安装 core wheel。`rdr account pair --help` 和 `rdr-gateway device --help` 通过。该 venv 没有 MCP 依赖。 |
| macOS | [.github/workflows/rdr-platforms.yml](../../.github/workflows/rdr-platforms.yml) 配置 Ubuntu/macOS × Python 3.10/3.12。每个 job 构建并安装 wheel，再运行 HTTPS 配对 fixture 和 POSIX suite。本次工作在 Linux 上执行，macOS job 待跑。 |

默认 suite 从安装包加载 RDR。初次运行在本机 stdio 场景收到信号，基线也复现。使用独立父 shell 运行 pytest 后，两组 suite 完整通过。Python 3.10 的 GDB PTY 测试报告了一条 asyncio 清理 warning。Keycloak 和真实 HC fixture 单独启用。原始测试输出保存在本地 `.scratch/rdr-account-pairing/`。

```bash
cd rdr
python -m pip wheel --no-deps . --wheel-dir dist
python -m pip install pytest 'dist/rdr_runtime-1.1.0rc1-py3-none-any.whl[mcp,system]'
RDR_EXPECT_INSTALLED=1 python -m pytest -q --ignore=tests/test_conpty_contract.py
```

真实 Keycloak 验证使用独立 loopback 进程、临时 realm、临时 registry 和一日有效的 fixture 证书。测试启用 `RDR_KEYCLOAK_URL`、`RDR_KEYCLOAK_ADMIN_PASSWORD`、`RDR_KEYCLOAK_BROWSER=1`，并在 wheel venv 安装 Playwright 和 Chromium。

```bash
RDR_EXPECT_INSTALLED=1 python -m pytest -q tests/test_gateway_keycloak.py
```

## 候选包与上线前置条件

- Wheel 为 `rdr/dist/rdr_runtime-1.1.0rc1-py3-none-any.whl`。SHA-256 为 `b603c128a065d834716a683f3e0d246401345efb7afe5c93c0506e125172dbc6`。
- sdist 为 `rdr/dist/rdr_runtime-1.1.0rc1.tar.gz`。SHA-256 为 `6c1cb8273eec65be12b5e8735c6ce6da1260ca5e8c70da43099fc06f1e632a83`。
- Auth0 采用 Native Device Code grant 和 custom API 的 RFC 9068 access token profile。Gateway 还要求显式配置 public client ID 和已验证 subject。真实 Auth0/Google 登录、生产 DNS 与证书待 owner 在 staging 验证。 [Auth0 Device Authorization](https://auth0.com/blog/device-authorization-flow-rust-cli-axum-api/) · [Auth0 access token profiles](https://auth0.com/blog/jwt-access-tokens-profiles-now-in-ga/)
- [部署清单](../DEPLOYMENT.md#17-account-gateway-与设备配对) 记录 yhn2 的隔离 staging、DNS、证书、owner 迁移、切换和回退。现有 yhn2 Gateway、RDR、SSH 和 credential 未参与测试。提交均在本地。
- `rdr account logout` 删除本机账号凭据。IdP 登录会话和 refresh token 的远端撤销由 IdP 管理。登记响应丢失时，owner 或管理员可撤销该 ID，再用新 ID 配对。文件凭据路径经过验证，实际 macOS Keychain 和 Linux Secret Service 尚未验证。
