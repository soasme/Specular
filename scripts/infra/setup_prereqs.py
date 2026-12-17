"""Optional first-install toolchain check. An existing runtime needs no compiler."""

import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from specular.runtime import ALL, check_java, prerequisites  # noqa: E402

if __name__ == "__main__":
    try:
        prerequisites(ALL)
        check_java("java")
        check_java("javac")
        if not shutil.which("mvn"):
            sys.exit("Install Maven to build the analyzer.")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
