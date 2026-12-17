"""Resolve checkout paths and the writable parts of an installed CLI."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path


def installed(root: Path) -> bool:
    return root.name == "_runtime" and root.parent.name == "specular_cli"


def data_root(root: Path) -> Path:
    return Path.home() / ".specular" if installed(root) else root


def runtime_root(root: Path) -> Path:
    if not installed(root):
        return root
    from specular.cli import VERSION

    # Tool processes use their own Python. Key by the bundle, not sys.executable.
    key = hashlib.sha256(str(root).encode()).hexdigest()[:16]
    return data_root(root) / "runtime" / f"{VERSION}-{key}"


def _link(source: Path, destination: Path) -> None:
    # Never replace an unrelated file, directory, or symlink during setup.
    try:
        destination.symlink_to(source)
    except FileExistsError:
        if not destination.is_symlink() or destination.readlink() != source:
            raise


def prepare(root: Path) -> Path:
    """Mirror read-only resources alongside writable venvs and Maven output."""
    if not installed(root):
        return root
    target = runtime_root(root)
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in ("scripts", "skills", "src"):
        _link(root / name, target / name)
    for tool in ("cfa", "context_control", "inv_checking_tool", "spec_analyzer", "tlc_tools", "trace_debugger"):
        directory = target / "tools" / tool
        directory.mkdir(parents=True, exist_ok=True)
        for item in (root / "tools" / tool).iterdir():
            if item.name != "__pycache__":
                _link(item, directory / item.name)
    return target


if __name__ == "__main__":
    bundle = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(bundle / "src"))
    try:
        print(runtime_root(bundle) if sys.argv[1:] == ["--path"] else prepare(bundle))
    except FileExistsError as exc:
        sys.exit(
            f"Setup found a conflicting file at {exc.filename2 or exc.filename}. Move it aside and run specular setup again."
        )
    except OSError as exc:
        sys.exit(
            f"Cannot prepare the Specular runtime: {exc}. Check the path and permissions, then run specular setup again."
        )
