# SnapAsk · 截问

**[v0.2.1 预发布版](https://github.com/Yooz-1999/SnapAsk/releases/tag/v0.2.1)** 支持鼠标框选、固定截图、剪贴板图片导入和悬浮预览。双击选区或点“完成并复制”会把图片放入剪贴板，方便直接粘贴。按 Enter 仅预览。应用只在内存中保留最近一张已确认的图片，不会自动保存或上传。当前版本没有接入模型。

## 下载

| 平台 | v0.2.1 测试包 | 框选截图 |
| --- | --- | --- |
| Apple Silicon Mac（M 系列） | [下载 arm64 版](https://github.com/Yooz-1999/SnapAsk/releases/download/v0.2.1/SnapAsk-macOS-arm64.zip) | ⌘ + Shift + 2 |
| Intel Mac | [下载 x86_64 版](https://github.com/Yooz-1999/SnapAsk/releases/download/v0.2.1/SnapAsk-macOS-x86_64.zip) | ⌘ + Shift + 2 |
| Windows x64 | [下载便携版](https://github.com/Yooz-1999/SnapAsk/releases/download/v0.2.1/SnapAsk-Windows-x64.zip) | Ctrl + Shift + 2 |

[SHA-256 文件校验值](docs/v0.2.1-SHA256SUMS.txt) · [测试结果与已知限制](docs/phase-2.md)

## 快速使用

1. 如果正在使用旧版本，先处理好旧窗口中要保留的图片，再完全退出旧版。两个版本同时运行会争用快捷键。
2. Mac 解压后打开 **SnapAsk 0.2.1.app** 或 **SnapAsk 0.2.1 Intel.app**。确认右上角有“截图设置”。Windows 完整解压便携包，保留旁边的 runtime 文件夹，双击 SnapAsk.exe。
3. 点击主窗口的 **框选截图**，或在任意应用里按 **Mac ⌘ Shift 2 / Windows Ctrl Shift 2**。鼠标当前所在的屏幕会冻结，一次选择一块屏幕。
4. 按住鼠标左键拖动，松开后可以移动选区、拖动边框上的圆点调整大小，或在选区外重新拖动。标注的宽高是实际图片像素。
5. 在选区内双击鼠标左键或点击“完成并复制”，看到“已复制”后即可粘贴。按 Enter 或点击“仅预览”不改变剪贴板。按 Esc 或右键取消，上一张图保持不变。

![在测试网格上框选图片，选区下方有重选、取消、仅预览、另存为和完成并复制按钮](docs/selection.png)

| 操作 | macOS | Windows | 结果 |
| --- | --- | --- | --- |
| 完成并复制 | 选区内双击左键 | 选区内双击左键 | 结束框选并复制图片，保留原分辨率 |
| 仅预览 | Enter | Enter | 只保留最新选区，显示 7 秒悬浮预览，不更改剪贴板 |
| 复制图片 | ⌘ C | Ctrl + C | 在选区或主窗口中主动将原分辨率图片放入系统剪贴板 |
| 另存为 | ⌘ S | Ctrl + S | 打开保存对话框，确认后写入 PNG 文件 |
| 取消框选 | Esc 或右键 | Esc 或右键 | 释放冻结画面，不替换上一张图 |
| 固定截图 | ⌥ 2 | Ctrl + 2 | 以鼠标为中心截取默认 800 × 300 区域，靠近边缘时向屏内平移 |
| 导入剪贴板图片 | ⌘ ⌥ V | Ctrl + Alt + V | 仅在触发时读取图片，主窗口也支持 ⌘ V 或 Ctrl + V |
| 显示或隐藏悬浮窗 | ⌘ ⌥ H | Ctrl + Alt + H | 展示最近一张截图，允许点击下方应用 |

**图片存放位置**　完成或取消框选后会释放整屏画面。下一张确认的截图、导入图片、点击“清除”或退出会替换或释放当前图片。取消保存或保存失败后，截图仍可从主窗口重新保存。清除和退出不影响你已导出的文件或系统剪贴板。

**设置和托盘**　点击“截图设置”可修改固定尺寸、延时、边框颜色和粗细、开启边框跟随鼠标，或调整四组全局快捷键。启用“松开鼠标直接预览”后跳过工具栏，图片仍只保留在内存中。保存设置时仅将这些偏好写入应用配置目录的 `capture.json`。快捷键冲突时保留旧键位。

有托盘时，关闭主窗口会继续在后台运行。Mac 在菜单栏、Windows 在通知区域点击 SnapAsk 图标可打开菜单、复制或另存最近一张图片。选择“退出截问”可完全退出。没有可用托盘时关闭窗口即退出。

**Mac 首次授权**　首次打开或更换版本后，如出现权限提示，点击“允许截屏”，在「系统设置 → 隐私与安全性 → 录屏与系统录音」中找到带版本号的条目，授权并退出重开。只有旧版 SnapAsk 的开关时，可点击列表下方的加号，选择刚打开的新版应用。开发环境和独立应用的权限可能不同。参见 [Apple 权限说明](https://support.apple.com/zh-cn/guide/mac-help/mchld6aa7d23/mac)。

**验证范围**　Mac 测试包为临时签名，未经公证。本次在 Apple Silicon 和 Rosetta 下测试了框选操作，Windows 版已打包并校验，未在原生 Windows 上复测。详情见[第二阶段验收记录](docs/phase-2.md)。后续阶段将增加视觉模型接入和多套模型配置。

## 开发与验证

进入本目录，使用 Python 3.13 和 uv。依赖版本记录在 [uv.lock](uv.lock)。开发环境和打包版请分开运行，避免同时占用全局快捷键。

```sh
uv sync --frozen
uv run --frozen snapask
uv run --frozen pytest -q
uv run --frozen ruff check src tests packaging
uv run --frozen ruff format --check src tests packaging
```

默认测试使用合成图片，不读取真实屏幕。设置 QT_QPA_PLATFORM=offscreen 可额外验证隔离剪贴板和保存对话框。另有三项需要已解锁的真实桌面、允许截屏，并且测试用的组合键未被占用。先退出其他 SnapAsk 实例，运行时屏幕会短暂显示彩色坐标网格。测试只在内存中比对颜色，不写入截图。

macOS 终端运行

```sh
SNAPASK_LIVE=1 uv run --frozen pytest -q -s
```

Windows PowerShell 运行

```powershell
$env:SNAPASK_LIVE = "1"
try { uv run --frozen pytest -q -s } finally { Remove-Item Env:SNAPASK_LIVE }
```

## 构建

在目标系统的原生 Python 环境中运行下列命令。脚本通过 PyInstaller 生成桌面应用和对应的压缩包，输出到对应版本的 dist 子目录。Mac 构建需要系统的 iconutil、codesign 和 ditto。

```sh
uv run --frozen python packaging/build.py
```

如果当前没有 Windows 构建机，可以在开发机上单独组装 Windows x64 测试包。脚本从 Python 官方及 PyPI 获取固定版本的 Windows 文件，核对 SHA-256 后组装，不会执行这些下载件。首次构建需要联网，实际应用离线运行。

```sh
uv run --frozen python packaging/windows_portable.py
```

[第一阶段验收记录](docs/phase-1.md) 区分开发版、独立应用、模拟环境和原生系统的结果。使用的运行库、打包工具和对应许可见[第三方组件说明](docs/third-party/README.md)。
