"""Assemble a Windows x64 test ZIP from hash-pinned Windows distributions.

The optional cross-host builder needs only Python's standard library. It never
runs downloaded programs. A separate native PyInstaller build is in build.py.
"""

import tomllib
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from shutil import copyfileobj
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DOWNLOADS = ROOT / "build" / "downloads"
PYTHON = (
    "https://www.python.org/ftp/python/3.13.14/python-3.13.14-embed-amd64.zip",
    "90b4e5b9898b72d744650524bff92377c367f44bd5fbd09e3148656c080ad907",
)
DISTLIB = (
    "https://files.pythonhosted.org/packages/1d/d5/c1a09b870fda9602ec8fd697dbf9db64c326221326739df18e40dc3c8e25/distlib-0.4.5-py2.py3-none-any.whl",
    "5ecb9de421959c555a9c322614685c4584c5875030047663ae54042ffca80a61",
)


def archive(url, digest):
    path = DOWNLOADS / url.rsplit("/", 1)[1]
    if not path.exists():
        DOWNLOADS.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        with urlopen(url, timeout=120) as src, tmp.open("wb") as dst:
            copyfileobj(src, dst)
        tmp.replace(path)
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Archive hash mismatch: {path}")
    return ZipFile(path)


def wheel(name):
    packages = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))["package"]
    package = next(pkg for pkg in packages if pkg["name"] == name)
    item = next(
        w for w in package["wheels"] if w["url"].endswith(("-win_amd64.whl", "-none-any.whl"))
    )
    return archive(item["url"], item["hash"].removeprefix("sha256:"))


def launcher():
    # distlib's GUI launcher resolves <launcher_dir> even in a path with spaces.
    script = BytesIO()
    with ZipFile(script, "w") as app:
        app.writestr("__main__.py", "from snapask.main import main\nraise SystemExit(main())\n")
    with archive(*DISTLIB) as lib:
        return (
            lib.read("distlib/w64.exe")
            + b"#!<launcher_dir>\\runtime\\pythonw.exe\n"
            + script.getvalue()
        )


def needed(path):
    if ".dist-info/licenses/" in path or path.endswith(".py"):
        return True
    if path.startswith("shiboken6/"):
        return path.endswith((".dll", ".pyd"))
    return path in {
        "PySide6/QtCore.pyd",
        "PySide6/QtGui.pyd",
        "PySide6/QtNetwork.pyd",
        "PySide6/Qt6Network.dll",
        "PySide6/QtSvg.pyd",
        "PySide6/Qt6Svg.dll",
        "PySide6/plugins/tls/qschannelbackend.dll",
        "PySide6/QtWidgets.pyd",
        "PySide6/Qt6Core.dll",
        "PySide6/Qt6Gui.dll",
        "PySide6/Qt6Widgets.dll",
        "PySide6/pyside6.abi3.dll",
        "PySide6/plugins/platforms/qwindows.dll",
        "PySide6/plugins/styles/qmodernwindowsstyle.dll",
    } or path.startswith(("PySide6/msvcp", "PySide6/vcruntime", "PySide6/concrt"))


def main():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    output = ROOT / "dist" / f"v{version}" / "SnapAsk-Windows-x64.zip"
    output.parent.mkdir(exist_ok=True)
    runtime = "SnapAsk/runtime/"
    with ZipFile(output, "w", ZIP_DEFLATED) as dest:
        dest.writestr("SnapAsk/SnapAsk.exe", launcher())
        with archive(*DISTLIB) as lib:
            name = next(f for f in lib.namelist() if f.endswith("licenses/LICENSE.txt"))
            dest.writestr(runtime + "distlib-LICENSE.txt", lib.read(name))
        with archive(*PYTHON) as embedded:
            for member in embedded.namelist():
                dest.writestr(runtime + member, embedded.read(member))
        for package in ("pyside6-essentials", "shiboken6"):
            with wheel(package) as lib:
                for member in lib.namelist():
                    if needed(member):
                        dest.writestr(runtime + member, lib.read(member))
        # Pure Python keyring backend and its Windows runtime dependencies.
        for package in (
            "keyring",
            "jaraco-classes",
            "jaraco-context",
            "jaraco-functools",
            "more-itertools",
            "pywin32-ctypes",
        ):
            with wheel(package) as lib:
                for member in lib.namelist():
                    if not member.endswith("/"):
                        dest.writestr(runtime + member, lib.read(member))
        for source in sorted((ROOT / "src/snapask").rglob("*.py")):
            dest.write(source, runtime + source.relative_to(ROOT / "src").as_posix())
    with ZipFile(output) as package:
        if bad := package.testzip():
            raise ValueError(bad)
        with ZipFile(BytesIO(package.read("SnapAsk/SnapAsk.exe"))) as app:
            assert "__main__.py" in app.namelist()
    print(output)


if __name__ == "__main__":
    main()
