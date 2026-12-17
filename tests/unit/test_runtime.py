"""Runtime policy tests with no network, Java, providers or package installs."""

from __future__ import annotations

import contextlib
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from specular import jars, layout, registrations, runtime
from specular.adapters.utils.run_lock import inherited_run_lock_fds


@pytest.fixture()
def tools(tmp_path: Path) -> runtime.Runtime:
    manager = runtime.Runtime(tmp_path)
    for name in runtime.TOOLS:
        folder = tmp_path / "tools" / name
        folder.mkdir(parents=True)
        (folder / "requirements.txt").write_text("mcp<2")
        (folder / "mcp_server.py").touch()
        python = manager.output(name)
        python.parent.mkdir(parents=True)
        python.symlink_to(sys.executable)
        (folder / ".venv/pyvenv.cfg").touch()
        (folder / f".venv/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages/mcp").mkdir(
            parents=True
        )
    (tmp_path / "tools/cfa/src/main").mkdir(parents=True)
    (tmp_path / "tools/cfa/pom.xml").touch()
    for name in (*jars.RELEASES, "cfa"):
        output = manager.output(name)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"verified")
    return manager


def adopt(tools: runtime.Runtime) -> None:
    with patch.object(tools, "verify") as verify, patch.object(jars, "smoke") as smoke:
        assert not tools.inspect()
        assert verify.call_count == len(runtime.ALL)
        smoke.assert_called_once()
    tools.save()


def test_discover_and_reuse_without_subprocesses(tools: runtime.Runtime) -> None:
    adopt(tools)
    with patch("subprocess.run", side_effect=AssertionError), patch.object(runtime, "VERSION", "1.7"):
        assert not runtime.Runtime(tools.root).inspect()
    (tools.path / "tools/tlc_tools/requirements.txt").write_text("mcp==1.1")
    assert tools.inspect() == {"tlc_tools": "Requirements changed"}
    (tools.path / "tools/cfa/src/main/A.java").touch()
    assert set(tools.inspect()) == {"cfa", "tlc_tools"}


def test_missing_or_damaged_state_is_not_proof_of_readiness(tools: runtime.Runtime) -> None:
    tools.state.parent.mkdir()
    tools.state.write_text("{")
    tools.reload()
    adopt(tools)
    tools.output("trace_debugger").unlink()
    assert set(tools.inspect()) == {"trace_debugger"}
    with patch.object(runtime, "RUNTIME_VERSION", 99):
        assert runtime.Runtime(tools.root).inspect().keys() == runtime.ALL


def test_failed_install_restores_previous_environment(tools: runtime.Runtime) -> None:
    adopt(tools)
    config = tools.path / "tools/tlc_tools/.venv/pyvenv.cfg"
    inode = config.stat().st_ino
    (tools.path / "tools/tlc_tools/requirements.txt").write_text("mcp==1.0")
    with (
        patch.object(runtime, "command", side_effect=ValueError("offline")),
        pytest.raises(ValueError, match="offline"),
    ):
        tools._rebuild("tlc_tools")
    assert config.stat().st_ino == inode
    assert tools.output("tlc_tools").exists()
    assert "tlc_tools" in runtime.Runtime(tools.root).inspect()


def test_read_only_diagnostics(tools: runtime.Runtime, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tools.path))
    with (
        patch.object(runtime, "Runtime", return_value=tools),
        patch.object(runtime, "prerequisites"),
        patch.object(runtime, "check_java"),
        patch.object(tools, "verify"),
        patch.object(jars, "smoke"),
        patch.object(registrations, "diagnose", return_value=True),
    ):
        assert runtime.setup("--check", tools.path) == 3
        tools.output("spec_analyzer").unlink()
        assert runtime.setup("--check", tools.path) == 1
    assert not tools.state.exists()


def test_leases_are_shared_and_inherited(tmp_path: Path) -> None:
    with runtime.lease(tmp_path):
        (fd,) = inherited_run_lock_fds()
        assert os.path.samefile(fd, tmp_path)
        with (
            runtime.lease(tmp_path),
            pytest.raises(ValueError, match="in use"),
            runtime.lease(tmp_path, exclusive=True),
        ):
            pytest.fail("exclusive access during a run")
        assert inherited_run_lock_fds() == (fd,)
    with runtime.lease(tmp_path, exclusive=True), pytest.raises(ValueError, match="in use"), runtime.lease(tmp_path):
        pytest.fail("launch during setup")
    assert not inherited_run_lock_fds()


def test_only_selected_integrations_must_exist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_ALIAS", raising=False)
    project = tmp_path / "project"
    path = registrations.locations(project)["project"]
    target = project / ".claude/skills"
    source = tmp_path / "skills/example"
    source.mkdir(parents=True)
    (source / "SKILL.md").write_text("---\nname: example\n---\n")
    assert not registrations.diagnose(tmp_path, project)
    registrations.remember(tmp_path, path)
    assert registrations.diagnose(tmp_path, project)
    project.mkdir()
    servers = {name: registrations.expected(tmp_path, name) for name in registrations.SERVERS}
    path.write_text(json.dumps({"mcpServers": servers}))
    assert not registrations.diagnose(tmp_path, project)
    registrations.remember(tmp_path, target)
    assert registrations.diagnose(tmp_path, project)
    target.mkdir(parents=True)
    (target / "example").symlink_to(source)
    assert not registrations.diagnose(tmp_path, project)
    path.unlink()
    assert registrations.diagnose(tmp_path, project)
    assert not registrations.diagnose(tmp_path, tmp_path / "different")


def test_java_change_rechecked_before_launch(tools: runtime.Runtime) -> None:
    adopt(tools)
    java = tools.path / "java"
    java.touch()
    with (
        patch("specular.runtime.shutil.which", return_value=str(java)),
        patch.object(runtime, "check_java", side_effect=ValueError("wrong Java")),
    ):
        assert tools.inspect() == {jars.TLC: "wrong Java"}


def test_changed_jar_checked_once_and_reused(tools: runtime.Runtime) -> None:
    adopt(tools)
    tools.output(jars.COMMUNITY).write_bytes(b"new build")
    with patch.object(tools, "verify") as verify, patch.object(jars, "smoke") as smoke:
        assert not tools.inspect()
        assert not tools.inspect()
        verify.assert_called_once_with(jars.COMMUNITY)
        smoke.assert_called_once()


def test_interrupted_update_restores_previous_tools(tools: runtime.Runtime) -> None:
    adopt(tools)
    venv = tools.output("tlc_tools").parents[1]
    backup = venv.parent / ".specular-repair-test"
    backup.mkdir()
    tools.records["tlc_tools"]["pending"] = backup.name
    tools.save()
    venv.rename(backup / "previous")
    venv.mkdir()
    (venv / "partial").touch()
    with patch.object(tools, "verify"), patch.object(jars, "smoke"), patch.object(tools, "_rebuild") as rebuild:
        tools.repair()
        rebuild.assert_not_called()
    assert not (venv / "partial").exists()
    assert not runtime.Runtime(tools.root).inspect()


def test_restoring_identical_tlc_does_not_require_maven(tools: runtime.Runtime) -> None:
    adopt(tools)
    path = tools.output(jars.TLC)
    original = path.read_bytes()
    path.unlink()
    with (
        patch.object(tools, "verify"),
        patch.object(jars, "smoke"),
        patch.object(jars, "install", side_effect=lambda *args, **kwargs: path.write_bytes(original)),
        patch.object(tools, "_rebuild") as rebuild,
    ):
        tools.repair()
        rebuild.assert_not_called()
    assert not runtime.Runtime(tools.root).inspect()
