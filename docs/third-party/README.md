# 第三方组件

以下说明针对 SnapAsk v0.1.0 至 v0.4.2 使用的第三方组件。各组件的许可文本仅适用于相应组件。

| 组件 | 用途与来源 | 许可文本 |
| --- | --- | --- |
| CPython | [macOS 3.13.9](https://github.com/python/cpython/tree/v3.13.9) 和 [Windows 3.13.14](https://github.com/python/cpython/tree/v3.13.14) 运行环境 | [Python 3.13.9](Python-3.13.9.txt)，Windows 版另附 runtime/LICENSE.txt |
| Qt、PySide6 和 Shiboken 6.12.1 | 桌面界面、窗口、矢量图标、截图和模型网络请求。使用 [Qt](https://download.qt.io/archive/qt/6.12/6.12.1/) 和 [Qt for Python](https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.12.1) 的动态库 | [LGPL v3](LGPL-3.0-only.txt) 与 [GPL v3](GPL-3.0-only.txt) |
| keyring 25.7.0 及依赖 | [系统凭据](https://keyring.readthedocs.io/en/latest/)，通过 jaraco.classes、jaraco.context、jaraco.functools、more-itertools 和 Windows 上的 pywin32-ctypes 提供支持 | [组件许可](keyring-licenses.txt) |
| PyInstaller 6.22.3 | [原生应用构建和启动器](https://github.com/pyinstaller/pyinstaller/tree/v6.22.3) | [PyInstaller 许可及例外条款](PyInstaller.txt) |
| distlib 0.4.5 | [Windows 便携包启动器](https://pypi.org/project/distlib/0.4.5/) | Windows 版另附 runtime/distlib-LICENSE.txt |

开发环境使用的依赖版本和校验值见 [uv.lock](../../uv.lock)。可在独立的 Python 3.13 环境中安装替代版本的 Qt for Python，使用仓库中的源文件和[构建脚本](../../packaging/build.py)重建应用。
