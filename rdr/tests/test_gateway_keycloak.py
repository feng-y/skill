"""The gateway E2E with a real OAuth provider (Keycloak) instead of the test issuer.

Opt-in: set ``RDR_KEYCLOAK_URL`` (e.g. ``http://127.0.0.1:18080``) and
``RDR_KEYCLOAK_ADMIN_PASSWORD`` for the ``admin`` user of a running Keycloak.
The test provisions a fresh realm through the admin REST API; device scopes
are Keycloak client scopes, tokens come from the client-credentials grant, and
the gateway verifies them through Keycloak's discovery document and JWKS.
"""

from __future__ import annotations

import json
import os
import unittest
import urllib.parse
import urllib.request
import uuid

import test_gateway
from test_gateway import AUDIENCE, ClientSession

KEYCLOAK = os.environ.get("RDR_KEYCLOAK_URL", "").rstrip("/")


def _request(method: str, url: str, *, token: str | None = None, form: dict | None = None,
             body: object = None) -> object:
    headers, data = {}, None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), timeout=30) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else None


class KeycloakIssuer:
    """One throwaway realm. Clients map to scopes: `all` → rdr:device:*, `only-a` → rdr:device:a,
    `no-aud` → rdr:device:* without the gateway audience."""

    def __init__(self, base: str, admin_password: str) -> None:
        self.base = base
        self.realm = f"rdr-e2e-{uuid.uuid4().hex[:8]}"
        self.url = f"{base}/realms/{self.realm}"
        self.secret = uuid.uuid4().hex
        self._password = admin_password
        admin = self._admin_token(admin_password)
        api = f"{base}/admin/realms"
        _request("POST", api, token=admin, body={"realm": self.realm, "enabled": True})
        scope_ids = {}
        for name in ("rdr:device:*", "rdr:device:a"):
            _request("POST", f"{api}/{self.realm}/client-scopes", token=admin, body={
                "name": name, "protocol": "openid-connect",
                "attributes": {"include.in.token.scope": "true"},
            })
        for scope in _request("GET", f"{api}/{self.realm}/client-scopes", token=admin):
            scope_ids[scope["name"]] = scope["id"]
        audience = {"name": "gateway-audience", "protocol": "openid-connect", "protocolMapper": "oidc-audience-mapper",
                    "config": {"included.custom.audience": AUDIENCE, "access.token.claim": "true"}}
        for client, scope, mappers in (("all", "rdr:device:*", [audience]), ("only-a", "rdr:device:a", [audience]),
                                       ("no-aud", "rdr:device:*", [])):
            _request("POST", f"{api}/{self.realm}/clients", token=admin, body={
                "clientId": client, "secret": self.secret, "publicClient": False, "serviceAccountsEnabled": True,
                "standardFlowEnabled": False, "directAccessGrantsEnabled": False, "protocolMappers": mappers,
            })
            client_id = _request("GET", f"{api}/{self.realm}/clients?clientId={client}", token=admin)[0]["id"]
            _request("PUT", f"{api}/{self.realm}/clients/{client_id}/default-client-scopes/{scope_ids[scope]}",
                     token=admin)

    def _admin_token(self, password: str) -> str:
        return _request("POST", f"{self.base}/realms/master/protocol/openid-connect/token", form={
            "grant_type": "password", "client_id": "admin-cli", "username": "admin", "password": password,
        })["access_token"]

    def token(self, scope: str, *, audience: str = AUDIENCE) -> str:
        client = "no-aud" if audience != AUDIENCE else {"rdr:device:*": "all", "rdr:device:a": "only-a"}[scope]
        return _request("POST", f"{self.url}/protocol/openid-connect/token", form={
            "grant_type": "client_credentials", "client_id": client, "client_secret": self.secret,
        })["access_token"]

    def close(self) -> None:
        _request("DELETE", f"{self.base}/admin/realms/{self.realm}", token=self._admin_token(self._password))


@unittest.skipUnless(KEYCLOAK and ClientSession is not None, "set RDR_KEYCLOAK_URL to run against Keycloak")
class KeycloakGatewayTest(test_gateway.GatewayTest):
    """Reruns the two-device scenario (routing, revocation, scope isolation) on Keycloak tokens."""

    async def asyncSetUp(self) -> None:
        issuer = KeycloakIssuer(KEYCLOAK, os.environ["RDR_KEYCLOAK_ADMIN_PASSWORD"])
        original = test_gateway.Issuer
        test_gateway.Issuer = lambda: issuer
        try:
            await super().asyncSetUp()
        finally:
            test_gateway.Issuer = original

    async def test_keycloak_tokens_are_verified(self) -> None:
        import base64

        import httpx

        good = self.issuer.token("rdr:device:*")
        claims = json.loads(base64.urlsafe_b64decode(good.split(".")[1] + "=="))
        self.assertEqual(claims["iss"], self.issuer.url)
        self.assertIn("rdr:device:*", claims["scope"].split())
        header, payload, signature = good.split(".")
        tampered = ".".join((header, payload, signature[:-4] + ("AAAA" if signature[-4:] != "AAAA" else "BBBB")))
        body = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                           "clientInfo": {"name": "kc-e2e", "version": "0"}}}
        accept = {"Accept": "application/json, text/event-stream"}
        async with httpx.AsyncClient() as http:
            ok = await http.post(self.mcp_url, json=body, headers={**accept, "Authorization": f"Bearer {good}"})
            self.assertEqual(ok.status_code, 200, ok.text)
            for bad in (self.issuer.token("rdr:device:*", audience="someone-else"), tampered):
                response = await http.post(self.mcp_url, json=body, headers={**accept, "Authorization": f"Bearer {bad}"})
                self.assertEqual(response.status_code, 401)

    async def test_transport_and_token_checks(self) -> None:
        self.skipTest("transport checks do not depend on the issuer; covered by test_gateway")


if __name__ == "__main__":
    unittest.main()
