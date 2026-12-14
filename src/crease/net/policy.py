"""Source policies.

A policy says which paths we may fetch from a source, how often, and which
licence covers the data. The fetcher loads one before the first request, so a
source without a reviewed policy cannot be scraped.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

MAX_POLICY_AGE_DAYS = 180
MAX_RESPONSE_BYTES_LIMIT = 10_000_000
MIN_PUBLIC_DELAY_MS = 1000
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
DEFAULT_PORTS = {"http": 80, "https": 443}


class SourceKind(StrEnum):
    HTML = "html"
    BULK = "bulk"
    API = "api"


class RobotsVerdict(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    UNKNOWN = "unknown"


class PolicyError(Exception):
    """A policy cannot be used. The message names the reason."""


class PolicyNotFound(PolicyError):
    pass


class PolicyInvalid(PolicyError):
    pass


class PolicyDisabled(PolicyError):
    """The source is switched off in its policy. The runner skips it."""


class PolicyDenied(PolicyError):
    """Robots or terms say no, or we never checked."""


class PolicyExpired(PolicyError):
    """The terms review is older than we allow."""


class SourcePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(pattern=r"^[a-z0-9_]+$")
    display_name: str = Field(min_length=1)
    enabled: bool = True
    kind: SourceKind
    base_url: str
    terms_url: str | None
    terms_retrieved_at: date
    terms_notes: str = Field(min_length=1)
    license: str | None
    attribution: str | None
    robots_verdict: RobotsVerdict
    robots_sha256: str | None = None
    allow_paths: list[str] = Field(min_length=1)
    deny_paths: list[str] = Field(default_factory=list)
    max_requests_per_run: int = Field(ge=1, le=10_000)
    max_requests_per_day: int = Field(ge=1)
    min_delay_ms: int = Field(ge=0)
    concurrency: int = Field(default=1, ge=1)
    max_redirects: int = Field(ge=0, le=3)
    max_response_bytes: int = Field(ge=1, le=MAX_RESPONSE_BYTES_LIMIT)
    user_agent: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_consistency(self) -> SourcePolicy:
        parts = urlsplit(self.base_url)
        if parts.scheme not in DEFAULT_PORTS:
            raise ValueError(f"base_url must be http or https, got {parts.scheme!r}")
        if not parts.hostname:
            raise ValueError("base_url needs a host")
        if parts.username or parts.password:
            raise ValueError("base_url must not carry credentials")
        if self.max_requests_per_day < self.max_requests_per_run:
            raise ValueError("max_requests_per_day is below max_requests_per_run")
        if self.concurrency != 1:
            raise ValueError("v1 fetches one request at a time, set concurrency to 1")
        for path in self.allow_paths + self.deny_paths:
            if not path.startswith("/"):
                raise ValueError(f"path rule must start with '/', got {path!r}")
        for pattern in self.allow_paths:
            if "*" not in pattern and not pattern.startswith("/"):
                raise ValueError(f"bad allow pattern {pattern!r}")
        if not self.is_local and self.min_delay_ms < MIN_PUBLIC_DELAY_MS:
            raise ValueError(
                f"a public source needs min_delay_ms >= {MIN_PUBLIC_DELAY_MS}, "
                f"got {self.min_delay_ms}"
            )
        if not self.is_local and self.terms_url is None and self.license is None:
            raise ValueError("a public source needs a terms URL or a licence")
        return self

    @property
    def host(self) -> str:
        return urlsplit(self.base_url).hostname or ""

    @property
    def scheme(self) -> str:
        return urlsplit(self.base_url).scheme

    @property
    def port(self) -> int:
        parts = urlsplit(self.base_url)
        return parts.port or DEFAULT_PORTS[parts.scheme]

    @property
    def is_local(self) -> bool:
        return self.host in LOCAL_HOSTS

    def version(self) -> str:
        """First 12 characters of the hash of the canonical policy."""
        payload = json.dumps(
            self.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _first_problem(exc: ValidationError) -> str:
    error: Any = exc.errors()[0]
    location = ".".join(str(part) for part in error.get("loc", ())) or "policy"
    message = str(error.get("msg", "invalid"))
    return f"{location}: {message}"


def load_policy(path: Path, *, today: date | None = None) -> SourcePolicy:
    """Read and validate one policy file."""
    if not path.is_file():
        raise PolicyNotFound(f"no policy at {path}")

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PolicyInvalid(f"{path.name}: not valid YAML: {exc}") from exc

    if not isinstance(raw, dict):
        raise PolicyInvalid(f"{path.name}: expected a mapping at the top level")

    try:
        policy = SourcePolicy.model_validate(raw)
    except ValidationError as exc:
        raise PolicyInvalid(f"{path.name}: {_first_problem(exc)}") from exc

    if policy.source_id != path.stem:
        raise PolicyInvalid(
            f"{path.name}: source_id {policy.source_id!r} does not match the filename"
        )

    ensure_usable(policy, today=today)
    return policy


def ensure_usable(policy: SourcePolicy, *, today: date | None = None) -> None:
    """Raise when the policy forbids a run right now."""
    if not policy.enabled:
        raise PolicyDisabled(f"{policy.source_id}: disabled in policy")

    if policy.robots_verdict is not RobotsVerdict.ALLOW:
        raise PolicyDenied(
            f"{policy.source_id}: robots verdict is {policy.robots_verdict.value}, "
            "so Crease will not fetch it"
        )

    checked = today if today is not None else date.today()
    age = (checked - policy.terms_retrieved_at).days
    if age > MAX_POLICY_AGE_DAYS:
        raise PolicyExpired(
            f"{policy.source_id}: terms reviewed on {policy.terms_retrieved_at.isoformat()}, "
            f"{age} days ago. Review them again before fetching."
        )


def policy_paths(directory: Path) -> list[Path]:
    """Every policy file in a directory, sorted by name."""
    return sorted(directory.glob("*.yaml"))
