"""Inspect integrations without starting servers or reading credentials into logs."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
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
