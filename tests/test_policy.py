"""Policy files refuse to run when the terms are unclear or stale."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from crease.net.policy import (
    MAX_POLICY_AGE_DAYS,
    PolicyDenied,
    PolicyDisabled,
    PolicyExpired,
    PolicyInvalid,
    PolicyNotFound,
    load_policy,
    policy_paths,
)

TODAY = date(2026, 12, 14)
REPO = Path(__file__).resolve().parents[1]


def example_doc() -> dict[str, object]:
    return {
        "source_id": "example",
        "display_name": "Example cricket site",
        "enabled": True,
        "kind": "html",
        "base_url": "https://example.org",
        "terms_url": "https://example.org/terms",
        "terms_retrieved_at": TODAY,
        "terms_notes": "Scorecards are public pages.",
        "license": None,
        "attribution": None,
        "robots_verdict": "allow",
        "robots_sha256": None,
        "allow_paths": ["/matches/*"],
        "deny_paths": [],
        "max_requests_per_run": 10,
        "max_requests_per_day": 50,
        "min_delay_ms": 2000,
        "concurrency": 1,
        "max_redirects": 2,
        "max_response_bytes": 2_000_000,
        "user_agent": "crease/0.1 (+https://github.com/Utkarsh736/crease)",
    }


def write_doc(tmp_path: Path, doc: dict[str, object], name: str = "example.yaml") -> Path:
    path = tmp_path / name
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return path


def test_loads_a_valid_policy(tmp_path: Path) -> None:
    policy = load_policy(write_doc(tmp_path, example_doc()), today=TODAY)

    assert policy.source_id == "example"
    assert policy.host == "example.org"
    assert policy.port == 443
    assert policy.is_local is False


def test_missing_file_is_reported_by_path(tmp_path: Path) -> None:
    with pytest.raises(PolicyNotFound, match=r"missing\.yaml"):
        load_policy(tmp_path / "missing.yaml", today=TODAY)


def test_malformed_yaml_names_the_file(tmp_path: Path) -> None:
    path = tmp_path / "example.yaml"
    path.write_text("allow_paths: [unclosed\n", encoding="utf-8")

    with pytest.raises(PolicyInvalid, match=r"example\.yaml"):
        load_policy(path, today=TODAY)


def test_top_level_must_be_a_mapping(tmp_path: Path) -> None:
    path = tmp_path / "example.yaml"
    path.write_text("- just\n- a list\n", encoding="utf-8")

    with pytest.raises(PolicyInvalid, match="mapping"):
        load_policy(path, today=TODAY)


def test_unknown_field_is_rejected(tmp_path: Path) -> None:
    doc = example_doc()
    doc["scrape_everything"] = True

    with pytest.raises(PolicyInvalid, match="scrape_everything"):
        load_policy(write_doc(tmp_path, doc), today=TODAY)


def test_source_id_must_match_the_filename(tmp_path: Path) -> None:
    with pytest.raises(PolicyInvalid, match="does not match the filename"):
        load_policy(write_doc(tmp_path, example_doc(), "other.yaml"), today=TODAY)


def test_unchecked_robots_verdict_denies_the_source(tmp_path: Path) -> None:
    doc = example_doc()
    doc["robots_verdict"] = "unknown"

    with pytest.raises(PolicyDenied, match="unknown"):
        load_policy(write_doc(tmp_path, doc), today=TODAY)


def test_stale_terms_review_refuses_to_run(tmp_path: Path) -> None:
    doc = example_doc()
    old = TODAY - timedelta(days=MAX_POLICY_AGE_DAYS + 20)
    doc["terms_retrieved_at"] = old

    with pytest.raises(PolicyExpired) as caught:
        load_policy(write_doc(tmp_path, doc), today=TODAY)

    message = str(caught.value)
    assert old.isoformat() in message
    assert str(MAX_POLICY_AGE_DAYS + 20) in message


def test_review_exactly_at_the_limit_still_runs(tmp_path: Path) -> None:
    doc = example_doc()
    doc["terms_retrieved_at"] = TODAY - timedelta(days=MAX_POLICY_AGE_DAYS)

    policy = load_policy(write_doc(tmp_path, doc), today=TODAY)

    assert policy.source_id == "example"


def test_disabled_source_is_skipped_not_run(tmp_path: Path) -> None:
    doc = example_doc()
    doc["enabled"] = False

    with pytest.raises(PolicyDisabled, match="disabled"):
        load_policy(write_doc(tmp_path, doc), today=TODAY)


def test_daily_budget_below_run_budget_is_invalid(tmp_path: Path) -> None:
    doc = example_doc()
    doc["max_requests_per_run"] = 60

    with pytest.raises(PolicyInvalid, match="max_requests_per_day"):
        load_policy(write_doc(tmp_path, doc), today=TODAY)


def test_public_source_needs_a_real_delay(tmp_path: Path) -> None:
    doc = example_doc()
    doc["min_delay_ms"] = 10

    with pytest.raises(PolicyInvalid, match="min_delay_ms"):
        load_policy(write_doc(tmp_path, doc), today=TODAY)


def test_public_source_needs_terms_or_a_licence(tmp_path: Path) -> None:
    doc = example_doc()
    doc["terms_url"] = None
    doc["license"] = None

    with pytest.raises(PolicyInvalid, match="terms URL"):
        load_policy(write_doc(tmp_path, doc), today=TODAY)


def test_concurrency_is_pinned_to_one(tmp_path: Path) -> None:
    doc = example_doc()
    doc["concurrency"] = 4

    with pytest.raises(PolicyInvalid, match="concurrency"):
        load_policy(write_doc(tmp_path, doc), today=TODAY)


def test_version_is_stable_for_the_same_content(tmp_path: Path) -> None:
    path = write_doc(tmp_path, example_doc())

    first = load_policy(path, today=TODAY).version()
    second = load_policy(path, today=TODAY).version()

    assert first == second
    assert len(first) == 12


def test_version_moves_when_a_request_limit_changes(tmp_path: Path) -> None:
    first = load_policy(write_doc(tmp_path, example_doc()), today=TODAY).version()

    doc = example_doc()
    doc["max_requests_per_day"] = 51
    second = load_policy(write_doc(tmp_path, doc), today=TODAY).version()

    assert first != second


def test_shipped_policies_load() -> None:
    paths = policy_paths(REPO / "policies")

    assert [path.stem for path in paths] == ["cricsheet", "fixture_site"]

    cricsheet = load_policy(REPO / "policies" / "cricsheet.yaml", today=TODAY)
    assert cricsheet.license == "ODbL-1.0"
    assert cricsheet.attribution is not None
    assert cricsheet.robots_sha256 is not None

    fixture = load_policy(REPO / "policies" / "fixture_site.yaml", today=TODAY)
    assert fixture.is_local is True
    assert fixture.min_delay_ms == 0
