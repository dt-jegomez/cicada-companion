"""Who may use the panel: this machine only, through the panel's own address, and for changes the panel itself.

1. The connection comes from a loopback address. With COMPANION_HOST=0.0.0.0 the LAN reaches the port, not the panel.
2. The Host header names 127.0.0.1, localhost or [::1] with our port. A foreign name that resolves to 127.0.0.1 (DNS
   rebinding) still sends its own Host, so a web page cannot read the panel through it.
3. A change (POST, PUT, DELETE) carries the per-run token written into the panel page, and an Origin, when present,
   that is the panel's own. Other web pages cannot read the page to learn the token, and the companion sends no CORS
   headers, so their requests with a custom header never even leave the browser.
"""

from __future__ import annotations

import hmac
import ipaddress

from fastapi import HTTPException, Request

TOKEN_HEADER = "X-Companion-Token"
CHANGES = {"POST", "PUT", "DELETE", "PATCH"}


def _loopback(host: str | None) -> bool:
    if not host:
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback


def allowed_hosts(port: int) -> set[str]:
    return {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}


def allowed_origins(port: int) -> set[str]:
    return {f"http://{host}" for host in allowed_hosts(port)}


class Guard:
    def __init__(self, port: int, token: str):
        self.port, self.token = port, token
        self.hosts, self.origins = allowed_hosts(port), allowed_origins(port)

    def check(self, request: Request) -> None:
        """Raise 403 unless the request may use the panel."""
        if not _loopback(request.client.host if request.client else None):
            raise HTTPException(403, "the panel only answers on this computer")
        if request.headers.get("host", "").lower() not in self.hosts:
            raise HTTPException(403, "open the panel at http://127.0.0.1:%d/" % self.port)
        if request.method in CHANGES:
            origin = request.headers.get("origin")
            if origin is not None and origin.lower() not in self.origins:
                raise HTTPException(403, "changes are only accepted from the panel")
            sent = request.headers.get(TOKEN_HEADER, "")
            if not hmac.compare_digest(sent.encode(), self.token.encode()):
                raise HTTPException(403, "changes are only accepted from the panel")

    async def __call__(self, request: Request) -> None:
        self.check(request)
