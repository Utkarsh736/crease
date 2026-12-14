"""The only component that opens a socket.

A request passes the gate, the egress guard, the circuit breaker, the limiter
and the budget before it leaves. Redirects repeat every check on the new URL.
Responses are capped, hashed and stored as snapshots.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urljoin

import httpx

from crease.clock import Clock
from crease.net.gate import PolicyGate
from crease.net.limiter import CircuitBreaker, RateLimiter, parse_retry_after
from crease.net.policy import SourcePolicy
from crease.net.safety import EgressGuard
from crease.storage.budget import DailyBudget
from crease.storage.snapshots import SnapshotStore

DEFAULT_TIMEOUT_SECONDS = 10.0
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})


class FetchError(Exception):
    """A request did not produce a usable response."""


class NetworkError(FetchError):
    """The transport failed before a response arrived."""


class ResponseTooLarge(FetchError):
    """The body crossed the policy's byte cap."""


class TooManyRedirects(FetchError):
    """The redirect chain ran past the policy limit."""


class HttpError(FetchError):
    def __init__(self, url: str, status_code: int, retry_after: float | None) -> None:
        self.url = url
        self.status_code = status_code
        self.retry_after = retry_after
        super().__init__(f"{url}: HTTP {status_code}")


class NotModified(FetchError):
    """The server confirmed the cached copy is current."""

    def __init__(self, url: str, etag: str | None, last_modified: str | None) -> None:
        self.url = url
        self.etag = etag
        self.last_modified = last_modified
        super().__init__(f"{url}: not modified")


@dataclass(frozen=True)
class FetchResult:
    url: str
    status_code: int
    headers: Mapping[str, str]
    body: bytes
    sha256: str
    fetched_at: datetime

    @property
    def etag(self) -> str | None:
        return self.headers.get("etag")

    @property
    def last_modified(self) -> str | None:
        return self.headers.get("last-modified")


def build_client(timeout: float = DEFAULT_TIMEOUT_SECONDS) -> httpx.Client:
    """A client that never follows redirects on its own and ignores proxy env vars."""
    return httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False)


class Fetcher:
    def __init__(
        self,
        policy: SourcePolicy,
        *,
        client: httpx.Client,
        gate: PolicyGate,
        guard: EgressGuard,
        limiter: RateLimiter,
        breaker: CircuitBreaker,
        budget: DailyBudget,
        snapshots: SnapshotStore,
        clock: Clock,
    ) -> None:
        self._policy = policy
        self._client = client
        self._gate = gate
        self._guard = guard
        self._limiter = limiter
        self._breaker = breaker
        self._budget = budget
        self._snapshots = snapshots
        self._clock = clock

    def get(
        self,
        url: str,
        *,
        etag: str | None = None,
        last_modified: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> FetchResult:
        current = url
        for _ in range(self._policy.max_redirects + 1):
            self._gate.check(current)
            self._guard.check(current)
            self._breaker.check()
            self._limiter.wait()
            self._budget.consume()

            request_headers = self._build_headers(etag, last_modified, headers)
            try:
                status, response_headers, body = self._send(current, request_headers)
            except httpx.HTTPError as exc:
                self._breaker.record_failure()
                raise NetworkError(f"{current}: {exc}") from exc

            if status in REDIRECT_STATUSES:
                location = response_headers.get("location")
                if not location:
                    raise FetchError(f"{current}: redirect without a location")
                current = urljoin(current, location)
                continue

            if status == 304:
                raise NotModified(
                    current,
                    response_headers.get("etag"),
                    response_headers.get("last-modified"),
                )

            if status >= 400:
                self._breaker.record_failure()
                raise HttpError(
                    current,
                    status,
                    parse_retry_after(response_headers.get("retry-after"), self._clock.now()),
                )

            self._breaker.record_success()
            digest = self._snapshots.write(body)
            return FetchResult(
                url=current,
                status_code=status,
                headers=response_headers,
                body=body,
                sha256=digest,
                fetched_at=self._clock.now(),
            )

        raise TooManyRedirects(f"{url}: more than {self._policy.max_redirects} redirects")

    def _build_headers(
        self,
        etag: str | None,
        last_modified: str | None,
        extra: Mapping[str, str] | None,
    ) -> dict[str, str]:
        headers = {"User-Agent": self._policy.user_agent}
        if extra is not None:
            headers.update(extra)
        if etag is not None:
            headers["If-None-Match"] = etag
        if last_modified is not None:
            headers["If-Modified-Since"] = last_modified
        return headers

    def _send(self, url: str, headers: Mapping[str, str]) -> tuple[int, dict[str, str], bytes]:
        with self._client.stream("GET", url, headers=headers) as response:
            status = response.status_code
            response_headers = dict(response.headers)
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > self._policy.max_response_bytes:
                    raise ResponseTooLarge(
                        f"{url}: body is larger than {self._policy.max_response_bytes} bytes"
                    )
                chunks.append(chunk)
            return status, response_headers, b"".join(chunks)
