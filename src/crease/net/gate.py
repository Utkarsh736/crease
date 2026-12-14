"""URL allowlists.

Every request and every redirect hop passes through this gate. A URL outside
`allow_paths`, or inside `deny_paths`, never reaches the network.

Patterns use shell globs, so `*` also matches `/`. `/matches/*` therefore covers
nested paths under `/matches/`. Keep patterns narrow enough that this is clear.
"""

from __future__ import annotations

from fnmatch import fnmatchcase
from urllib.parse import urlsplit

from crease.net.policy import DEFAULT_PORTS, SourcePolicy


class PolicyViolation(Exception):
    """The request is outside what the source policy allows."""


class PolicyGate:
    def __init__(self, policy: SourcePolicy) -> None:
        self._policy = policy

    def check(self, url: str) -> str:
        """Return the URL when it passes, raise otherwise."""
        parts = urlsplit(url)

        if parts.username or parts.password:
            raise PolicyViolation(f"{url}: URL carries credentials")
        if parts.scheme not in DEFAULT_PORTS:
            raise PolicyViolation(f"{url}: scheme {parts.scheme!r} is not allowed")
        if parts.scheme != self._policy.scheme:
            raise PolicyViolation(
                f"{url}: scheme {parts.scheme} does not match "
                f"the policy scheme {self._policy.scheme}"
            )

        host = (parts.hostname or "").casefold()
        if host != self._policy.host.casefold():
            raise PolicyViolation(f"{url}: host {host!r} is not the policy host")

        port = parts.port or DEFAULT_PORTS[parts.scheme]
        if port != self._policy.port:
            raise PolicyViolation(f"{url}: port {port} is not the policy port")

        path = parts.path or "/"
        if any(fnmatchcase(path, pattern) for pattern in self._policy.deny_paths):
            raise PolicyViolation(f"{url}: path matches a deny rule")
        if not any(fnmatchcase(path, pattern) for pattern in self._policy.allow_paths):
            raise PolicyViolation(f"{url}: path is outside allow_paths")

        return url
