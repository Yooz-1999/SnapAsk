"""Native build: run in the target macOS or Windows Python environment."""

import platform
import plistlib
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from PySide6.QtWidgets import QApplication

from snapask.ui.art import logo


def run(*args):
    subprocess.run(args, check=True)


def mac_label(version: str, arch: str) -> str:
    return f"SnapAsk {version}" + (" Intel" if arch == "x86_64" else "")


def finalize_local_mac_bundle(bundle: Path, version: str, arch: str):
    """Keep coexisting ad-hoc test builds distinct in Launch Services and privacy settings."""
    plist = bundle / "Contents" / "Info.plist"
    info = plistlib.loads(plist.read_bytes())
    identifier = f"app.snapask.desktop.local.v{version.replace('.', '-')}.{arch.replace('_', '-')}"
    label = mac_label(version, arch)
    info.update(
        CFBundleIdentifier=identifier,
        CFBundleDisplayName=label,
        CFBundleName=label,
        CFBundleShortVersionString=version,
        CFBundleVersion=version,
    )
    plist.write_bytes(plistlib.dumps(info))
    run("codesign", "--force", "--sign", "-", "--identifier", identifier, bundle)
    run("codesign", "--verify", "--deep", "--strict", bundle)
    # Refresh the metadata macOS previously indexed under the same .app path.
    bundle.touch()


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
    version = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    release = root / "dist" / f"v{version}"
    dist = release / name
    product = mac_label(version, platform.machine()) if mac else "SnapAsk"
    build.mkdir(parents=True, exist_ok=True)
    icon = app_icon(build)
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
        product,
        "--paths",
        root / "src",
        "--icon",
        icon,
        root / "src/snapask/main.py",
    )
    output = release / ("SnapAsk-" + name)
    if mac:
        bundle = dist / f"{product}.app"
        finalize_local_mac_bundle(bundle, version, platform.machine())
        run("ditto", "-c", "-k", "--keepParent", bundle, output.with_suffix(".zip"))
    else:
        shutil.make_archive(str(output), "zip", dist, "SnapAsk")
    app.quit()


if __name__ == "__main__":
    main()
