"""The CLI answers before the pipeline exists, and reports policy state."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml

from crease import __version__
from crease.cli import main

REPO = Path(__file__).resolve().parents[1]


def test_version_flag_reports_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_no_arguments_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "cricket data sources" in capsys.readouterr().out


def test_doctor_reports_the_shipped_sources(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["doctor", "--policy-dir", str(REPO / "policies")])

    output = capsys.readouterr().out
    assert code == 0
    assert "cricsheet" in output
    assert "fixture_site" in output
    assert output.count("ready") == 2


def test_doctor_refuses_a_stale_policy(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = _local_policy_doc()
    doc["terms_retrieved_at"] = date(2020, 1, 1)
    (tmp_path / "example.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")

    code = main(["doctor", "--policy-dir", str(tmp_path), "--today", "2026-12-14"])

    output = capsys.readouterr().out
    assert code == 1
    assert "refused" in output
    assert "Review them again" in output


def test_doctor_skips_a_disabled_source(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = _local_policy_doc()
    doc["enabled"] = False
    (tmp_path / "example.yaml").write_text(yaml.safe_dump(doc), encoding="utf-8")

    code = main(["doctor", "--policy-dir", str(tmp_path)])

    output = capsys.readouterr().out
    assert code == 0
    assert "skipped" in output


def test_doctor_reports_a_missing_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["doctor", "--policy-dir", str(tmp_path / "nowhere")])

    assert code == 1
    assert "no policy directory" in capsys.readouterr().out


def test_doctor_reports_an_empty_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["doctor", "--policy-dir", str(tmp_path)])

    assert code == 1
    assert "no policies" in capsys.readouterr().out


def _local_policy_doc() -> dict[str, object]:
    return {
        "source_id": "example",
        "display_name": "Example fixture",
        "enabled": True,
        "kind": "html",
        "base_url": "http://127.0.0.1:8765",
        "terms_url": None,
        "terms_retrieved_at": date(2026, 12, 14),
        "terms_notes": "Served from localhost, no third party.",
        "license": None,
        "attribution": None,
        "robots_verdict": "allow",
        "robots_sha256": None,
        "allow_paths": ["/index.html"],
        "deny_paths": [],
        "max_requests_per_run": 5,
        "max_requests_per_day": 20,
        "min_delay_ms": 0,
        "concurrency": 1,
        "max_redirects": 1,
        "max_response_bytes": 100000,
        "user_agent": "crease/0.1 (+https://github.com/Utkarsh736/crease)",
    }
