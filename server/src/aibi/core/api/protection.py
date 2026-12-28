"""Request protection: one middleware in front of every router and mount (SPEC §11.2, §14,
D255–D263).

``RequestProtection`` is a pure ASGI middleware that the application adds outermost, so that every
request reaches it first: every router, every mount (such as #12's MCP transport) and every path,
unknown ones included. It checks, in this order, and refuses at the first check that fails:

1. **Host** (D256): exactly one ``Host`` header, whose host, in lower case and without its port,
   is a loopback name, the bound address or a configured hostname (``HOST_NOT_ALLOWED``, 400).
2. **Origin and fetch metadata** (D257): an ``Origin``, if given, is given once, is not ``null``
   and is one of the server's own origins or a public origin, or on the API and mounts a CORS
   origin; ``Sec-Fetch-Site: same-site`` or ``cross-site`` needs an allowed ``Origin``
   (``ORIGIN_NOT_ALLOWED``, 403). A request without either passes: clients that are not browsers
   send neither, and the curator token is what admits them to the operator router. With the
   catalogue page served (``pages``), a top-level navigation to a page from another site that the
   person started passes too (D314): ``GET`` of ``/`` or ``/datasets/<id>``
   (``chrome.navigable``) with ``Sec-Fetch-Site`` ``same-site`` or ``cross-site``,
   ``Sec-Fetch-Mode: navigate``, ``Sec-Fetch-Dest: document`` and ``Sec-Fetch-User: ?1``, each
   given once; an ``Origin``, if given, is checked as above. It is still counted, against the
   client's ``page`` rate; any other request from another site, a page's subresource or a
   navigation a script started without the person included, is refused here, before any rate
   counts it. At ``/curate`` and below, the web bundle's operator entry (D412), a request is
   admitted only with one ``Sec-Fetch-Site`` that is exactly ``none`` (a typed address, a
   bookmark, a link from another application) or ``same-origin`` (``ORIGIN_NOT_ALLOWED``
   otherwise, an absent header included): an allow-list, defence in depth against other web
   pages and frames rather than a barrier.
3. **CORS preflights** (D258): each takes a token from the client's ``api`` bucket, or at a page
   path its ``page`` bucket (D314), or at ``/assets`` its ``assets`` bucket (D413) (429 when it
   is empty), then is answered for a CORS origin on
   the API and mounts, for ``GET`` and ``POST`` and the ``Content-Type`` header, without
   credentials; any other preflight is refused. With
   CORS configured, responses there carry ``Vary: Origin``, and a CORS origin's requests
   ``Access-Control-Allow-Origin``.
4. **Off the operator router, the client's rate** (D259): one token from the client's bucket of
   the path's class (``LIMIT_EXCEEDED`` naming the rate, 429, with ``Retry-After``): with
   ``pages``, ``page`` at the page paths (``page_requests``, D314), so that page views never
   spend the ``api`` bucket agents use; ``assets`` at ``/assets`` and below (``asset_requests``,
   D413); and ``api`` elsewhere. Only requests that passed the Host and Origin checks count, so a
   web page cannot drain the bucket local clients share.
5. **At /operator and below** (D259, D261–D263): ``Authorization: Bearer <curator token>``, the
   only place a token is taken, and none in the URL or a cookie, as written or percent-decoded,
   is verified first. A request that fails takes a token from the client's ``token_failures``
   bucket and is ``TOKEN_REQUIRED`` (401), or ``LIMIT_EXCEEDED`` naming ``token_failures`` (429)
   once that bucket is empty; it takes nothing from the ``operator`` bucket. A request with the
   token is never refused for failures, anyone's: it takes a token from the client's
   ``operator`` bucket. Then, **before that rate's refusal or any later one is given**, a write (a
   request whose method is not ``GET``, ``HEAD`` or ``OPTIONS``, but an upload: ``attempted``) is
   asked for its attempt id (``Aibi-Attempt``, D477): one that came before in this process is
   ``ALREADY_SENT`` (409), and any other is kept for good, whatever this request is answered. So in
   one process at most one of the requests of an id gets past this, and every other answer than
   ``ALREADY_SENT`` is about that one, however often a browser or a proxy sends it again. Then the
   rate (429 naming ``operator_requests``); then one ``Aibi-Operator`` that decodes to an operator's
   name (``OPERATOR_REQUIRED``, 400); a browser's request (one with an ``Origin`` or a
   ``Sec-Fetch-*`` header), unless it gets ``/operator/csrf``, carries the CSRF token
   (``CSRF_REQUIRED``, 403); a browser's write has one well-formed attempt id, and any other
   client's has one or none (``INVALID_VALUE``, 422); and a request whose method is not ``GET``,
   ``HEAD`` or ``OPTIONS`` has ``Content-Type: application/json``, ``application/octet-stream`` for
   an upload (``UNSUPPORTED_MEDIA_TYPE``, 415). The request then carries its attribution,
   ``operator:<name>``, and the CSRF token, in its scope (``OPERATOR_KEY``, ``CSRF_KEY``).
6. **The body's size** (D260): a ``Content-Length`` over the limit is refused before anything is
   read, and a body is counted as it arrives, the request refused once it passes the limit
   (``LIMIT_EXCEEDED`` naming ``request_bytes``, 413): ``max_body_bytes``, or ``import_bytes``
   for an upload.

Every response gets ``X-Content-Type-Options: nosniff``, ``Referrer-Policy: no-referrer``,
``Cross-Origin-Resource-Policy: same-origin`` and, unless it set its own, ``Content-Security-Policy:
default-src 'none'; frame-ancestors 'none'``; the operator router's get ``Cache-Control:
no-store``, and so does every answer at ``/assets`` but a file served (D411), and with TLS every
response gets ``Strict-Transport-Security``. No response carries an
``Access-Control-*`` header but the CORS headers this middleware adds. An exception that the
application leaves unanswered is answered here with ``INTERNAL_ERROR`` and logged, never quoted,
its path with any segment of a token's or a handle's shape blanked (``logged_path``); a client
that left before its body arrived gets no answer. WebSocket connections get the Host, Origin and
rate checks, and none reaches the operator router; lifespan events pass through. Refusals have
the one error shape (D265), and quote nothing of the request; with ``pages``, a refusal at a page
path (``chrome.page_path``) is a page with the pages' headers instead (D311, D313).

The middleware classifies each request once and records it in the request's scope
(``classify.Classified``: its kind, the server's root path and whether a browser sent it),
dropping a record an incoming scope holds, as it drops an attribution; the error handlers, the
pages, the web bundle and the operator router read that record and classify nothing again
(D414).
"""

import logging
import math
import re
import secrets
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal, cast

from starlette.requests import ClientDisconnect
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from aibi.core.api.attempts import Attempts
from aibi.core.api.chrome import (
    ASSETS_PREFIX,
    CURATE_PATH,
    PAGE_HEADERS,
    navigable,
    page_path,
    refusal_document,
    root_link,
    under,
)
from aibi.core.api.chrome import route_path as _route_path
from aibi.core.api.config import ServerConfig
from aibi.core.api.errors import RETRY_AFTER, WWW_AUTHENTICATE, checked_headers, status_of
from aibi.core.api.logs import WithoutSecrets, logged_path
from aibi.core.api.origins import host_name, origin, own_origins
from aibi.core.api.rates import Buckets, Rate, client_key
from aibi.core.classify import CLASSIFIED_KEY, Classified, Kind
from aibi.core.operator.auth import (
    ATTEMPT_HEADER,
    ATTEMPT_RE,
    AUTHORIZATION,
    CSRF_HEADER,
    CSRF_KEY,
    OPERATOR_HEADER,
    OPERATOR_KEY,
    OPERATOR_PREFIX,
    attribution,
    bearer,
    csrf_ok,
    csrf_token,
    holds_token,
    token_digest,
    verify,
)
from aibi.core.schema.limits import (
    API_REQUESTS,
    ASSET_REQUESTS,
    OPERATOR_REQUESTS,
    PAGE_REQUESTS,
    REQUEST_BYTES,
    TOKEN_FAILURES,
)
from aibi.core.schema.operator import Refusals
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.refusals import Limit, Refusal, RefusalCode, blank_secrets

RateClass = Literal["operator", "api", "token_failures", "page", "assets"]
UPLOAD_PATH = re.compile(r"^/operator/datasets/[^/]+/uploads$")
CSRF_PATH = f"{OPERATOR_PREFIX}/csrf"
CORS_PREFIXES = ("/api", "/mcp")
"""The paths a CORS origin may reach: the public API and the MCP transport (#12)."""
CORS_METHODS = ("GET", "POST")
CORS_HEADERS = ("content-type",)
SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-resource-policy", b"same-origin"),
)
CONTENT_SECURITY_POLICY = b"default-src 'none'; frame-ancestors 'none'"
STRICT_TRANSPORT_SECURITY = b"max-age=31536000"

_LIMIT_NAMES: Mapping[RateClass, str] = {
    "operator": OPERATOR_REQUESTS,
    "api": API_REQUESTS,
    "page": PAGE_REQUESTS,
    "assets": ASSET_REQUESTS,
    "token_failures": TOKEN_FAILURES,
}
_CLASS_OF: Mapping[Kind, RateClass] = {
    "navigable": "page",
    "page": "page",
    "operator": "operator",
    "asset": "assets",
    "other": "api",
}
"""The rate class of each kind of request (D259, D314, D413)."""
_ADMITTED_SITES = ("none", "same-origin")
"""The only ``Sec-Fetch-Site`` values admitted at ``/curate`` and below (D412)."""
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_CROSS_SITE = frozenset({b"same-site", b"cross-site"})
_ATTEMPT = ATTEMPT_HEADER.encode("ascii")
_TOKEN_MESSAGE = "Operator requests carry the curator token: Authorization: Bearer <token>"
_logger = logging.getLogger(__name__)
_logger.addFilter(WithoutSecrets())


@dataclass(frozen=True)
class Policy:
    """What request protection allows, from the configuration (D255–D263). The token's digest
    and the CSRF key are kept out of its ``repr``."""

    hosts: frozenset[str]
    origins: frozenset[str]
    """The server's own origins and the public origins: allowed on every router."""
    cors_origins: frozenset[str]
    """Allowed besides on the API and the mounts, which answer their preflights (D258)."""
    token_digest: bytes = field(repr=False)
    csrf_key: bytes = field(repr=False)
    rates: Mapping[RateClass, Rate]
    max_body_bytes: int
    upload_bytes: int
    tls: bool

    @classmethod
    def of(cls, config: ServerConfig, *, csrf_key: bytes | None = None) -> "Policy":
        """The policy of a configuration, with a CSRF key drawn now unless one is given."""
        hosts = config.hosts()
        own = own_origins(hosts, tls=config.tls, port=config.server.port)
        rates = config.server.rates
        return cls(
            hosts=hosts,
            origins=own | frozenset(config.server.public_origins),
            cors_origins=frozenset(config.server.cors_origins),
            token_digest=token_digest(config.curator.token_hash),
            csrf_key=secrets.token_bytes(32) if csrf_key is None else csrf_key,
            rates={
                "operator": Rate(rates.operator.per_minute, rates.operator.burst),
                "api": Rate(rates.api.per_minute, rates.api.burst),
                "page": Rate(rates.page.per_minute, rates.page.burst),
                "assets": Rate(rates.assets.per_minute, rates.assets.burst),
                "token_failures": Rate(rates.token_failures.per_minute, rates.token_failures.burst),
            },
            max_body_bytes=config.server.max_body_bytes,
            upload_bytes=config.imports.import_bytes,
            tls=config.tls,
        )


class BodyTooLarge(Exception):  # noqa: N818 - raised into the application by ``receive``
    """A request body counted past its limit as it arrived."""

    def __init__(self, limit: int) -> None:
        super().__init__(f"the request body has more than {limit} bytes")
        self.limit = limit


@dataclass(frozen=True)
class _Refused:
    refusal: Refusal
    headers: tuple[tuple[bytes, bytes], ...] = ()

    @property
    def status(self) -> int:
        return status_of(self.refusal)


def _refused(
    code: RefusalCode,
    message: str,
    *,
    limit: Limit | None = None,
    alternatives: Sequence[Segment] = (),
    headers: tuple[tuple[bytes, bytes], ...] = (),
) -> _Refused:
    found = Refusal(
        code=code,
        path=None,
        message=[text(message)],
        alternatives=list(alternatives),
        limit=limit,
    )
    return _Refused(found, headers)


@dataclass(frozen=True)
class _Seen:
    """What the checks read of a request."""

    websocket: bool
    method: str
    path: str
    target: bytes
    """The raw path and query string, where a token is looked for."""
    headers: Mapping[bytes, tuple[bytes, ...]]
    client: str
    """The client's rate-limit key (``client_key``)."""
    root_path: str
    """The server's root path, which the pages' links start from (``chrome.root_link``)."""
    kind: Kind
    """The request's one classification (D414)."""

    @classmethod
    def of(cls, scope: Scope, *, pages: bool) -> "_Seen":
        headers: dict[bytes, list[bytes]] = {}
        for name, value in cast(Sequence[tuple[bytes, bytes]], scope.get("headers", ())):
            headers.setdefault(bytes(name).lower(), []).append(bytes(value))
        path = _route_path(scope)
        raw = cast(bytes | None, scope.get("raw_path")) or path.encode("utf-8", "surrogateescape")
        query = cast(bytes, scope.get("query_string", b""))
        client = cast(tuple[str, int] | None, scope.get("client"))
        return cls(
            websocket=scope["type"] == "websocket",
            method=cast(str, scope.get("method", "GET")).upper(),
            path=path,
            target=bytes(raw) + b"?" + bytes(query),
            headers={name: tuple(values) for name, values in headers.items()},
            client="" if client is None else client_key(str(client[0])),
            root_path=cast(str, scope.get("root_path", "")),
            kind=_kind(path, pages=pages),
        )

    def one(self, name: bytes) -> str | None:
        """The header's value if it is given exactly once, as Latin-1 text."""
        values = self.headers.get(name, ())
        return values[0].decode("latin-1") if len(values) == 1 else None

    @property
    def operator(self) -> bool:
        return self.kind == "operator"

    @property
    def page(self) -> bool:
        """Whether it is at a page path of an application that serves the pages."""
        return self.kind in ("navigable", "page")

    @property
    def curate(self) -> bool:
        """Whether it is at the web bundle's operator entry or below (D412)."""
        return under(self.path, CURATE_PATH)

    @property
    def cors_path(self) -> bool:
        return any(under(self.path, prefix) for prefix in CORS_PREFIXES)

    @property
    def upload(self) -> bool:
        return self.method == "POST" and UPLOAD_PATH.fullmatch(self.path) is not None

    @property
    def attempted(self) -> bool:
        return self.operator and attempted(self.method, self.path)

    @property
    def browser(self) -> bool:
        """Whether a browser sent it: it has an ``Origin`` or a ``Sec-Fetch-*`` header (D263)."""
        return b"origin" in self.headers or any(
            name.startswith(b"sec-fetch-") for name in self.headers
        )

    @property
    def navigation(self) -> bool:
        """Whether it is a top-level navigation to a page from another site with the person's
        activation (D314): each fetch-metadata header given once, exactly as a browser writes
        it, and ``Sec-Fetch-User: ?1``, which a browser sends for a navigation the person
        started, or that a script started within a moment of the person's click or key (its
        transient activation); what bounds the second is the ``page`` rate."""
        return (
            self.method == "GET"
            and not self.websocket
            and self.kind == "navigable"
            and self.one(b"sec-fetch-site") in ("same-site", "cross-site")
            and self.one(b"sec-fetch-mode") == "navigate"
            and self.one(b"sec-fetch-dest") == "document"
            and self.one(b"sec-fetch-user") == "?1"
        )

    @property
    def preflight(self) -> bool:
        return (
            self.method == "OPTIONS"
            and b"origin" in self.headers
            and b"access-control-request-method" in self.headers
        )

    @property
    def origin(self) -> str | None:
        given = self.one(b"origin")
        return None if given is None else origin(given)


def attempted(method: str, path: str) -> bool:
    """Whether a request at the operator router is a write that names its attempt (D477): any but
    a read, and but an upload, whose repeat stores the same bytes under the same name."""
    upload = method == "POST" and UPLOAD_PATH.fullmatch(path) is not None
    return method not in _SAFE_METHODS and not upload


def _kind(path: str, *, pages: bool) -> Kind:
    """The request's kind by the path the routes match (``classify``, D414)."""
    if pages and navigable(path):
        return "navigable"
    if pages and page_path(path):
        return "page"
    if under(path, OPERATOR_PREFIX):
        return "operator"
    if under(path, ASSETS_PREFIX):
        return "asset"
    return "other"


class RequestProtection:
    """The middleware (module docstring). ``clock`` drives the rate buckets."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        policy: Policy,
        clock: Callable[[], float] = time.monotonic,
        pages: bool = False,
    ) -> None:
        self.app = app
        self.policy = policy
        self.pages = pages
        self._buckets = {name: Buckets(rate, clock=clock) for name, rate in policy.rates.items()}
        self._csrf = csrf_token(policy.csrf_key, policy.token_digest)
        self._attempts = Attempts()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] not in ("http", "websocket"):
            raise RuntimeError("request protection passes lifespan, HTTP and WebSocket alone")
        dropped = (OPERATOR_KEY, CSRF_KEY, CLASSIFIED_KEY)
        scope = {key: value for key, value in scope.items() if key not in dropped}
        seen = _Seen.of(scope, pages=self.pages)
        scope = {**scope, CLASSIFIED_KEY: self._classified(seen)}
        found = self._host(seen) or self._origin(seen)
        if found is None and seen.preflight and not seen.websocket:
            found = self._rate(seen, "api" if seen.operator else _CLASS_OF[seen.kind])
            if found is None:
                await self._preflight(seen, send)
                return
        by: str | None = None
        if found is None and not seen.operator:
            found = self._rate(seen, _CLASS_OF[seen.kind])
        elif found is None and seen.websocket:
            found = _refused(RefusalCode.NOT_FOUND, "The operator router serves no WebSocket")
        elif found is None:
            found, by = self._operator(seen)
        if found is None and not seen.websocket:
            found = self._declared(seen)
        if found is not None:
            if seen.websocket:
                await _close(receive, send)
            else:
                await self._refuse(seen, send, found)
            return
        if by is not None:
            scope = {**scope, OPERATOR_KEY: by, CSRF_KEY: self._csrf}
        if seen.websocket:
            await self.app(scope, receive, send)
            return
        await self._forward(scope, seen, receive, send)

    # --- The checks, in order --------------------------------------------------------------

    def _host(self, seen: _Seen) -> _Refused | None:
        given = seen.one(b"host")
        host = None if given is None else host_name(given)
        if host is None or host not in self.policy.hosts:
            return _refused(
                RefusalCode.HOST_NOT_ALLOWED,
                "The Host is not one this server answers to; a DNS-rebinding page cannot make "
                "it one",
            )
        return None

    def _allowed_origins(self, seen: _Seen) -> frozenset[str]:
        if seen.operator or not seen.cors_path:
            return self.policy.origins
        return self.policy.origins | self.policy.cors_origins

    def _origin(self, seen: _Seen) -> _Refused | None:
        given = seen.headers.get(b"origin", ())
        allowed = self._allowed_origins(seen)
        if given and (len(given) != 1 or seen.origin not in allowed):
            return _refused(RefusalCode.ORIGIN_NOT_ALLOWED, "Requests from this origin are refused")
        if seen.curate and seen.one(b"sec-fetch-site") not in _ADMITTED_SITES:
            return _refused(
                RefusalCode.ORIGIN_NOT_ALLOWED,
                "The operator entry opens only in a browser, from a typed address, a bookmark or "
                "this server's own pages",
            )
        site = seen.headers.get(b"sec-fetch-site", ())
        if self.pages and seen.navigation:
            return None
        if not given and any(value.strip().lower() in _CROSS_SITE for value in site):
            return _refused(
                RefusalCode.ORIGIN_NOT_ALLOWED,
                "A request from another site needs an Origin this server allows",
            )
        return None

    async def _preflight(self, seen: _Seen, send: Send) -> None:
        requested = (seen.one(b"access-control-request-method") or "").strip().upper()
        asked = seen.one(b"access-control-request-headers") or ""
        headers = {name.strip().lower() for name in asked.split(",") if name.strip()}
        cors = seen.origin in self.policy.cors_origins and seen.cors_path and not seen.operator
        if not cors or requested not in CORS_METHODS or not headers <= set(CORS_HEADERS):
            refusal = _refused(
                RefusalCode.ORIGIN_NOT_ALLOWED,
                "Cross-origin requests are not allowed here",
                alternatives=[data(origin) for origin in sorted(self.policy.cors_origins)]
                if cors
                else (),
            )
            await self._refuse(seen, send, refusal)
            return
        answer = [
            (b"access-control-allow-methods", ", ".join(CORS_METHODS).encode("ascii")),
            (b"access-control-allow-headers", ", ".join(CORS_HEADERS).encode("ascii")),
            (b"access-control-max-age", b"600"),
            (b"content-length", b"0"),
        ]
        wrapped = self._headers(seen, send, _Started(), preflight=True)
        await wrapped({"type": "http.response.start", "status": 204, "headers": answer})
        await wrapped({"type": "http.response.body", "body": b""})

    def _limited(self, name: RateClass, wait: float) -> _Refused:
        rate = self.policy.rates[name]
        return _refused(
            RefusalCode.LIMIT_EXCEEDED,
            "Too many requests from this client; try again later",
            limit=Limit(name=_LIMIT_NAMES[name], max=rate.per_minute),
            headers=((RETRY_AFTER.lower().encode(), str(max(1, math.ceil(wait))).encode("ascii")),),
        )

    def _classified(self, seen: _Seen) -> Classified:
        """The record of the request (D414)."""
        try:
            root: str | None = root_link(seen.root_path)
        except ValueError:
            root = None
        return Classified(kind=seen.kind, root=root, browser=seen.browser)

    def _rate(self, seen: _Seen, name: RateClass) -> _Refused | None:
        wait = self._buckets[name].take(seen.client)
        return None if wait is None else self._limited(name, wait)

    def _token(self, seen: _Seen) -> bool:
        """Whether the request holds the token in its ``Authorization`` and nowhere else. A
        request without it is told so before the rest of its head is searched for it."""
        digest = self.policy.token_digest
        given = seen.one(b"authorization")
        token = None if given is None else bearer(given)
        if token is None or not verify(token, digest):
            return False
        return not holds_token(seen.target, digest) and not any(
            holds_token(cookie, digest) for cookie in seen.headers.get(b"cookie", ())
        )

    def _operator(self, seen: _Seen) -> tuple[_Refused | None, str | None]:
        if not self._token(seen):
            limited = self._rate(seen, "token_failures")
            if limited is not None:
                return limited, None
            challenge = ((WWW_AUTHENTICATE.lower().encode(), AUTHORIZATION.encode("ascii")),)
            return _refused(RefusalCode.TOKEN_REQUIRED, _TOKEN_MESSAGE, headers=challenge), None
        limited = self._rate(seen, "operator")
        attempt = seen.one(_ATTEMPT) if seen.attempted else None
        formed = attempt is not None and ATTEMPT_RE.fullmatch(attempt) is not None
        # Before any refusal of this request: a repeat that was refused for its own sake would be
        # read as what became of the first (D477).
        if attempt is not None and formed and not self._attempts.first(attempt):
            return _refused(
                RefusalCode.ALREADY_SENT,
                "This request came before, with the same Aibi-Attempt, so it was not run again. "
                "What became of the first is not known here: read what it was to change",
            ), None
        if limited is not None:
            return limited, None
        named = seen.one(OPERATOR_HEADER.encode("ascii"))
        by = None if named is None else attribution(named)
        if by is None:
            return _refused(
                RefusalCode.OPERATOR_REQUIRED,
                "Operator requests name their operator in one Aibi-Operator header: the name, "
                "percent-encoded as UTF-8, 1 to 200 characters without control or bidi formatting "
                "characters, and holding no token or handle",
            ), None
        exempt = seen.method == "GET" and seen.path == CSRF_PATH
        if seen.browser and not exempt:
            given = seen.one(CSRF_HEADER.encode("ascii"))
            if not csrf_ok(given, self.policy.csrf_key, self.policy.token_digest):
                return _refused(
                    RefusalCode.CSRF_REQUIRED,
                    f"A browser's operator requests carry the Aibi-CSRF header that GET "
                    f"{CSRF_PATH} gives",
                ), None
        if seen.attempted and not formed and (seen.browser or _ATTEMPT in seen.headers):
            return _refused(
                RefusalCode.INVALID_VALUE,
                "A browser's request that writes carries one Aibi-Attempt header, 43 base64url "
                "characters drawn for that request alone. This request did nothing. Load the page "
                "again; if this comes back, something between it and the server takes the header "
                "out",
            ), None
        if seen.method not in _SAFE_METHODS:
            expected = "application/octet-stream" if seen.upload else "application/json"
            given_type = seen.one(b"content-type")
            media = None if given_type is None else given_type.partition(";")[0].strip().lower()
            if media != expected:
                return _refused(
                    RefusalCode.UNSUPPORTED_MEDIA_TYPE,
                    "This request's body is not of the content type the path reads",
                    alternatives=[text(expected)],
                ), None
        return None, by

    def _root(self, seen: _Seen) -> str:
        """The root path a refusal page's links start from; none, logged, when the server's is
        unusable (``chrome.root_link``), so that the refusal is still a page."""
        try:
            return root_link(seen.root_path)
        except ValueError:
            _logger.error("The server's root path is not a path of plain segments")
            return ""

    def _limit(self, seen: _Seen) -> int:
        return self.policy.upload_bytes if seen.upload else self.policy.max_body_bytes

    def _too_large(self, limit: int) -> _Refused:
        return _refused(
            RefusalCode.LIMIT_EXCEEDED,
            f"The request body has more than {limit} bytes",
            limit=Limit(name=REQUEST_BYTES, max=limit),
        )

    def _declared(self, seen: _Seen) -> _Refused | None:
        limit = self._limit(seen)
        for value in seen.headers.get(b"content-length", ()):
            digits = value.strip()
            if digits.isdigit() and (len(digits) > 18 or int(digits) > limit):
                return self._too_large(limit)
        return None

    # --- Answering -------------------------------------------------------------------------

    def _headers(
        self, seen: _Seen, send: Send, started: "_Started", *, preflight: bool = False
    ) -> Send:
        """``send``, adding the security headers, and the CORS ones where they apply, to a
        response's start; an ``Access-Control-*`` header is kept only in a preflight's answer,
        which this middleware writes."""
        reachable = bool(self.policy.cors_origins) and seen.cors_path and not seen.operator
        cors = seen.origin if reachable and seen.origin in self.policy.cors_origins else None

        async def sending(message: Message) -> None:
            if message["type"] == "http.response.start":
                started.started = True
                given = cast(Sequence[tuple[bytes, bytes]], message.get("headers", ()))
                headers = [
                    (bytes(name).lower(), bytes(value))
                    for name, value in given
                    if preflight or not bytes(name).lower().startswith(b"access-control-")
                ]
                names = {name for name, _ in headers}
                headers.extend(pair for pair in SECURITY_HEADERS if pair[0] not in names)
                if b"content-security-policy" not in names:
                    headers.append((b"content-security-policy", CONTENT_SECURITY_POLICY))
                stored = seen.kind == "asset" and message["status"] != 200
                if seen.operator or stored:
                    headers = [pair for pair in headers if pair[0] != b"cache-control"]
                    headers.append((b"cache-control", b"no-store"))
                if self.policy.tls:
                    headers.append((b"strict-transport-security", STRICT_TRANSPORT_SECURITY))
                if cors is not None:
                    headers.append((b"access-control-allow-origin", cors.encode("latin-1")))
                if reachable:
                    headers.append((b"vary", b"Origin"))
                message = {**message, "headers": headers}
            await send(message)

        return sending

    async def _refuse(self, seen: _Seen, send: Send, found: _Refused) -> None:
        refusal = blank_secrets(found.refusal)
        # A header outside the table is a programmer error (``ValueError``, a 500 by design,
        # ``errors.checked_headers``): the check is here so that a new check cannot add one.
        checked_headers(found.status, (name.decode("ascii") for name, _ in found.headers))
        page: list[tuple[bytes, bytes]] = []
        if seen.page:
            body = refusal_document(self._root(seen), [refusal])
            kind = b"text/html; charset=utf-8"
            page = [(name.lower().encode(), value.encode()) for name, value in PAGE_HEADERS.items()]
        else:
            body = Refusals(refusals=[refusal]).model_dump_json().encode("utf-8")
            kind = b"application/json"
        headers = [
            (b"content-type", kind),
            (b"content-length", str(len(body)).encode("ascii")),
            *page,
            *found.headers,
        ]
        wrapped = self._headers(seen, send, _Started())
        await wrapped({"type": "http.response.start", "status": found.status, "headers": headers})
        await wrapped({"type": "http.response.body", "body": body})

    async def _forward(self, scope: Scope, seen: _Seen, receive: Receive, send: Send) -> None:
        started = _Started()
        wrapped = self._headers(seen, send, started)
        limit = self._limit(seen)
        received = 0

        async def counted() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(cast(bytes, message.get("body", b"")))
                if received > limit:
                    raise BodyTooLarge(limit)
            return message

        try:
            await self.app(scope, counted, wrapped)
        except BodyTooLarge:
            if started.started:
                raise
            await self._refuse(seen, send, self._too_large(limit))
        except ClientDisconnect:
            if started.started:
                raise
        except Exception:
            if started.started:
                raise
            _logger.exception("An error answering %s %s", seen.method, logged_path(seen.path))
            failed = _refused(RefusalCode.INTERNAL_ERROR, "The server failed")
            await self._refuse(seen, send, failed)


class _Started:
    """Whether a response has started, so that nothing is sent twice."""

    def __init__(self) -> None:
        self.started = False


async def _close(receive: Receive, send: Send) -> None:
    """Refuse a WebSocket connection before it is accepted (a policy violation, 1008)."""
    await receive()
    await send({"type": "websocket.close", "code": 1008})


__all__ = [
    "CORS_PREFIXES",
    "CSRF_PATH",
    "UPLOAD_PATH",
    "BodyTooLarge",
    "Policy",
    "RateClass",
    "RequestProtection",
    "attempted",
]
