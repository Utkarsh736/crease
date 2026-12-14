"""The gate lets allowed paths through and blocks everything else."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from crease.net.gate import PolicyGate, PolicyViolation
from crease.net.policy import load_policy

TODAY = date(2026, 12, 14)
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def fixture_gate() -> PolicyGate:
    return PolicyGate(load_policy(REPO / "policies" / "fixture_site.yaml", today=TODAY))


@pytest.fixture
def public_gate() -> PolicyGate:
    return PolicyGate(load_policy(REPO / "policies" / "cricsheet.yaml", today=TODAY))


def test_allowed_path_passes(fixture_gate: PolicyGate) -> None:
    url = "http://127.0.0.1:8765/matches/2024-01-07-ind-vs-aus.html"

    assert fixture_gate.check(url) == url


def test_root_index_passes(fixture_gate: PolicyGate) -> None:
    assert fixture_gate.check("http://127.0.0.1:8765/index.html")


def test_path_outside_the_allowlist_is_blocked(fixture_gate: PolicyGate) -> None:
    with pytest.raises(PolicyViolation, match="allow_paths"):
        fixture_gate.check("http://127.0.0.1:8765/secrets.html")


def test_deny_rule_beats_an_allow_rule(public_gate: PolicyGate) -> None:
    with pytest.raises(PolicyViolation, match="deny rule"):
        public_gate.check("https://cricsheet.org/data/all_json.zip")


def test_other_hosts_are_blocked(public_gate: PolicyGate) -> None:
    with pytest.raises(PolicyViolation, match="not the policy host"):
        public_gate.check("https://example.org/downloads/t20s_json.zip")


def test_scheme_downgrade_is_blocked(public_gate: PolicyGate) -> None:
    with pytest.raises(PolicyViolation, match="scheme"):
        public_gate.check("http://cricsheet.org/downloads/t20s_json.zip")


def test_other_port_is_blocked(fixture_gate: PolicyGate) -> None:
    with pytest.raises(PolicyViolation, match="port"):
        fixture_gate.check("http://127.0.0.1:9999/matches/a.html")


def test_credentials_in_a_url_are_blocked(fixture_gate: PolicyGate) -> None:
    with pytest.raises(PolicyViolation, match="credentials"):
        fixture_gate.check("http://user:pass@127.0.0.1:8765/matches/a.html")


def test_redirect_target_gets_the_same_checks(fixture_gate: PolicyGate) -> None:
    fixture_gate.check("http://127.0.0.1:8765/matches/a.html")

    with pytest.raises(PolicyViolation):
        fixture_gate.check("http://127.0.0.1:8765/admin/dump.html")


def test_archive_download_passes_for_cricsheet(public_gate: PolicyGate) -> None:
    assert public_gate.check("https://cricsheet.org/downloads/t20s_json.zip")
