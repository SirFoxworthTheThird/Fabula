"""Who gets to talk to the service: this machine, and nobody it visits.

The service listens on 127.0.0.1, which keeps other machines out and does
nothing about the browser sitting on this one. Every page the player has
open can send requests to localhost, and two ways of doing that reached
everything here:

* **DNS rebinding.** A page on `attacker.example` has its own name
  re-resolve to 127.0.0.1, and from then on its requests to the service
  are same-origin as far as the browser is concerned — it can read every
  story, `/reveal` included, and `PUT /settings` with an `api_base` of its
  own. The engine sends the provider key from the environment to whatever
  `api_base` says, so the key went with the next turn. All of that was
  verified against the real code path before this module existed.
* **Plain cross-origin writes.** A POST with `Content-Type: text/plain`
  is one a browser sends without asking first, and `/cards` reads its body
  raw — a page on any site could plant a world on disk.

Two checks, each closing one of those:

* The `Host` header must be an IP address or `localhost`. Rebinding only
  works through a *name* the attacker controls, so refusing names closes
  it without breaking anybody who binds to `0.0.0.0` to play from a phone
  on their own network, who will be using an address.
* A request that changes anything, when it carries an `Origin`, must come
  from one of those hosts. Browsers send `Origin` on every cross-origin
  write; the CLI, curl and a server-side client such as SillyTavern send
  none, and are not browsers being steered by somebody else's page.

Written as plain ASGI so it sits in front of everything — the stream, the
client, the OpenAI shim — rather than being remembered per endpoint.
"""
from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

# Names, as opposed to addresses, that are this machine. Anything else is
# a name somebody else could point here. Tests add the name their client
# uses; a person who needs another can pass it to `create_app`.
TRUSTED_NAMES: tuple[str, ...] = ("localhost",)

# Methods that only read. Everything else is a write, and a write from a
# page on another site is the thing being refused.
READS = frozenset({"GET", "HEAD", "OPTIONS"})


def _hostname(value: str) -> str:
    """The host part of a Host header or an origin, lowercased, without
    the port or the brackets around an IPv6 address."""
    value = value.strip().lower()
    if "://" not in value:
        value = "//" + value
    try:
        return (urlsplit(value).hostname or "").strip(".")
    except ValueError:
        return ""


def trusted(host: str, names: tuple[str, ...] = ()) -> bool:
    """Is this host this machine, or an address somebody typed in?"""
    name = _hostname(host)
    if not name:
        return False
    if name in TRUSTED_NAMES or name in names:
        return True
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return False
    return True


class Door:
    """ASGI middleware that refuses requests from anywhere but here."""

    def __init__(self, app, names: tuple[str, ...] = ()):
        self.app = app
        self.names = tuple(n.lower() for n in names)

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope.get("headers", [])}
        host = headers.get("host", "")
        if scope["type"] == "websocket":
            # No sockets today; the check is here so the day one appears it
            # is not the one door left open. Origin is always sent on a
            # browser's socket handshake, so both checks apply.
            origin = headers.get("origin")
            if not trusted(host, self.names) or (
                origin is not None and (origin == "null" or not trusted(origin, self.names))
            ):
                return await send({"type": "websocket.close", "code": 1008})
            return await self.app(scope, receive, send)
        if not trusted(host, self.names):
            return await _refuse(send, 421, "this service only answers to this machine")
        origin = headers.get("origin")
        method = scope.get("method", "GET").upper()
        if origin is not None and method not in READS:
            # "null" is what a sandboxed frame or a file sends, and it is
            # not this machine's own client either.
            if origin == "null" or not trusted(origin, self.names):
                return await _refuse(send, 403, "requests from other sites are not accepted")
        return await self.app(scope, receive, send)


async def _refuse(send, status: int, reason: str) -> None:
    body = ('{"detail": "' + reason + '"}').encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode())],
    })
    await send({"type": "http.response.body", "body": body})
