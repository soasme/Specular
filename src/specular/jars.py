"""Validate the TLA+ tool pair together, before replacing either file."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
import zlib
from pathlib import Path

TLC = "tla2tools.jar"
COMMUNITY = "CommunityModules-deps.jar"
RELEASES = {TLC: "tlaplus/v1.8.0", COMMUNITY: "CommunityModules/202505152026"}
CONTENTS = {
    TLC: {"tlc2/TLC.class", "tla2sany/SANY.class"},
    COMMUNITY: {"tlc2/overrides/TLCOverrides.class", "SequencesExt.tla"},
}
CFA = "tools/cfa/target/tlaplus-parser-1.0-SNAPSHOT-jar-with-dependencies.jar"
TINY = "---- MODULE Tiny ----\nVARIABLE x\nInit == x = FALSE\nNext == x' = ~x\n====\n"


def valid(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as jar:
            return CONTENTS[path.name].issubset(jar.namelist()) and jar.testzip() is None
    except (OSError, zipfile.BadZipFile, EOFError, RuntimeError, zlib.error):
        return False


def smoke(files: dict[str, Path], *, cfa: Path | None = None) -> None:
    with tempfile.TemporaryDirectory(prefix="specular-check-") as temp:
        work = Path(temp)
        model = TINY
        if cfa:
            args = ["CFG.SANYTransformerCli", "Tiny.tla", "Result.tla"]
            classpath = [cfa, files[TLC]]
        else:
            model = model.replace("VARIABLE", "EXTENDS SequencesExt\nVARIABLE")
            (work / "Tiny.cfg").write_text("INIT Init\nNEXT Next\n")
            args = ["tlc2.TLC", "-workers", "1", "-config", "Tiny.cfg", "Tiny.tla"]
            classpath = [files[TLC], files[COMMUNITY]]
        (work / "Tiny.tla").write_text(model)
        cp = os.pathsep.join(str(p.absolute()) for p in classpath)
        result = subprocess.run(
            ["java", "-Xmx256m", "-cp", cp, *args],
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=30,
            text=True,
            errors="replace",
        )
        ok = (work / "Result.tla").is_file() if cfa else "2 distinct states" in result.stdout
        if result.returncode or not ok:
            raise ValueError(f"{args[0]} verification failed: {result.stdout[-700:]}")


def install(directory: Path, *, previous: list[Path] | None = None, refresh: set[str] | None = None) -> None:
    if directory.is_symlink():
        raise ValueError(f"Refusing to change a linked tool directory: {directory}")
    directory.mkdir(parents=True, exist_ok=True)
    refresh = refresh or set()
    with tempfile.TemporaryDirectory(dir=directory) as raw:
        files = {}
        for name, release in RELEASES.items():
            destination = directory / name
            if name not in refresh and valid(destination):
                files[name] = destination
                continue
            if destination.is_symlink() or (destination.exists() and not destination.is_file()):
                raise ValueError(f"Refusing to replace {destination}")
            staged = Path(raw) / name
            candidates = [] if name in refresh else previous or []
            for old in candidates:
                candidate = old / "lib" / name
                if not candidate.is_symlink() and valid(candidate):
                    shutil.copyfile(candidate, staged)
                    break
            else:
                repo, tag = release.split("/")
                url = f"https://github.com/tlaplus/{repo}/releases/download/{tag}/{name}"
                print(f"Downloading {name} from {url}", flush=True)
                with urllib.request.urlopen(url, timeout=45) as response, staged.open("wb") as output:
                    if not response.geturl().startswith("https://"):
                        raise ValueError("The download did not use HTTPS.")
                    shutil.copyfileobj(response, output)
            if not valid(staged):
                raise ValueError(f"Invalid JAR: {name}. The original file was not changed.")
            files[name] = staged
        smoke(files)
        for name, path in files.items():
            if path.parent != directory:
                path.replace(directory / name)
