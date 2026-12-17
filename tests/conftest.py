import os, shutil
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Isolated repo root (rules + the demo design incl. its committed out/) so tests never touch the real repo."""
    r = tmp_path / "repo"
    shutil.copytree(os.path.join(ROOT, "rules"), r / "rules")
    shutil.copytree(os.path.join(ROOT, "designs", "ring-01-solitaire"), r / "designs" / "ring-01-solitaire",
                    ignore=shutil.ignore_patterns("gate_last.json", "2026*.json"))
    shutil.copy(os.path.join(ROOT, "AGENTS.md"), r / "AGENTS.md")
    monkeypatch.setenv("JKIT_ROOT", str(r))
    monkeypatch.setenv("JKIT_NO_SERVE", "1")
    monkeypatch.delenv("JKIT_ACTOR", raising=False)
    for k in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.delenv(k, raising=False)  # test servers are on loopback
    return r
