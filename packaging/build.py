"""Native build: run in the target macOS or Windows Python environment."""

import platform
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from snapask.ui.art import logo


def run(*args):
    subprocess.run(args, check=True)


def app_icon(build: Path):
    if sys.platform == "win32":
        path = build / "SnapAsk.ico"
        if not logo(256).save(str(path)):
            raise RuntimeError("Cannot write ICO")
    else:
        path = build / "SnapAsk.icns"
        folder = build / "SnapAsk.iconset"
        folder.mkdir(exist_ok=True)
        for base in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                suffix = "" if scale == 1 else "@2x"
                image = folder / f"icon_{base}x{base}{suffix}.png"
                if not logo(base * scale).save(str(image)):
                    raise RuntimeError("Cannot write icon")
        run("iconutil", "-c", "icns", folder, "-o", path)
    return path


def main():
    app = QApplication([])
    root = Path(__file__).resolve().parents[1]
    mac = sys.platform == "darwin"
    if not mac and sys.platform != "win32":
        raise SystemExit("Build on macOS or Windows")
    name = ("macOS-" + platform.machine()) if mac else "Windows-" + platform.machine()
    build = root / "build" / name
    dist = root / "dist" / name
    build.mkdir(parents=True, exist_ok=True)
    icon = app_icon(build)
    extra = ["--osx-bundle-identifier", "app.snapask.desktop"] if mac else []
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--onedir",
        "--distpath",
        dist,
        "--workpath",
        build,
        "--specpath",
        build,
        "--name",
        "SnapAsk",
        "--paths",
        root / "src",
        "--icon",
        icon,
        *extra,
        root / "src/snapask/main.py",
    )
    output = root / "dist" / ("SnapAsk-" + name)
    if mac:
        bundle = dist / "SnapAsk.app"
        run("codesign", "--verify", "--deep", "--strict", bundle)
        run("ditto", "-c", "-k", "--keepParent", bundle, output.with_suffix(".zip"))
    else:
        shutil.make_archive(str(output), "zip", dist, "SnapAsk")
    app.quit()


if __name__ == "__main__":
    main()
