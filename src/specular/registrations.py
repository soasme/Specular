"""Inspect integrations without starting servers or reading credentials into logs."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from specular import layout, skill_install

SERVERS = {
    "tracedebugger": "trace_debugger",
    "spec_analyzer": "spec_analyzer",
    "inv_checking_tool": "inv_checking_tool",
}


def receipt(root: Path, path: Path) -> Path:
    """Record a selected integration without storing profiles or project paths."""
    key = hashlib.sha256(os.fsencode(path.absolute())).hexdigest()
    return layout.state_dir(root) / "integrations" / key


def remember(root: Path, path: Path) -> None:
    marker = receipt(root, path)
    if marker.parent.is_symlink() or marker.parent.parent.is_symlink():
        raise ValueError("Unsafe integration metadata directory")
    marker.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        marker.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        if marker.is_symlink() or not marker.is_file():
            raise ValueError(f"Invalid integration receipt: {marker}") from None


def skill_locations(project: Path) -> set[Path]:
    home = Path.home()
    return {
        home / ("." + (os.environ.get("CLAUDE_ALIAS") or "claude")) / "skills",
        home / ".agents/skills",
        home / ".cursor/skills",
        home / ".kiro/skills",
        home / ".gemini/config/skills",
        Path(os.getenv("XDG_CONFIG_HOME") or home / ".config") / "opencode/skills",
        Path(os.getenv("PI_CODING_AGENT_DIR") or home / ".pi/agent") / "skills",
        project / ".claude/skills",
        project / ".agents/skills",
        project / ".github/skills",
    }


def locations(project: Path) -> dict[str, Path]:
    home = Path.home()
    claude = home / ("." + (os.environ.get("CLAUDE_ALIAS") or "claude"))
    claude_file = claude / ".claude.json"
    if not claude_file.exists() and claude == home / ".claude" and (home / ".claude.json").exists():
        claude_file = home / ".claude.json"
    return {
        "claude": claude_file,
        "project": project / ".mcp.json",
        "codex": Path(os.getenv("CODEX_HOME") or home / ".codex") / "config.toml",
        "copilot": Path(os.getenv("COPILOT_HOME") or home / ".copilot") / "mcp-config.json",
        "cursor": home / ".cursor/mcp.json",
        "kiro": home / ".kiro/settings/mcp.json",
        "agy": home / ".gemini/config/mcp_config.json",
    }


def parse(path: Path, raw: bytes) -> dict[str, Any]:
    if path.suffix == ".toml":
        for parser in ("tomllib", "tomli", "pip._vendor.tomli"):
            try:
                data = importlib.import_module(parser).loads(raw.decode())
                break
            except ImportError:
                continue
        else:
            raise ValueError("No TOML reader available")
    else:
        data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Unexpected configuration format")
    return data


def read(path: Path) -> tuple[bytes, dict[str, Any], dict[str, Any]]:
    if path.is_symlink():
        raise ValueError("Configuration is a symbolic link")
    if not path.exists():
        return b"", {}, {}
    if not path.is_file():
        raise ValueError("Configuration is not a regular file")
    raw = path.read_bytes()
    data = parse(path, raw)
    servers = data.get("mcp_servers" if path.suffix == ".toml" else "mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError("Invalid server list")
    return raw, data, servers


def expected(root: Path, name: str) -> dict[str, Any]:
    tool = root / "tools" / SERVERS[name]
    return {
        "command": str(tool / ".venv/bin/python"),
        "args": [str(tool / "mcp_server.py")],
        "env": {"SPECULAR_ROOT": str(root)},
    }


def matches(entry: object, root: Path, name: str) -> bool:
    if not isinstance(entry, dict) or entry.get("type") not in (None, "stdio", "local"):
        return False
    env = entry.get("env")
    wanted = expected(root, name)
    return (
        entry.get("command") == wanted["command"]
        and entry.get("args") == wanted["args"]
        and isinstance(env, dict)
        and env.get("SPECULAR_ROOT") == str(root)
    )


def replace(path: Path, original: bytes, replacement: bytes) -> None:
    if path.is_symlink() or path.read_bytes() != original:
        raise ValueError("Configuration changed during setup")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            output.write(replacement)
            output.flush()
            os.fchmod(output.fileno(), path.stat().st_mode & 0o777)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def reuse(root: Path, project: Path, agent: str, name: str) -> int:
    """0: use the native add command, 10: already handled, 3: preserve a conflict."""
    path = locations(project)[agent]
    current = layout.runtime_root(root)
    raw, data, servers = read(path)
    if name not in servers:
        return 0
    entry = servers[name]
    if matches(entry, current, name):
        print(f"{agent}: {name} is already configured.")
        return 10
    old = next((p for p in layout.previous_runtimes(root) if matches(entry, p, name)), None)
    if old is None:
        raise ValueError(f"{path} has a different '{name}' entry. Resolve the conflict manually.")
    print(f"{agent}: {name} uses {old}.\nNew location: {current}")
    if not (sys.stdin.isatty() and sys.stdout.isatty()) or input("Update this server? [y/N] ").lower().strip() not in {
        "y",
        "yes",
    }:
        raise ValueError("The server was not changed. Run 'specular setup' interactively to update it.")
    wanted = expected(current, name)
    entry["command"] = wanted["command"]
    entry["args"] = wanted["args"]
    entry["env"]["SPECULAR_ROOT"] = str(current)
    if path.suffix == ".toml":
        # Preserve comments, formatting and all unrelated entries. Reject any
        # TOML syntax that cannot be edited and round-tripped unambiguously.
        lines = raw.decode().splitlines(keepends=True)
        active = False
        for index, line in enumerate(lines):
            if line.lstrip().startswith("["):
                active = line.strip() in {f"[mcp_servers.{name}]", f"[mcp_servers.{name}.env]"}
            elif active and line.partition("=")[0].strip() in {"command", "args", "SPECULAR_ROOT"}:
                lines[index] = line.replace(str(old), str(current))
        replacement = "".join(lines).encode()
    else:
        replacement = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()
    if parse(path, replacement) != data:
        raise ValueError(f"Cannot safely update {path}. Update the entry manually.")
    replace(path, raw, replacement)
    try:
        if not matches(read(path)[2].get(name), current, name):
            raise ValueError("Registration verification failed")
    except BaseException:
        replace(path, replacement, raw)
        raise
    print(f"Updated {agent}: {name}.")
    return 10


def diagnose(root: Path, project: Path) -> bool:
    broken = False
    current = layout.runtime_root(root)
    old = layout.previous_runtimes(root)
    for target in sorted(skill_locations(project)):
        if receipt(root, target).is_file():
            for skill in skill_install.discover_skills(root / "skills"):
                link = target / skill.name
                if not link.is_dir() or link.resolve() != skill.path:
                    print(f"Check the skill link at {link}. Run 'specular setup' for this agent.")
                    broken = True
    for agent, path in locations(project).items():
        try:
            servers = read(path)[2]
        except (OSError, ValueError):
            print(f"{agent}: cannot inspect {path}. No changes made.")
            continue
        if receipt(root, path).is_file():
            for name in sorted(SERVERS.keys() - servers.keys()):
                print(f"{agent}: {name} is missing. Run 'specular setup' to register it.")
                broken = True
        for name in sorted(SERVERS.keys() & servers.keys()):
            entry = servers[name]
            if matches(entry, current, name):
                print(f"{agent}: {name} configured")
            elif any(matches(entry, p, name) for p in old):
                print(f"{agent}: {name} uses an old runtime. Run 'specular setup' to update it.")
                broken = True
            else:
                print(f"{agent}: {name} uses a different configuration. Check {path}.")
    return broken
