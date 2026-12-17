"""Isolated entry point for checkout and installed setup."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from specular import layout  # noqa: E402
from specular.runtime import ROOT, setup  # noqa: E402

if __name__ == "__main__":
    action = sys.argv[1]
    project = Path(sys.argv[2]) if layout.installed(ROOT) else ROOT
    sys.exit(setup(action, project))
