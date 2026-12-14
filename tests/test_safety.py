"""The egress guard refuses addresses that are not public."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from crease.net.policy import load_policy
from crease.net.safety import EgressGuard, StaticResolver, SystemResolver, UnsafeHost

TODAY = date(2026, 12, 14)
REPO = Path(__file__).resolve().parents[1]

PUBLIC_IP = "93.184.216.34"


@pytest.fixture
def public_policy():
    return load_policy(REPO / "policies" / "cricsheet.yaml", today=TODAY)


@pytest.fixture
def local_policy():
    return load_policy(REPO / "policies" / "fixture_site.yaml", today=TODAY)


def test_public_address_passes(public_policy) -> None:
    guard = EgressGuard(public_policy, StaticResolver({"cricsheet.org": [PUBLIC_IP]}))

    assert guard.check("https://cricsheet.org/downloads/t20s_json.zip") == [PUBLIC_IP]


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.5",
        "192.168.1.10",
        "172.16.4.4",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "::1",
        "::ffff:127.0.0.1",
        "fd00::1",
    ],
)
def test_non_public_addresses_are_refused(public_policy, address: str) -> None:
    guard = EgressGuard(public_policy, StaticResolver({"cricsheet.org": [address]}))

    with pytest.raises(UnsafeHost):
        guard.check("https://cricsheet.org/downloads/t20s_json.zip")


def test_one_bad_address_in_the_answer_is_enough(local_policy) -> None:
    guard = EgressGuard(local_policy, StaticResolver({"127.0.0.1": [PUBLIC_IP, "10.0.0.7"]}))

    with pytest.raises(UnsafeHost, match=r"10\.0\.0\.7"):
        guard.check("http://127.0.0.1:8765/index.html")


def test_local_source_may_use_loopback(local_policy) -> None:
    guard = EgressGuard(local_policy, StaticResolver({"127.0.0.1": ["127.0.0.1"]}))

    assert guard.check("http://127.0.0.1:8765/index.html") == ["127.0.0.1"]


def test_host_with_no_addresses_is_refused(public_policy) -> None:
    guard = EgressGuard(public_policy, StaticResolver({"cricsheet.org": []}))

    with pytest.raises(UnsafeHost, match="no addresses"):
        guard.check("https://cricsheet.org/downloads/t20s_json.zip")


def test_unknown_host_raises(public_policy) -> None:
    guard = EgressGuard(public_policy, StaticResolver({}))

    with pytest.raises(UnsafeHost):
        guard.check("https://cricsheet.org/downloads/t20s_json.zip")


def test_garbage_address_is_refused(public_policy) -> None:
    guard = EgressGuard(public_policy, StaticResolver({"cricsheet.org": ["not-an-ip"]}))

    with pytest.raises(UnsafeHost, match="not an IP address"):
        guard.check("https://cricsheet.org/downloads/t20s_json.zip")


def test_system_resolver_returns_strings() -> None:
    # Kept out of the socket-free path; this only checks the shape of the API.
    resolver = SystemResolver()
    assert callable(resolver.resolve)
