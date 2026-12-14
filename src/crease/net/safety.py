"""Egress guard.

The URL gate decides which URLs we want. This guard checks where they actually
point. A hostname that resolves to loopback, a private range or a metadata
address gets refused before a socket opens.
"""

from __future__ import annotations

import ipaddress
import socket
from typing import Protocol
from urllib.parse import urlsplit

from crease.net.policy import DEFAULT_PORTS, SourcePolicy


class UnsafeHost(Exception):
    """The host resolves to an address Crease will not connect to."""


class AddressResolver(Protocol):
    def resolve(self, host: str, port: int) -> list[str]:
        """Return every address the host resolves to."""


class SystemResolver:
    def resolve(self, host: str, port: int) -> list[str]:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        return sorted({str(info[4][0]) for info in infos})


class StaticResolver:
    """A resolver with a fixed table, for tests."""

    def __init__(self, table: dict[str, list[str]]) -> None:
        self._table = {host.casefold(): list(addresses) for host, addresses in table.items()}

    def resolve(self, host: str, port: int) -> list[str]:
        del port
        try:
            return self._table[host.casefold()]
        except KeyError:
            raise UnsafeHost(f"{host}: no address in the test resolver") from None


def _public_addresses(host: str, addresses: list[str], *, allow_loopback: bool) -> list[str]:
    if not addresses:
        raise UnsafeHost(f"{host}: resolved to no addresses")

    checked: list[str] = []
    for raw in addresses:
        try:
            address = ipaddress.ip_address(raw)
        except ValueError:
            raise UnsafeHost(f"{host}: {raw!r} is not an IP address") from None

        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
            address = address.ipv4_mapped

        if address.is_loopback:
            if allow_loopback:
                checked.append(str(address))
                continue
            raise UnsafeHost(f"{host} resolves to loopback {raw}")

        if not address.is_global:
            raise UnsafeHost(f"{host} resolves to non-public address {raw}")

        checked.append(str(address))

    return checked


class EgressGuard:
    def __init__(self, policy: SourcePolicy, resolver: AddressResolver) -> None:
        self._policy = policy
        self._resolver = resolver

    def check(self, url: str) -> list[str]:
        """Resolve the URL's host and refuse anything that is not public."""
        parts = urlsplit(url)
        host = parts.hostname or ""
        if not host:
            raise UnsafeHost(f"{url}: no host to resolve")
        port = parts.port or DEFAULT_PORTS.get(parts.scheme, 443)
        addresses = self._resolver.resolve(host, port)
        return _public_addresses(host, addresses, allow_loopback=self._policy.is_local)
