"""Fetcher behaviour, driven by a mock transport so no socket opens."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path

import httpx
import pytest
from sqlalchemy import Engine

from crease.clock import FakeClock, FakeSleeper
from crease.net.fetcher import (
    Fetcher,
    HttpError,
    NetworkError,
    NotModified,
    ResponseTooLarge,
    TooManyRedirects,
)
from crease.net.gate import PolicyGate, PolicyViolation
from crease.net.limiter import CircuitBreaker, CircuitOpen, RateLimiter
from crease.net.policy import load_policy
from crease.net.safety import EgressGuard, StaticResolver
from crease.storage.budget import BudgetExhausted, DailyBudget
from crease.storage.db import engine_for
from crease.storage.snapshots import SnapshotStore

TODAY = date(2026, 12, 14)
REPO = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8765"
MATCH = f"{BASE}/matches/a.html"

Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    created = engine_for(tmp_path / "data")
    try:
        yield created
    finally:
        created.dispose()


def make_fetcher(
    engine: Engine,
    tmp_path: Path,
    handler: Handler,
    *,
    limit: int = 10,
    min_delay_ms: int = 0,
    breaker: CircuitBreaker | None = None,
) -> tuple[Fetcher, FakeClock, FakeSleeper]:
    policy = load_policy(REPO / "policies" / "fixture_site.yaml", today=TODAY)
    clock = FakeClock()
    sleeper = FakeSleeper(clock)
    fetcher = Fetcher(
        policy,
        client=httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False),
        gate=PolicyGate(policy),
        guard=EgressGuard(policy, StaticResolver({"127.0.0.1": ["127.0.0.1"]})),
        limiter=RateLimiter(min_delay_ms, clock, sleeper, jitter=0.0),
        breaker=breaker or CircuitBreaker(clock),
        budget=DailyBudget(engine, policy.source_id, limit, clock),
        snapshots=SnapshotStore(tmp_path / "snapshots"),
        clock=clock,
    )
    return fetcher, clock, sleeper


def test_a_200_is_stored_and_returned(engine: Engine, tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["user-agent"].startswith("crease/")
        return httpx.Response(200, text="<html>ok</html>", headers={"etag": '"v1"'})

    fetcher, _, _ = make_fetcher(engine, tmp_path, handler)

    result = fetcher.get(MATCH)

    assert result.status_code == 200
    assert result.body == b"<html>ok</html>"
    assert result.sha256
    assert result.etag == '"v1"'
    snapshots = SnapshotStore(tmp_path / "snapshots")
    assert snapshots.read(result.sha256) == b"<html>ok</html>"


def test_conditional_headers_are_sent(engine: Engine, tmp_path: Path) -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(dict(request.headers))
        return httpx.Response(200, text="fresh")

    fetcher, _, _ = make_fetcher(engine, tmp_path, handler)
    fetcher.get(MATCH, etag='"v1"', last_modified="Mon, 14 Dec 2026 10:00:00 GMT")

    assert seen["if-none-match"] == '"v1"'
    assert seen["if-modified-since"] == "Mon, 14 Dec 2026 10:00:00 GMT"


def test_a_304_raises_not_modified(engine: Engine, tmp_path: Path) -> None:
    fetcher, _, _ = make_fetcher(
        engine, tmp_path, lambda request: httpx.Response(304, headers={"etag": '"v1"'})
    )

    with pytest.raises(NotModified) as caught:
        fetcher.get(MATCH, etag='"v1"')

    assert caught.value.etag == '"v1"'


def test_a_redirect_inside_the_policy_is_followed(engine: Engine, tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/matches/a.html":
            return httpx.Response(302, headers={"location": "/matches/b.html"})
        return httpx.Response(200, text="final")

    fetcher, _, _ = make_fetcher(engine, tmp_path, handler)

    result = fetcher.get(MATCH)

    assert result.url.endswith("/matches/b.html")
    assert result.body == b"final"


def test_a_redirect_into_a_denied_path_is_blocked(engine: Engine, tmp_path: Path) -> None:
    fetcher, _, _ = make_fetcher(
        engine,
        tmp_path,
        lambda request: httpx.Response(302, headers={"location": "/admin/dump.html"}),
    )

    with pytest.raises(PolicyViolation, match="deny rule"):
        fetcher.get(MATCH)


def test_a_redirect_loop_stops_at_the_policy_limit(engine: Engine, tmp_path: Path) -> None:
    fetcher, _, _ = make_fetcher(
        engine,
        tmp_path,
        lambda request: httpx.Response(302, headers={"location": "/matches/a.html"}),
    )

    with pytest.raises(TooManyRedirects, match="more than 1"):
        fetcher.get(MATCH)


def test_a_429_reports_the_retry_after(engine: Engine, tmp_path: Path) -> None:
    fetcher, _, _ = make_fetcher(
        engine, tmp_path, lambda request: httpx.Response(429, headers={"retry-after": "30"})
    )

    with pytest.raises(HttpError) as caught:
        fetcher.get(MATCH)

    assert caught.value.status_code == 429
    assert caught.value.retry_after == 30.0


def test_repeated_failures_open_the_breaker(engine: Engine, tmp_path: Path) -> None:
    fetcher, _, _ = make_fetcher(
        engine, tmp_path, lambda request: httpx.Response(503), breaker=CircuitBreaker(FakeClock())
    )

    for _ in range(3):
        with pytest.raises(HttpError):
            fetcher.get(MATCH)

    with pytest.raises(CircuitOpen):
        fetcher.get(MATCH)


def test_a_network_error_is_wrapped(engine: Engine, tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    fetcher, _, _ = make_fetcher(engine, tmp_path, handler)

    with pytest.raises(NetworkError, match="connection refused"):
        fetcher.get(MATCH)


def test_an_oversized_body_is_refused(engine: Engine, tmp_path: Path) -> None:
    big = b"x" * 2_000_001
    fetcher, _, _ = make_fetcher(engine, tmp_path, lambda request: httpx.Response(200, content=big))

    with pytest.raises(ResponseTooLarge, match="2000000"):
        fetcher.get(MATCH)


def test_the_budget_caps_the_run(engine: Engine, tmp_path: Path) -> None:
    fetcher, _, _ = make_fetcher(
        engine, tmp_path, lambda request: httpx.Response(200, text="ok"), limit=1
    )
    fetcher.get(MATCH)

    with pytest.raises(BudgetExhausted):
        fetcher.get(MATCH)


def test_requests_are_spaced(engine: Engine, tmp_path: Path) -> None:
    fetcher, _, sleeper = make_fetcher(
        engine, tmp_path, lambda request: httpx.Response(200, text="ok"), min_delay_ms=1000
    )
    fetcher.get(MATCH)
    fetcher.get(MATCH)

    assert sleeper.waits == [pytest.approx(1.0)]


def test_the_gate_runs_before_the_transport(engine: Engine, tmp_path: Path) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, text="should not happen")

    fetcher, _, _ = make_fetcher(engine, tmp_path, handler)

    with pytest.raises(PolicyViolation):
        fetcher.get(f"{BASE}/secrets.html")

    assert calls == []
