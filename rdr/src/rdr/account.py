"""Account login, local credential storage, and the Gateway MCP client."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import ssl
import stat
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from . import oidc
from .client import RDRClientError

_KEYRING_SERVICE = "rdr-account"


def account_directory() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "rdr" / "account"


def _private(stat_result: os.stat_result) -> bool:
    return stat_result.st_uid == os.getuid() and not stat_result.st_mode & 0o077


@asynccontextmanager
async def private_directory(path: Path):
    import fcntl

    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if not _private(os.fstat(fd)):
            raise oidc.OIDCError(f"credential directory must be private: {path}")
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                await asyncio.sleep(0.05)
        yield
    finally:
        os.close(fd)


def write_private(path: Path, value: str, *, replace: bool = True) -> None:
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            output.write(value)
            output.flush()
            os.fsync(output.fileno())
        if replace:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _native_keyring():
    try:
        if sys.platform == "darwin":
            from keyring.backends.macOS import Keyring
        else:
            from keyring.backends.SecretService import Keyring
        if Keyring.priority > 0:
            return Keyring()
    except (ImportError, RuntimeError):
        pass
    return None


class Account:
    """One saved Gateway login. Use mcp() for an authenticated MCP SDK session."""

    def __init__(self, profile: Path | None = None) -> None:
        profile = (profile or account_directory() / "session.json").expanduser().absolute()
        self.path = profile.parent.resolve() / profile.name

    def _read(self) -> dict[str, Any] | None:
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, encoding="utf-8") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or not _private(info):
                raise oidc.OIDCError(f"credential file must be private: {self.path}")
            record = json.load(source)
        if not isinstance(record, dict):
            raise oidc.OIDCError("invalid account profile")
        return record

    def _keyring(self, required: bool = False):
        backend = _native_keyring()
        if required and backend is None:
            raise oidc.OIDCError("the account's OS credential store is unavailable")
        return backend

    def _load(self) -> dict[str, Any] | None:
        record = self._read()
        if record != {"keyring": True}:
            return record
        try:
            saved = self._keyring(required=True).get_password(_KEYRING_SERVICE, str(self.path))
        except Exception:
            raise oidc.OIDCError("could not read the account from the OS credential store") from None
        return json.loads(saved) if saved is not None else None

    def _save(self, record: dict[str, Any]) -> None:
        prior = self._read()
        backend = None
        if prior is None or prior == {"keyring": True}:
            backend = self._keyring(required=prior is not None)
        if backend is None:
            write_private(self.path, json.dumps(record) + "\n")
            return
        if prior is None:
            write_private(self.path, '{"keyring": true}\n')
        try:
            backend.set_password(_KEYRING_SERVICE, str(self.path), json.dumps(record))
        except Exception:
            raise oidc.OIDCError("could not save the account in the OS credential store") from None

    async def login(self, *, issuer: str, client_id: str, scope: str, audience: str | None,
                    gateway: str, ca: str | None, max_wait: float) -> dict[str, Any]:
        gateway = oidc.endpoint_url(gateway).rstrip("/")
        if ca is not None:
            ca = str(Path(ca).expanduser().absolute())

        def show_code(uri: str, code: str) -> None:
            print(f"Open {uri} and enter code {code}.", file=sys.stderr, flush=True)

        tokens = await oidc.device_login(issuer, client_id, scope, audience, show_code, ca=ca, max_wait=max_wait)
        identity = await oidc.request_json(gateway + "/account", token=tokens["access_token"], ca=ca)
        if identity.get("issuer") != issuer or not isinstance(identity.get("subject"), str):
            raise oidc.OIDCError("Gateway returned a different account issuer or an invalid subject")
        record = {"issuer": issuer, "subject": identity["subject"], "client_id": client_id,
                  "gateway": gateway, "ca": ca, **tokens}
        async with private_directory(self.path.parent):
            self._save(record)
        return identity

    async def logout(self) -> None:
        async with private_directory(self.path.parent):
            if self._read() == {"keyring": True}:
                try:
                    backend = self._keyring(required=True)
                    if backend.get_password(_KEYRING_SERVICE, str(self.path)) is not None:
                        backend.delete_password(_KEYRING_SERVICE, str(self.path))
                except Exception:
                    raise oidc.OIDCError("could not remove the account from the OS credential store") from None
            self.path.unlink(missing_ok=True)

    async def _current(self) -> dict[str, Any]:
        async with private_directory(self.path.parent):
            record = self._load()
            if not record:
                raise oidc.OIDCError("run rdr account login first")
            if record["expires_at"] > time.time() + 15:
                return record
            if not record["refresh_token"]:
                if record["expires_at"] > time.time():
                    return record
                raise oidc.OIDCError("account access token expired. Run rdr account login again")
            try:
                tokens = await oidc.refresh(record["issuer"], record["client_id"], record["refresh_token"],
                                            ca=record["ca"])
            except oidc.HTTPError as exc:
                if exc.error == "invalid_grant":
                    raise oidc.OIDCError("account refresh expired or was revoked. Run rdr account login again") from None
                raise
            identity = await oidc.request_json(record["gateway"] + "/account", token=tokens["access_token"],
                                               ca=record["ca"])
            if (identity.get("issuer"), identity.get("subject")) != (record["issuer"], record["subject"]):
                raise oidc.OIDCError("refreshed token belongs to a different account")
            record.update(tokens)
            self._save(record)
            return record

    async def request(self, path: str, *, body: dict[str, Any] | None = None, method: str = "GET") -> dict[str, Any]:
        if not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise oidc.OIDCError("expected a Gateway path")
        record = await self._current()
        return await oidc.request_json(record["gateway"] + path, body=body, method=method,
                                       token=record["access_token"], ca=record["ca"])

    @asynccontextmanager
    async def mcp(self):
        import httpx
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        record = await self._current()
        verify = ssl.create_default_context(cafile=record["ca"])
        async with httpx.AsyncClient(verify=verify, trust_env=False, timeout=60,
                                     headers={"Authorization": "Bearer " + record["access_token"]}) as http:
            async with streamable_http_client(record["gateway"] + "/mcp", http_client=http) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session


def add_parser(sub) -> None:
    account = sub.add_parser("account", help="log in to an account Gateway and use its devices")
    account.add_argument("--profile", type=Path, help="account profile file in a private directory")
    commands = account.add_subparsers(dest="account_command", required=True)
    login = commands.add_parser("login")
    login.add_argument("--gateway", required=True, help="HTTPS Gateway base URL")
    login.add_argument("--issuer", required=True, help="exact OIDC issuer URL")
    login.add_argument("--client-id", required=True, help="public OAuth device client ID")
    login.add_argument("--audience", help="provider audience parameter (required by Auth0)")
    login.add_argument("--scope", default=f"openid offline_access {oidc.CONNECT_SCOPE} {oidc.ENROLL_SCOPE}")
    login.add_argument("--ca", help="PEM CA bundle for Gateway and IdP HTTPS")
    login.add_argument("--timeout", type=float, default=900, help="maximum seconds to wait for consent")
    commands.add_parser("logout")
    commands.add_parser("status", help="show the verified account and API scopes")
    commands.add_parser("list", help="list the account's devices")
    doctor = commands.add_parser("doctor", help="check an owned device's runtime")
    doctor.add_argument("device")
    call = commands.add_parser("call", help="call a Gateway MCP tool")
    call.add_argument("tool")
    call.add_argument("--arguments", default="{}", help="tool arguments as a JSON object")


async def run(args: argparse.Namespace) -> int:
    account = Account(args.profile)
    command = args.account_command
    try:
        if command == "login":
            if not math.isfinite(args.timeout) or args.timeout <= 0:
                raise oidc.OIDCError("--timeout must be positive and finite")
            result = await account.login(issuer=args.issuer, client_id=args.client_id, scope=args.scope,
                                         audience=args.audience, gateway=args.gateway, ca=args.ca, max_wait=args.timeout)
        elif command == "logout":
            await account.logout()
            return 0
        elif command == "status":
            result = await account.request("/account")
        else:
            tool, arguments = "list_devices", {}
            if command == "doctor":
                tool, arguments = "doctor", {"device": args.device}
            elif command == "call":
                tool, arguments = args.tool, json.loads(args.arguments)
                if not isinstance(arguments, dict):
                    raise oidc.OIDCError("--arguments must be a JSON object")
            try:
                async with account.mcp() as session:
                    reply = await session.call_tool(tool, arguments)
            except (oidc.OIDCError, OSError):
                raise
            except Exception:
                raise oidc.OIDCError("Gateway MCP request failed. Check rdr account status") from None
            if reply.isError:
                raise oidc.OIDCError(reply.content[0].text if reply.content else "Gateway MCP tool failed")
            result = reply.structuredContent
            if result is None:
                result = [item.model_dump(mode="json") for item in reply.content]
    except ImportError:
        raise RDRClientError("rdr account needs the optional MCP dependency: pip install 'rdr-runtime[mcp]'") from None
    except asyncio.TimeoutError:
        raise RDRClientError("account request timed out") from None
    except (oidc.OIDCError, OSError) as exc:
        raise RDRClientError(str(exc)) from None
    except (ValueError, KeyError, TypeError):
        raise RDRClientError("invalid account profile or command input") from None
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0
