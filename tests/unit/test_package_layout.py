"""Installed state belongs to the user. Checkout behavior must not change."""

from __future__ import annotations

import hashlib
import io
import runpy
from pathlib import Path
from unittest.mock import patch

import pytest

from specular import layout

ROOT = Path(__file__).resolve().parents[2]


def test_layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    assert layout.data_root(ROOT) == layout.runtime_root(ROOT) == layout.prepare(ROOT) == ROOT
    bundle = tmp_path / "one/specular_cli/_runtime"
    other = tmp_path / "two/specular_cli/_runtime"
    assert layout.data_root(bundle) == layout.data_root(other) == tmp_path / ".specular"
    assert layout.runtime_root(bundle) != layout.runtime_root(other)
    assert not layout.data_root(bundle).exists()
    for name in ("scripts", "skills", "src"):
        (bundle / name).mkdir(parents=True)
    for tool in ("cfa", "context_control", "inv_checking_tool", "spec_analyzer", "tlc_tools", "trace_debugger"):
        (bundle / "tools" / tool).mkdir(parents=True)
    (bundle / "tools/cfa/pom.xml").touch()
    runtime = layout.prepare(bundle)
    assert layout.prepare(bundle) == runtime
    assert (runtime / "tools/cfa/pom.xml").resolve() == bundle / "tools/cfa/pom.xml"
    (runtime / "tools/cfa/target").mkdir()
    assert not (bundle / "tools/cfa/target").exists()
    (runtime / "skills").unlink()
    (runtime / "skills").write_text("unrelated")
    with pytest.raises(FileExistsError):
        layout.prepare(bundle)
    assert (runtime / "skills").read_text() == "unrelated"


def test_verified_download(tmp_path: Path) -> None:
    jars = runpy.run_path(str(ROOT / "scripts/infra/setup_jars.py"))
    jars["RELEASES"].clear()
    jars["RELEASES"]["example.jar"] = ("example/tag", hashlib.sha256(b"valid").hexdigest())
    destination = tmp_path / "example.jar"
    with patch("urllib.request.urlopen", side_effect=[io.BytesIO(b"bad"), io.BytesIO(b"valid")]) as fetch:
        with pytest.raises(SystemExit, match="Checksum mismatch"):
            jars["install"](tmp_path)
        assert not list(tmp_path.iterdir())
        jars["install"](tmp_path)
        jars["install"](tmp_path)
        assert destination.read_bytes() == b"valid"
        destination.write_bytes(b"modified")
        with pytest.raises(SystemExit, match="Unexpected checksum"):
            jars["install"](tmp_path)
        assert destination.read_bytes() == b"modified"
        assert fetch.call_count == 2
