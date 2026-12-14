"""Content-addressed snapshot storage.

Bodies are gzipped and named by their SHA-256, so an unchanged page costs one
hash and no new file. Compressed bytes use a fixed mtime, which keeps the file
content stable for the same input.
"""

from __future__ import annotations

import gzip
import hashlib
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

SUFFIX = ".gz"
HEX_DIGITS = frozenset("0123456789abcdef")


def digest_of(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


class SnapshotStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    @property
    def root(self) -> Path:
        return self._root

    def path_for(self, digest: str) -> Path:
        if len(digest) != 64 or not set(digest) <= HEX_DIGITS:
            raise ValueError(f"not a sha256 digest: {digest!r}")
        return self._root / digest[:2] / f"{digest}{SUFFIX}"

    def exists(self, digest: str) -> bool:
        return self.path_for(digest).is_file()

    def write(self, body: bytes) -> str:
        """Store the body and return its digest. Writing twice is a no-op."""
        digest = digest_of(body)
        path = self.path_for(digest)
        if path.is_file():
            return digest

        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temp = Path(handle.name)
            with gzip.GzipFile(fileobj=handle, mode="wb", mtime=0) as compressed:
                compressed.write(body)
        try:
            os.replace(temp, path)
        except OSError:
            temp.unlink(missing_ok=True)
            raise
        return digest

    def read(self, digest: str) -> bytes:
        with gzip.open(self.path_for(digest), "rb") as handle:
            return handle.read()

    def size(self, digest: str) -> int:
        return self.path_for(digest).stat().st_size

    def iter_digests(self) -> Iterator[str]:
        for path in sorted(self._root.glob(f"*/*{SUFFIX}")):
            yield path.name.removesuffix(SUFFIX)
