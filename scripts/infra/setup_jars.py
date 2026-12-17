"""Install only reviewed TLA+ releases. Never accept a partial download."""

from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

RELEASES = {
    "tla2tools.jar": ("tlaplus/v1.8.0", "b6cd3c359d6b9f5ee8af6699fb8e0e87606cbbff644954fbe79fd8f4b68da6f7"),
    "CommunityModules-deps.jar": (
        "CommunityModules/202505152026",
        "044e8ecdfbca92d51d7eb4469422c2a7da1fe25dc8ad39c4a90e6622d6da4d99",
    ),
}


def install(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, (release, digest) in RELEASES.items():
        project, tag = release.split("/")
        url = f"https://github.com/tlaplus/{project}/releases/download/{tag}/{name}"
        destination = directory / name
        if destination.exists():
            if hashlib.sha256(destination.read_bytes()).hexdigest() != digest:
                raise SystemExit(f"Unexpected checksum for {destination}. Move it aside and run specular setup again.")
            continue
        with tempfile.TemporaryDirectory(dir=directory) as temp:
            staged = Path(temp) / name
            with urllib.request.urlopen(url, timeout=60) as response, staged.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            if hashlib.sha256(staged.read_bytes()).hexdigest() != digest:
                raise SystemExit(f"Checksum mismatch for {url}. No jar was installed for this download.")
            staged.replace(destination)


if __name__ == "__main__":
    try:
        install(Path(sys.argv[1]))
    except OSError as error:
        raise SystemExit(f"Cannot install TLA+ tools: {error}") from error
