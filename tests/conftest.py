import pytest


@pytest.fixture(autouse=True)
def isolated_plugin_folder(tmp_path, monkeypatch):
    """Offline tests must never use the musician's plugin folder."""
    monkeypatch.setenv("REFLETS_TOKEN_FILE", str(tmp_path / "reflets-token.txt"))
    monkeypatch.delenv("REFLETS_HUM_SAVE", raising=False)
