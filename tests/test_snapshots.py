"""Snapshots are content addressed and written once."""

from __future__ import annotations

from pathlib import Path

import pytest

from crease.storage.snapshots import SnapshotStore, digest_of

HTML = b"<html><body>" + b"<tr><td>V Kohli</td><td>82</td></tr>" * 50 + b"</body></html>"


def test_write_returns_the_digest_and_reads_back(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")

    digest = store.write(HTML)

    assert digest == digest_of(HTML)
    assert store.exists(digest) is True
    assert store.read(digest) == HTML


def test_the_same_body_is_stored_once(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")

    first = store.write(HTML)
    second = store.write(HTML)

    assert first == second
    assert len(list(store.iter_digests())) == 1


def test_different_bodies_get_different_paths(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")

    first = store.write(b"<html>one</html>")
    second = store.write(b"<html>two</html>")

    assert first != second
    assert store.path_for(first) != store.path_for(second)
    assert len(list(store.iter_digests())) == 2


def test_the_path_uses_a_prefix_directory(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")
    digest = store.write(HTML)

    path = store.path_for(digest)

    assert path.parent.name == digest[:2]
    assert path.name == f"{digest}.gz"


def test_storage_is_smaller_than_the_body(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")
    digest = store.write(HTML)

    assert store.size(digest) < len(HTML)


def test_a_bad_digest_is_rejected(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")

    with pytest.raises(ValueError, match="not a sha256 digest"):
        store.path_for("../../etc/passwd")


def test_writing_leaves_no_temp_files(tmp_path: Path) -> None:
    store = SnapshotStore(tmp_path / "snapshots")
    store.write(HTML)

    leftovers = [path for path in (tmp_path / "snapshots").rglob("*") if path.is_file()]
    assert len(leftovers) == 1
