import os
import re
from pathlib import Path

import pytest

from reflets import server


@pytest.mark.parametrize("previous", [None, "", "invalid", "a" * 64])
def test_install_provisions_private_secret_and_preserves_valid_key(tmp_path, monkeypatch, previous):
    monkeypatch.setenv("REFLETS_TOKEN_FILE", str(tmp_path / "reflets-token.txt"))
    secret = tmp_path / "reflets-secret.txt"
    if previous is not None:
        secret.write_text(previous)
    server.install_plugin()
    key = secret.read_text().strip()
    assert re.fullmatch("[0-9a-f]{64}", key)
    if previous == "a" * 64:
        assert key == previous
    if os.name == "posix":
        assert secret.stat().st_mode & 0o077 == 0
    server.install_plugin()
    assert secret.read_text().strip() == key
    source = Path(__file__).parents[1] / "plugin" / "reflets-bridge.qml"
    assert (tmp_path / source.name).read_bytes() == source.read_bytes()
