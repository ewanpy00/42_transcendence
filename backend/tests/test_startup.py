import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _import_app(secret_key: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", "import app.main"],
        check=False,
        cwd=BACKEND,
        env={"SECRET_KEY": secret_key, "PATH": ""},
        capture_output=True,
        text=True,
    )


def test_app_refuses_to_start_without_secret_key():
    result = _import_app("")
    assert result.returncode != 0
    assert "SECRET_KEY" in result.stderr


def test_app_starts_with_secret_key():
    assert _import_app("x" * 32).returncode == 0
