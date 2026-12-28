"""Refusals over HTTP (SPEC §8.6, D265).

Every error response on every router is ``{"refusals": [Refusal, …]}``, but at the catalogue
page's paths, where it is a page (D311): at least one refusal, and all of a change's failing stage
(D246) or of an import. Its status is the first refusal's
(``status_of``):

- 400 ``HOST_NOT_ALLOWED`` and ``OPERATOR_REQUIRED``; 401 ``TOKEN_REQUIRED``; 403
  ``ORIGIN_NOT_ALLOWED`` and ``CSRF_REQUIRED``;
- 404 ``NOT_FOUND``, ``UNKNOWN_RELEASE``, ``UNKNOWN_PROPOSAL`` and ``UNKNOWN_DATASET``; 405
  ``METHOD_NOT_ALLOWED``;
- 409 ``DATASET_BUSY``, ``CONFLICT``, ``NO_SESSION``, ``NO_CHANGE``, ``DATASET_EXISTS``,
  ``RELEASE_WITHDRAWN``, ``ERASURE_BLOCKED`` and ``ALREADY_SENT``; 411 ``LENGTH_REQUIRED``;
- ``LIMIT_EXCEEDED``: 408 naming ``upload_idle_seconds``, ``tool_body_idle_seconds`` or
  ``upload_seconds``, 413 naming ``request_bytes``, 429 naming a rate (``operator_requests``,
  ``api_requests``, ``page_requests``, ``asset_requests``, ``token_failures`` and
  ``proposal_requests``) and 503 naming ``concurrent_imports``, ``concurrent_previews``,
  ``tool_calls``, ``client_tool_calls`` or ``tool_seconds`` (with ``Retry-After``), and 422 naming
  any other limit;
- 415 ``UNSUPPORTED_MEDIA_TYPE``; 500 ``INTERNAL_ERROR``, which says nothing more;
- 422 every other code, a pack's included.

``install`` registers the handlers that turn the core's refusals, FastAPI's validation errors
(of path and query parameters: bodies are read by ``load_request``), Starlette's own 404 and 405
and any other exception into refusals. With the catalogue page served (``pages``), a refusal at a
page path is a page instead, ``refused_page``: the same refusals and status, as HTML, with the
pages' policy and ``Cache-Control: no-store`` (D311, D313), its links from the server's root
path. Whether a request is at a page path, and that root, are what request protection recorded
in its scope (``classify``, D414), never classified here again: a mount's scope holds the mount's
path and root, so a refusal inside a mount at ``/m/datasets`` is JSON, as protection's own would
be, and an unusable root path raises (D312). A refusal's response carries, beside the security
headers, only those ``RESPONSE_HEADERS`` gives its status (``checked_headers`` refuses another),
the table the OpenAPI document declares them from. No response quotes the request: a parameter is
named, not echoed, and ``refused`` and ``refused_page``, which every handler answers through,
write each refusal with anything of a token's or a handle's shape
blanked (``blank_secrets``), whichever service raised it.

Every handler is a plain function, which Starlette runs in a worker thread, so that a refusal of any
size keeps no other request waiting on the event loop (D478).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

from aibi.core.api.chrome import PAGE_HEADERS, refusal_document
from aibi.core.classify import classified, root_of
from aibi.core.importers.errors import ImportRefused
from aibi.core.operator.auth import AUTHORIZATION
from aibi.core.schema.limits import (
    API_REQUESTS,
    ASSET_REQUESTS,
    CLIENT_TOOL_CALLS,
    CONCURRENT_IMPORTS,
    CONCURRENT_PREVIEWS,
    OPERATOR_REQUESTS,
    PAGE_REQUESTS,
    PROPOSAL_REQUESTS,
    REQUEST_BYTES,
    TOKEN_FAILURES,
    TOOL_BODY_IDLE_SECONDS,
    TOOL_CALLS,
    TOOL_SECONDS,
    UPLOAD_IDLE_SECONDS,
    UPLOAD_SECONDS,
)
from aibi.core.schema.operator import Refusals
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.refusals import Refusal, RefusalCode, blank_secrets
from aibi.core.store.build import BuildRefused
from aibi.core.store.carry import CarryRefused
from aibi.core.store.edits import EditRefused
from aibi.core.store.store import StoreRefused

R = RefusalCode
_STATUS: Mapping[str, int] = {
    R.HOST_NOT_ALLOWED: 400,
    R.OPERATOR_REQUIRED: 400,
    R.TOKEN_REQUIRED: 401,
    R.ORIGIN_NOT_ALLOWED: 403,
    R.CSRF_REQUIRED: 403,
    R.ALREADY_SENT: 409,
    R.NOT_FOUND: 404,
    R.UNKNOWN_RELEASE: 404,
    R.UNKNOWN_PROPOSAL: 404,
    R.UNKNOWN_DATASET: 404,
    R.METHOD_NOT_ALLOWED: 405,
    R.DATASET_BUSY: 409,
    R.CONFLICT: 409,
    R.NO_SESSION: 409,
    R.NO_CHANGE: 409,
    R.DATASET_EXISTS: 409,
    R.PROTECTION_LOST: 409,
    R.CURATION_MOVED: 409,
    R.RELEASE_WITHDRAWN: 409,
    R.ERASURE_BLOCKED: 409,
    R.LENGTH_REQUIRED: 411,
    R.UNSUPPORTED_MEDIA_TYPE: 415,
    R.INTERNAL_ERROR: 500,
}
_LIMITS: Mapping[str, int] = {
    UPLOAD_IDLE_SECONDS: 408,
    TOOL_BODY_IDLE_SECONDS: 408,
    UPLOAD_SECONDS: 408,
    REQUEST_BYTES: 413,
    OPERATOR_REQUESTS: 429,
    API_REQUESTS: 429,
    PAGE_REQUESTS: 429,
    ASSET_REQUESTS: 429,
    TOKEN_FAILURES: 429,
    PROPOSAL_REQUESTS: 429,
    CONCURRENT_IMPORTS: 503,
    CONCURRENT_PREVIEWS: 503,
    TOOL_CALLS: 503,
    CLIENT_TOOL_CALLS: 503,
    TOOL_SECONDS: 503,
}
RETRY_IMPORT = 30
"""The ``Retry-After`` of an import refused while ``concurrent_imports`` run, in seconds."""
RETRY_PREVIEW = 5
"""The ``Retry-After`` of a preview refused while another is worked out, in seconds (D466)."""
RETRY_AFTER = "Retry-After"
WWW_AUTHENTICATE = "WWW-Authenticate"
ALLOW = "Allow"
RESPONSE_HEADERS: Mapping[int, tuple[str, ...]] = {
    401: (WWW_AUTHENTICATE,),
    405: (ALLOW,),
    429: (RETRY_AFTER,),
    503: (RETRY_AFTER,),
}
"""The headers a refusal's response carries beside the security and transport ones, by status:
the one table the server's answers are checked against (``checked_headers``) and the OpenAPI
document declares (``api.openapi``). A status not listed carries none. Each is optional: a
proposal's 429 has no ``Retry-After``, a 405 raised without ``Allow`` has none."""


def status_of(refusal: Refusal) -> int:
    """The HTTP status of a refusal, by its code and, for ``LIMIT_EXCEEDED``, its limit."""
    code = str(refusal.code)
    if code == R.LIMIT_EXCEEDED:
        return 422 if refusal.limit is None else _LIMITS.get(refusal.limit.name, 422)
    return _STATUS.get(code, 422)


def _retry(refusal: Refusal) -> int:
    """The seconds a 503 says to wait: a preview's are its own, since most take a moment."""
    previewing = refusal.limit is not None and refusal.limit.name == CONCURRENT_PREVIEWS
    return RETRY_PREVIEW if previewing else RETRY_IMPORT


def refusal_statuses() -> frozenset[int]:
    """Every status a refusal is answered with: those of its codes and limits, 422 for the others
    (``status_of``) and 401, which a request without the curator token gets (the OpenAPI document
    declares each, ``api.openapi``). ``_Handlers.http`` passes another client error's status
    through, which the document's ``default`` response covers."""
    return frozenset({*_STATUS.values(), *_LIMITS.values(), 422, 401})


def checked_headers(status: int, names: Iterable[str]) -> None:
    """Refuse (``ValueError``) a response header ``status`` does not carry (``RESPONSE_HEADERS``):
    a header the OpenAPI document would not declare is a bug here, not a fact it omits. The error
    is a programmer's, never a client's, so it is not caught: from a handler it becomes the JSON
    500 ``INTERNAL_ERROR`` (with the security headers), and from request protection the server's
    own 500, by design (D416)."""
    allowed = {name.lower() for name in RESPONSE_HEADERS.get(status, ())}
    if undeclared := sorted({name.lower() for name in names} - allowed):
        raise ValueError(
            f"a {status} refusal carries headers the API does not declare: {undeclared}"
        )


def refused(
    refusals: Sequence[Refusal],
    *,
    status: int | None = None,
    headers: Mapping[str, str] | None = None,
) -> Response:
    """The response that refuses a request: the first refusal's status unless ``status`` is
    given, with ``Retry-After`` for an import or a preview refused while others run, and every token
    or handle shape blanked (D265)."""
    listed = [blank_secrets(found) for found in refusals]
    answer = status if status is not None else status_of(listed[0])
    extra = dict(headers or {})
    if answer == 503:
        extra.setdefault(RETRY_AFTER, str(_retry(listed[0])))
    checked_headers(answer, extra)
    body = Refusals(refusals=listed).model_dump_json()
    return Response(body, status_code=answer, media_type="application/json", headers=extra)


def refused_page(
    root: str,
    refusals: Sequence[Refusal],
    *,
    status: int | None = None,
    headers: Mapping[str, str] | None = None,
) -> Response:
    """``refused``'s refusals as a catalogue page (D311): its status and ``Retry-After`` alike,
    every token or handle shape blanked, with the pages' headers (D313)."""
    listed = [blank_secrets(found) for found in refusals]
    answer = status if status is not None else status_of(listed[0])
    extra = dict(headers or {})
    if answer == 503:
        extra.setdefault(RETRY_AFTER, str(_retry(listed[0])))
    checked_headers(answer, extra)
    extra.update(PAGE_HEADERS)
    body = refusal_document(root, listed)
    return Response(body, status_code=answer, media_type="text/html", headers=extra)


def refusal(
    code: RefusalCode, *message: Segment | str, alternatives: Sequence[str] = ()
) -> Refusal:
    """A refusal without a path: a part given as a string is the server's own words, a segment is
    kept as it is (a name or a library's message is ``data``, D397)."""
    return Refusal(
        code=code,
        path=None,
        message=[text(part) if isinstance(part, str) else part for part in message],
        alternatives=[text(alternative) for alternative in alternatives],
    )


@dataclass(frozen=True)
class _Handlers:
    """The handlers of one application, none of them a coroutine (module docstring); ``pages``
    when it serves the catalogue page."""

    pages: bool

    def answer(
        self,
        request: Request,
        refusals: Sequence[Refusal],
        *,
        status: int | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> Response:
        found = classified(request.scope)
        if self.pages and found is not None and found.page:
            return refused_page(root_of(request.scope), refusals, status=status, headers=headers)
        return refused(refusals, status=status, headers=headers)

    def store(self, request: Request, error: Exception) -> Response:
        assert isinstance(error, StoreRefused)
        return self.answer(request, [error.refusal])

    def refusals(self, request: Request, error: Exception) -> Response:
        assert isinstance(error, ImportRefused | EditRefused | BuildRefused | CarryRefused)
        return self.answer(request, error.refusals)

    def parameters(self, request: Request, error: Exception) -> Response:
        assert isinstance(error, RequestValidationError)
        found: list[Refusal] = []
        for details in error.errors():
            where, *rest = (str(element) for element in details.get("loc", ()))
            name = rest[0] if rest else where
            problem = "is missing" if details.get("type") == "missing" else "is not valid"
            found.append(
                refusal(
                    RefusalCode.INVALID_VALUE,
                    "The ",
                    data(where),
                    " parameter ",
                    data(name),
                    f" {problem}: ",
                    data(str(details.get("msg", ""))),
                )
            )
        invalid = refusal(RefusalCode.INVALID_VALUE, "A parameter is not valid")
        return self.answer(request, found or [invalid])

    def http(self, request: Request, error: Exception) -> Response:
        assert isinstance(error, StarletteHTTPException)
        if error.status_code == 404:
            return self.answer(request, [refusal(RefusalCode.NOT_FOUND, "Nothing is at this path")])
        if error.status_code == 405:
            allowed = (error.headers or {}).get("Allow", "")
            methods = [method.strip() for method in allowed.split(",") if method.strip()]
            found = refusal(
                RefusalCode.METHOD_NOT_ALLOWED,
                "This path does not take this method",
                alternatives=methods,
            )
            return self.answer(request, [found], headers={ALLOW: allowed} if allowed else None)
        if error.status_code == 401:
            found = refusal(
                RefusalCode.TOKEN_REQUIRED,
                "Operator requests carry the curator token: Authorization: Bearer <token>",
            )
            return self.answer(request, [found], headers={WWW_AUTHENTICATE: AUTHORIZATION})
        if 400 <= error.status_code < 500:
            found = refusal(RefusalCode.INVALID_VALUE, "The request is not one this path takes")
            return self.answer(request, [found], status=error.status_code)
        failed = refusal(RefusalCode.INTERNAL_ERROR, "The server failed")
        return self.answer(request, [failed], status=500)

    def unexpected(self, request: Request, error: Exception) -> Response:
        return self.answer(request, [refusal(RefusalCode.INTERNAL_ERROR, "The server failed")])


def install(app: FastAPI, *, pages: bool = False) -> None:
    """Register the handlers that answer every error with refusals, as pages at the page paths
    when the application serves the catalogue page."""
    handlers = _Handlers(pages)
    app.add_exception_handler(StoreRefused, handlers.store)
    for kind in (ImportRefused, EditRefused, BuildRefused, CarryRefused):
        app.add_exception_handler(kind, handlers.refusals)
    app.add_exception_handler(RequestValidationError, handlers.parameters)
    app.add_exception_handler(StarletteHTTPException, handlers.http)
    app.add_exception_handler(Exception, handlers.unexpected)


__all__ = [
    "ALLOW",
    "RESPONSE_HEADERS",
    "RETRY_AFTER",
    "RETRY_IMPORT",
    "WWW_AUTHENTICATE",
    "checked_headers",
    "install",
    "refusal",
    "refusal_statuses",
    "refused",
    "refused_page",
    "status_of",
]
