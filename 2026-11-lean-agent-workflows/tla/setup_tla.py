"""Idempotent helper to ensure tla2tools.jar v1.7.4 is cached and verified."""

from __future__ import annotations

import hashlib
import tempfile
import urllib.request
from pathlib import Path

TLA_TOOLS_URL = (
    "https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar"
)
TLA_TOOLS_SHA256 = (
    "936A262061C914694DFD669A543BE24573C45D5AA0FF20A8B96B23D01E050E88"
)


def compute_sha256(path: Path) -> str:
    """Return the uppercase hexadecimal SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def ensure_tla_jar(cache_dir: Path | None = None) -> Path:
    """Ensure tla2tools.jar exists in the cache directory with the expected SHA-256."""
    resolved_cache = cache_dir or (Path(__file__).resolve().parent / ".cache")
    resolved_cache.mkdir(parents=True, exist_ok=True)
    jar_path = resolved_cache / "tla2tools.jar"

    if jar_path.is_file():
        actual = compute_sha256(jar_path)
        if actual == TLA_TOOLS_SHA256:
            return jar_path
        jar_path.unlink()

    with tempfile.NamedTemporaryFile(
        dir=resolved_cache, prefix="tla2tools.", suffix=".tmp", delete=False
    ) as tmp_file:
        tmp_path = Path(tmp_file.name)

    try:
        urllib.request.urlretrieve(TLA_TOOLS_URL, tmp_path)
        actual = compute_sha256(tmp_path)
        if actual != TLA_TOOLS_SHA256:
            raise RuntimeError(
                f"SHA-256 mismatch for downloaded tla2tools.jar: "
                f"expected {TLA_TOOLS_SHA256}, got {actual}"
            )
        tmp_path.replace(jar_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    return jar_path


if __name__ == "__main__":
    path = ensure_tla_jar()
    print(f"tla2tools.jar ready: {path} (SHA-256 {TLA_TOOLS_SHA256})")
