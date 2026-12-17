"""Check the local toolchain before setup creates files or downloads tools."""

import re
import shutil
import subprocess
import sys


def require(command: str, package: str) -> None:
    if not shutil.which(command):
        sys.exit(f"Cannot find {command} on PATH. Install {package} and run specular setup again.")


def check_java(command: str) -> str:
    require(command, "JDK 21 or later")
    try:
        version = subprocess.check_output([command, "-version"], stderr=subprocess.STDOUT, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Cannot run {command} -version: {exc}. Check your JDK installation.")
    match = re.search(r'^(?:javac |(?:openjdk|java) version ")(\d+).*', version, re.MULTILINE)
    if match and int(match[1]) >= 21:
        return match[0]
    sys.exit(f"Cannot use {command}. Put JDK 21 or later first on PATH and run specular setup again.")


if __name__ == "__main__":
    try:
        import ensurepip  # noqa: F401
        import venv  # noqa: F401
    except ImportError:
        sys.exit(f"Install venv and ensurepip for {sys.executable}, then run specular setup again.")
    require("git", "Git")
    require("mvn", "Maven")
    print(f"  Java: {check_java('java')}")
    print(f"  Compiler: {check_java('javac')}")
    print("  Git and Maven: found")
