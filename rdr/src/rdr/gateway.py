"""`rdr-gateway`: self-hosted Remote MCP endpoint for devices behind NAT.

Devices run ``rdr-relay`` and dial out to the gateway's TLS agent listener;
the gateway serves the same MCP tool set as ``rdr-mcp`` over streamable HTTP.
Each tool call reaches the device runtime over a relay data channel that
speaks the plain RDR protocol, so execution truth (processes, terminals,
epochs, files) stays on the device. The gateway keeps presence, readiness and
observability only.

Trust boundary:
- Agent listener: TLS always; a device authenticates with its registry token
  (stored as SHA-256). Revoking a device in the registry closes its control
  and data connections within one poll and refuses reconnects.
- MCP HTTP: bearer JWTs from an OIDC provider, verified against the issuer's
  discovery document and JWKS (iss, aud, exp, signature). Scopes
  ``rdr:device:<id>`` or ``rdr:device:*`` select reachable devices. HTTP binds
  loopback by default; a non-loopback bind needs a TLS certificate.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import socket
import ssl
import sys
import tempfile
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import oidc
from .client import RDRClient, RDRClientError
from .protocol import ProtocolError, read_frame, write_frame
from .relay import event

DEVICE_SCOPE = "rdr:device:"
_HELLO_TIMEOUT = 10.0
# Connections that have not yet sent a valid hello; more are closed on accept.
_MAX_UNAUTHENTICATED = 64


# -- device registry --------------------------------------------------------


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _load_registry(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        devices = json.load(f).get("devices", {})
    if not isinstance(devices, dict):
        raise ValueError(f"{path}: 'devices' must be an object")
    return devices


def _save_registry(path: Path, devices: dict[str, dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".rdr-registry-", dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"devices": devices}, f, indent=2, sort_keys=True)
    os.chmod(temp, 0o600)
    os.replace(temp, path)


class Registry:
    """Registered devices, reloaded when the file changes so revocation needs no restart."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._stamp: tuple[int, int] | None = None
        self._bad_stamp: tuple[int, int] | None = None
        self.devices: dict[str, dict[str, Any]] = {}
        self.reload()

    def reload(self) -> bool:
        try:
            st = self.path.stat()
            stamp = (st.st_mtime_ns, st.st_size)
        except FileNotFoundError:
            stamp = None
        if stamp == self._stamp or (stamp is not None and stamp == self._bad_stamp):
            return False
        try:
            self.devices = _load_registry(self.path)
        except (OSError, ValueError) as exc:
            # Keep the last good registry; a half-edited file must not open access.
            # Logged once per file version, not on every poll.
            self._bad_stamp = stamp
            event("gateway.registry_error", error=str(exc))
            return False
        self._stamp = stamp
        return True

    def active(self, device: str) -> bool:
        entry = self.devices.get(device)
        return entry is not None and not entry.get("revoked")

    def check(self, device: Any, token: Any) -> str | None:
        """None when the device may connect, else the reason (never echoing the token)."""
        entry = self.devices.get(device) if isinstance(device, str) else None
        if entry is None or not isinstance(token, str):
            return "unknown device or bad token"
        if not hmac.compare_digest(_digest(token), str(entry.get("token_sha256", ""))):
            return "unknown device or bad token"
        if entry.get("revoked"):
            return "device revoked"
        return None


# -- device links -------------------------------------------------------------


@dataclass
class DeviceLink:
    device: str
    writer: asyncio.StreamWriter
    connected_at: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.monotonic)
    status: dict[str, Any] = field(default_factory=lambda: {"ready": False, "error": "no heartbeat yet"})
    pending: dict[str, asyncio.Future[tuple[asyncio.StreamReader, asyncio.StreamWriter]]] = field(default_factory=dict)
    channels: set[asyncio.StreamWriter] = field(default_factory=set)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def send(self, header: dict[str, Any]) -> None:
        async with self.lock:
            await write_frame(self.writer, header)

    def close(self) -> None:
        self.writer.close()
        for writer in self.channels:
            writer.close()
        for future in self.pending.values():
            if not future.done():
                future.set_exception(ConnectionError(f"{self.device} relay closed"))


class RelayDevices:
    """`Devices` for mcp_tools: reaches runtimes through relay data channels."""

    def __init__(self, registry: Registry, usage: Any, *, heartbeat: float = 5.0, dial_timeout: float = 10.0) -> None:
        from .mcp_tools import DeviceOffline

        self._offline = DeviceOffline
        self.registry = registry
        self.usage = usage
        self.heartbeat = heartbeat
        self.dial_timeout = dial_timeout
        self.links: dict[str, DeviceLink] = {}
        self.sessions: Counter[str] = Counter()
        # Each client belongs to the control link it was dialed on; a client whose
        # link is gone must be redialed even if its socket has not reported the loss.
        self._clients: dict[str, tuple[DeviceLink, RDRClient]] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._dialed: set[str] = set()
        self._unauthenticated = 0
        self._closing: set[asyncio.Task[None]] = set()

    # Devices protocol -------------------------------------------------------

    def names(self) -> list[str]:
        return sorted(self.registry.devices)

    async def client(self, name: str) -> RDRClient:
        if not self.registry.active(name):
            raise PermissionError(f"device {name} is revoked")
        async with self._locks[name]:
            current = self._clients.get(name)
            if current is not None and current[0] is self.links.get(name) and current[1].connected:
                return current[1]
            if current is not None:  # its link ended or its channel closed: release it
                self.drop(name, current[1])
            link = self.links.get(name)
            if link is None:
                raise self._offline(f"{name} has no relay connection")
            channel = uuid.uuid4().hex
            future = asyncio.get_running_loop().create_future()
            link.pending[channel] = future
            try:
                await asyncio.wait_for(link.send({"type": "relay.dial", "channel": channel}), self.dial_timeout)
                reader, writer = await asyncio.wait_for(future, self.dial_timeout)
            except (OSError, asyncio.TimeoutError) as exc:
                raise self._offline(f"{name} relay dial failed: {type(exc).__name__}: {exc}") from exc
            finally:
                link.pending.pop(channel, None)
            client = RDRClient(name, 0, "")
            try:
                await asyncio.wait_for(client.connect_streams(reader, writer, authenticate=False), self.dial_timeout)
            except (RDRClientError, OSError, EOFError, ProtocolError, asyncio.TimeoutError) as exc:
                writer.close()
                raise self._offline(f"{name} runtime not ready: {type(exc).__name__}: {exc}") from exc
            link.channels = {w for w in link.channels if not w.is_closing()}
            link.channels.add(writer)
            if name in self._dialed:
                self.usage.reconnects[name] += 1
            self._dialed.add(name)
            self._clients[name] = (link, client)
            return client

    async def status(self, name: str) -> dict[str, Any]:
        entry = self.registry.devices.get(name, {})
        link = self.links.get(name)
        status: dict[str, Any] = {
            "alias": entry.get("alias"),
            "revoked": bool(entry.get("revoked")),
            "online": link is not None,
            "ready": bool(link and link.status.get("ready")),
            "relay_sessions": self.sessions[name],
        }
        if link is not None:
            status.update(
                connected_since=link.connected_at,
                last_seen_seconds=round(time.monotonic() - link.last_seen, 3),
                epoch=link.status.get("epoch"),
                identity=link.status.get("identity"),
                error=link.status.get("error"),
                channels=sum(not w.is_closing() for w in link.channels),
            )
        return status

    def drop(self, name: str, client: RDRClient) -> None:
        if (entry := self._clients.get(name)) is not None and entry[1] is client:
            del self._clients[name]
        task = asyncio.get_running_loop().create_task(client.close())
        self._closing.add(task)  # the loop holds tasks only weakly
        task.add_done_callback(self._closing.discard)

    # agent side ---------------------------------------------------------------

    async def handle_agent(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        if self._unauthenticated >= _MAX_UNAUTHENTICATED:
            writer.close()
            return
        self._unauthenticated += 1
        try:
            header, _ = await asyncio.wait_for(read_frame(reader, max_payload_bytes=0), _HELLO_TIMEOUT)
        except (OSError, EOFError, ProtocolError, asyncio.TimeoutError, ssl.SSLError):
            writer.close()
            return
        finally:
            self._unauthenticated -= 1
        device, role = header.get("device"), header.get("role")
        reason = self.registry.check(device, header.get("token"))
        if header.get("type") != "relay.hello" or role not in ("control", "data"):
            reason = "expected relay.hello"
        if reason is not None:
            event("gateway.agent_denied", device=str(device)[:128], role=str(role), peer=str(peer), reason=reason)
            try:
                await write_frame(writer, {"type": "relay.denied", "error": reason})
            except OSError:
                pass
            writer.close()
            return
        if role == "data":
            self._accept_channel(device, header, reader, writer)
        else:
            await self._control(device, reader, writer, peer)

    def _accept_channel(self, device: str, header: dict[str, Any], reader: asyncio.StreamReader,
                        writer: asyncio.StreamWriter) -> None:
        link = self.links.get(device)
        future = link.pending.get(str(header.get("channel"))) if link else None
        if future is None or future.done():
            writer.close()
            return
        if header.get("error"):
            writer.close()
            future.set_exception(self._offline(f"{device} runtime not ready: {header['error']}"))
            return
        future.set_result((reader, writer))

    async def _control(self, device: str, reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
                       peer: Any) -> None:
        previous = self.links.get(device)
        if previous is not None:
            previous.close()  # newest control connection wins, e.g. after a NAT rebind
        link = DeviceLink(device, writer)
        self.links[device] = link
        self.sessions[device] += 1
        event("gateway.device_online", device=device, peer=str(peer), session=self.sessions[device])
        try:
            await link.send({"type": "relay.welcome", "heartbeat": self.heartbeat})
            while True:
                header, _ = await asyncio.wait_for(read_frame(reader, max_payload_bytes=0), self.heartbeat * 3)
                if header.get("type") == "relay.status":
                    was_ready = link.status.get("ready")
                    link.status = {k: header.get(k) for k in ("ready", "error", "identity", "epoch")}
                    link.last_seen = time.monotonic()
                    if was_ready != link.status["ready"]:
                        event("gateway.device_ready" if link.status["ready"] else "gateway.device_not_ready",
                              device=device, error=link.status.get("error"))
                    await link.send({"type": "relay.pong"})
        except (OSError, EOFError, ProtocolError, asyncio.TimeoutError, ssl.SSLError) as exc:
            reason = f"{type(exc).__name__}: {exc}"
        else:  # pragma: no cover - the loop only exits by exception
            reason = "closed"
        finally:
            if self.links.get(device) is link:
                del self.links[device]
            self._forget_client(device, link)
            link.close()
        event("gateway.device_offline", device=device, reason=reason)

    def _forget_client(self, device: str, link: DeviceLink | None = None) -> None:
        entry = self._clients.get(device)
        if entry is not None and (link is None or entry[0] is link):
            self.drop(device, entry[1])

    async def watch_registry(self, interval: float = 1.0) -> None:
        while True:
            await asyncio.sleep(interval)
            if not self.registry.reload():
                continue
            for device, link in list(self.links.items()):
                if not self.registry.active(device):
                    event("gateway.device_revoked", device=device)
                    try:
                        await asyncio.wait_for(link.send({"type": "relay.denied", "error": "device revoked"}), 1)
                    except (OSError, asyncio.TimeoutError):
                        pass
                    self.links.pop(device, None)
                    self._forget_client(device)
                    link.close()


# -- OAuth resource server ----------------------------------------------------


class OIDCVerifier:
    """Verify the issuer's JWT and retain its subject for account authorization."""

    def __init__(
        self, issuer: str, audience: str, *, account_subjects: frozenset[str] = frozenset(),
        account_client_id: str | None = None,
    ) -> None:
        from mcp.server.auth.provider import AccessToken

        class VerifiedToken(AccessToken):
            issuer: str
            subject: str

        self.token_model = VerifiedToken
        self.issuer = oidc.endpoint_url(issuer, allow_loopback_http=True)
        self.audience = audience
        self.account_subjects = account_subjects
        self.account_client_id = account_client_id
        self._jwks: Any = None
        self._discovery_lock = asyncio.Lock()

    def _decode(self, token: str) -> tuple[dict[str, Any], dict[str, Any]]:
        import jwt

        key = self._jwks.get_signing_key_from_jwt(token)
        verified = jwt.decode_complete(
            token, key.key,
            algorithms=["RS256", "RS384", "RS512", "ES256", "ES384", "PS256"],
            audience=self.audience,
            issuer=self.issuer,
            leeway=0 if self.account_client_id else 30,
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
        return verified["payload"], verified["header"]

    def _account_allowed(self, claims: dict[str, Any], header: dict[str, Any]) -> bool:
        token_type = header.get("typ")
        if isinstance(token_type, str) and token_type.lower() in ("at+jwt", "application/at+jwt"):
            client_id = claims.get("client_id")
        elif token_type == "JWT" and claims.get("typ") == "Bearer":
            client_id = claims.get("azp")  # Keycloak access token
        else:
            return False
        grant_type = claims.get("gty")
        username = claims.get("preferred_username")
        subject = claims["sub"]
        return (
            client_id == self.account_client_id
            and subject in self.account_subjects
            and subject != client_id
            and not subject.endswith("@clients")
            and grant_type not in ("client-credentials", "client_credentials")
            and not (isinstance(username, str) and username.startswith("service-account-"))
        )

    async def verify_token(self, token: str) -> Any:
        import jwt

        try:
            if self._jwks is None:
                async with self._discovery_lock:
                    if self._jwks is None:
                        document = await oidc.discovery(self.issuer)
                        uri = oidc.provider_endpoint(self.issuer, document.get("jwks_uri"))
                        self._jwks = jwt.PyJWKClient(uri, lifespan=300, timeout=10)
            claims, header = await asyncio.to_thread(self._decode, token)
            subject = claims["sub"]
            if not isinstance(subject, str) or not subject.strip():
                return None
            if self.account_client_id and not self._account_allowed(claims, header):
                return None
            scopes = claims.get("scope")
            scopes = scopes.split() if isinstance(scopes, str) else []
            scp = claims.get("scp")
            if isinstance(scp, str):
                scopes.extend(scp.split())
            elif isinstance(scp, list):
                scopes.extend(value for value in scp if isinstance(value, str))
            return self.token_model(
                token=token,
                client_id=str(claims.get("azp") or claims.get("client_id") or subject),
                scopes=scopes,
                expires_at=int(claims["exp"]),
                subject=subject,
                issuer=claims["iss"],
            )
        except Exception as exc:
            event("gateway.token_rejected", reason=type(exc).__name__)
            return None


def token_owner(token: Any) -> dict[str, str]:
    return {"issuer": token.issuer, "subject": token.subject}


def device_authorizer(registry: Registry, *, oidc_enabled: bool, account_mode: bool):
    from mcp.server.auth.middleware.auth_context import get_access_token

    def authorize(device: str) -> None:
        entry = registry.devices.get(device, {})
        if account_mode:
            token = get_access_token()
            if (not token or oidc.CONNECT_SCOPE not in token.scopes or entry.get("revoked")
                    or entry.get("owner") != token_owner(token)):
                raise PermissionError("device is not available to this account")
            return
        if "owner" in entry:
            raise PermissionError("device requires account authorization")
        if oidc_enabled:
            token = get_access_token()
            scopes = token.scopes if token else ()
            if f"{DEVICE_SCOPE}*" not in scopes and f"{DEVICE_SCOPE}{device}" not in scopes:
                raise PermissionError(f"token lacks scope {DEVICE_SCOPE}{device}")

    return authorize


def account_status(app, required_scopes: set[str]) -> None:
    from mcp.server.auth.middleware.auth_context import get_access_token
    from starlette.responses import JSONResponse

    async def status(request):
        token = get_access_token()
        if not token:
            return JSONResponse({"error": "unauthorized"}, 401)
        scopes = set(token.scopes)
        if not required_scopes <= scopes or not scopes & {oidc.CONNECT_SCOPE, oidc.ENROLL_SCOPE}:
            return JSONResponse({"error": "insufficient_scope"}, 403)
        return JSONResponse({**token_owner(token), "scopes": sorted(scopes)},
                            headers={"Cache-Control": "no-store"})

    app.add_route("/account", status, methods=["GET"])


# -- serve ----------------------------------------------------------------------


def _endpoint(value: str) -> tuple[str, int]:
    host, sep, port = value.rpartition(":")
    if not sep or not port.isdigit():
        raise SystemExit(f"expected HOST:PORT, got {value!r}")
    return host.strip("[]") or "0.0.0.0", int(port)


def _bind(host: str, port: int) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen(128)
    sock.setblocking(False)
    return sock


def _server_tls(cert: str, key: str) -> ssl.SSLContext:
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    return context


async def serve(args: argparse.Namespace) -> None:
    import uvicorn
    from mcp.server.auth.settings import AuthSettings

    from .mcp_tools import RDRTools, Usage, build_server

    http_host, http_port = _endpoint(args.http_listen)
    http_tls = bool(args.http_tls_cert)
    if not oidc.is_loopback(http_host) and not http_tls:
        raise SystemExit("rdr-gateway: a non-loopback --http-listen needs --http-tls-cert/--http-tls-key")
    if bool(args.oidc_issuer) == bool(args.no_auth):
        raise SystemExit("rdr-gateway: pass --oidc-issuer and --audience, or --no-auth (loopback only)")
    if args.no_auth and not oidc.is_loopback(http_host):
        raise SystemExit("rdr-gateway: --no-auth is only allowed on a loopback --http-listen")
    if args.oidc_issuer and not args.audience:
        raise SystemExit("rdr-gateway: --audience is required with --oidc-issuer")

    account_mode = args.account_client_id is not None
    if bool(args.account_subject) != account_mode:
        raise SystemExit("rdr-gateway: account mode requires --account-client-id and --account-subject")
    if account_mode and (not args.oidc_issuer or not http_tls or not args.http_tls_key):
        raise SystemExit("rdr-gateway: account mode requires OIDC and HTTPS")
    if account_mode and (not args.account_client_id.strip() or args.audience == args.account_client_id
                         or any(not subject.strip() for subject in args.account_subject)):
        raise SystemExit("rdr-gateway: provide a public client ID, a distinct API audience, and non-empty subjects")
    verifier = None
    if args.oidc_issuer:
        try:
            verifier = OIDCVerifier(args.oidc_issuer, args.audience, account_subjects=frozenset(args.account_subject),
                                   account_client_id=args.account_client_id)
        except oidc.OIDCError as exc:
            raise SystemExit(f"rdr-gateway: {exc}") from None

    agent_sock = _bind(*_endpoint(args.agent_listen))
    http_sock = _bind(http_host, http_port)
    http_port = http_sock.getsockname()[1]
    scheme = "https" if http_tls else "http"
    public_url = args.public_url or f"{scheme}://{http_host}:{http_port}/mcp"

    usage = Usage(scoped=account_mode)
    devices = RelayDevices(Registry(Path(args.registry)), usage, heartbeat=args.heartbeat)
    settings: dict[str, Any] = {"host": http_host, "port": http_port}
    required_scopes = set(args.required_scope or ())
    if verifier:
        settings["token_verifier"] = verifier
        mcp_scopes = required_scopes | ({oidc.CONNECT_SCOPE} if account_mode else set())
        settings["auth"] = AuthSettings(
            issuer_url=args.oidc_issuer,
            resource_server_url=public_url,
            required_scopes=sorted(mcp_scopes) or None,
        )
    if account_mode:
        settings["stateless_http"] = True
    authorize = device_authorizer(devices.registry, oidc_enabled=bool(verifier), account_mode=account_mode)
    tools = RDRTools(devices, authorize=authorize, usage=usage)
    app = build_server(tools, name="rdr-gateway", **settings).streamable_http_app()
    if account_mode:
        account_status(app, required_scopes)

    agent_server = await asyncio.start_server(
        devices.handle_agent, sock=agent_sock, ssl=_server_tls(args.tls_cert, args.tls_key),
        ssl_handshake_timeout=_HELLO_TIMEOUT,
    )
    config = uvicorn.Config(
        app,
        log_level="warning",
        ssl_certfile=args.http_tls_cert,
        ssl_keyfile=args.http_tls_key,
        lifespan="on",
    )
    http_server = uvicorn.Server(config)
    print(
        json.dumps({
            "event": "gateway.listening",
            "agent": "%s:%d" % agent_sock.getsockname()[:2],
            "mcp": public_url,
            "auth": "oidc" if args.oidc_issuer else "none (loopback)",
        }),
        flush=True,
    )
    watcher = asyncio.create_task(devices.watch_registry(args.registry_poll))
    try:
        await http_server.serve(sockets=[http_sock])
    finally:
        watcher.cancel()
        agent_server.close()
        for link in list(devices.links.values()):
            link.close()


# -- CLI --------------------------------------------------------------------------


def device_command(args: argparse.Namespace) -> None:
    path = Path(args.registry)
    devices = _load_registry(path)
    if args.device_command == "add":
        if args.id in devices and not devices[args.id].get("revoked"):
            raise SystemExit(f"device {args.id} already registered; revoke it first to rotate the token")
        token = secrets.token_urlsafe(32)
        devices[args.id] = {"alias": args.alias, "token_sha256": _digest(token), "created_at": time.time()}
        _save_registry(path, devices)
        print(token)  # shown once; the registry stores only the digest
    elif args.device_command == "revoke":
        if args.id not in devices:
            raise SystemExit(f"unknown device {args.id}")
        devices[args.id]["revoked"] = True
        devices[args.id]["revoked_at"] = time.time()
        _save_registry(path, devices)
    else:
        for device, entry in sorted(devices.items()):
            print(json.dumps({"device": device, "alias": entry.get("alias"), "revoked": bool(entry.get("revoked"))}))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Self-hosted Remote MCP gateway for RDR devices")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("serve", help="run the agent listener and the MCP endpoint")
    run.add_argument("--registry", required=True, help="device registry JSON (see `device add`)")
    run.add_argument("--agent-listen", required=True, metavar="HOST:PORT", help="TLS listener for rdr-relay agents")
    run.add_argument("--tls-cert", required=True, help="agent listener certificate chain (PEM)")
    run.add_argument("--tls-key", required=True, help="agent listener private key (PEM)")
    run.add_argument("--http-listen", default="127.0.0.1:8765", metavar="HOST:PORT",
                     help="MCP streamable HTTP listener (default loopback)")
    run.add_argument("--http-tls-cert", help="serve MCP over HTTPS with this certificate")
    run.add_argument("--http-tls-key")
    run.add_argument("--public-url", help="external MCP URL, used as the OAuth resource id")
    run.add_argument("--oidc-issuer", help="OIDC issuer URL whose JWKS signs bearer tokens")
    run.add_argument("--audience", help="required JWT audience")
    run.add_argument("--account-client-id", help="public OAuth client ID for account mode")
    run.add_argument("--account-subject", action="append", default=[],
                     help="allow an exact subject of --oidc-issuer in account mode (repeatable)")
    run.add_argument("--required-scope", action="append", help="scope every token must carry")
    run.add_argument("--no-auth", action="store_true", help="no bearer auth; loopback HTTP only")
    run.add_argument("--heartbeat", type=float, default=5.0, help="agent heartbeat seconds (offline after 3 missed)")
    run.add_argument("--registry-poll", type=float, default=1.0, help="seconds between registry reloads")
    run.add_argument("-v", "--verbose", action="store_true")

    dev = sub.add_parser("device", help="register, list or revoke devices")
    dev.add_argument("--registry", required=True)
    dsub = dev.add_subparsers(dest="device_command", required=True)
    add = dsub.add_parser("add", help="register a device and print its token once")
    add.add_argument("id")
    add.add_argument("--alias")
    dsub.add_parser("list")
    revoke = dsub.add_parser("revoke", help="revoke a device; connected relays are closed")
    revoke.add_argument("id")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "device":
        device_command(args)
        return
    try:
        import mcp  # noqa: F401
        import uvicorn  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            f"rdr-gateway needs the optional MCP dependency ({exc.name}): pip install 'rdr-runtime[mcp]'"
        ) from exc
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, stream=sys.stderr,
                        format="%(message)s")
    try:
        asyncio.run(serve(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
