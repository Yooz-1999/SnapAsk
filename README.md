# SnapAsk · 截问

用快捷键截取鼠标周围的画面，在当前屏幕左下角预览。预览窗不抢焦点，鼠标可以直接点击下方应用。

**[v0.1.0 预发布版](https://github.com/Yooz-1999/SnapAsk/releases/tag/v0.1.0)** 只在按快捷键或点按钮后取图。最近一张选区保存在内存中，不写入截图文件，不访问模型服务。

## 直接使用

| 电脑 | 打开方式 |
| --- | --- |
| Apple Silicon Mac（M 系列） | 解压 [Apple Silicon 测试包](https://github.com/Yooz-1999/SnapAsk/releases/download/v0.1.0/SnapAsk-macOS-arm64.zip)，打开 SnapAsk.app |
| Intel Mac | 解压 [Intel 测试包](https://github.com/Yooz-1999/SnapAsk/releases/download/v0.1.0/SnapAsk-macOS-x86_64.zip)，打开 SnapAsk.app |
| Windows x64 | **完整解压** [Windows 便携包](https://github.com/Yooz-1999/SnapAsk/releases/download/v0.1.0/SnapAsk-Windows-x64.zip)，保留同目录的 runtime 文件夹，双击 SnapAsk.exe |

Mac 版使用本地临时签名，未做开发者证书签名和公证。Intel 包在 Rosetta 下验证。Windows 包未签名，仅在 Wine 兼容环境做过启动与窗口流程测试。可在[测试记录](docs/phase-1-evidence.txt)末尾核对 ZIP 的 SHA-256 校验值。

### Mac 首次授权

1. 打开准备长期使用的那一份 SnapAsk.app。首次打开显示“需要屏幕录制权限”时，点击右下角“允许截屏”。
2. 按 macOS 提示为 SnapAsk 授权。需要手动设置时，进入「系统设置 → 隐私与安全性 → 屏幕与系统音频录制」，找到 SnapAsk 或截问。不同系统版本的名称可能略有差别，见 [Apple 权限说明](https://support.apple.com/zh-cn/guide/mac-help/mchld6aa7d23/mac)。
3. 完全退出后重新打开。开发终端的授权与独立应用的授权可能不同。重新构建或移动应用后，系统可能要求再次确认。

![Mac 上尚未授权时的独立应用](docs/preview.png)

### 截取一块屏幕

在其他应用里把鼠标移到想截的内容上，按下组合键。蓝框出现约 0.45 秒，隐藏后再等 0.1 秒取图。靠近边缘时选区向屏内平移，不越过当前屏幕。在两倍缩放屏幕上，800 × 300 的逻辑选区会得到 1600 × 600 像素的图片。

| 操作 | macOS | Windows |
| --- | --- | --- |
| 截取鼠标周围 800 × 300 的区域 | Option + 2 | Ctrl + 2 |
| 显示或隐藏最近截图的悬浮窗 | Command + Option + H | Ctrl + Alt + H |

- **不用快捷键**　点“3 秒后截图”。主窗口会最小化，3 秒内把鼠标移到目标位置。取图后主窗口恢复。
- **查看结果**　悬浮窗显示在截图所在屏幕的左下角，点击可以穿透到下方应用。7 秒后自动隐藏。恢复主窗口可查看最近一张图、显示或隐藏悬浮窗，也可以点击“清除”。
- **后台使用**　第一阶段请最小化窗口。按快捷键时如果主窗口挡住选区，程序也会将它最小化。关闭主窗口会退出并释放快捷键，常驻托盘安排在第二阶段。
- **常见问题**　组合键被占用时可以用延时按钮。如果两个程序同时读取屏幕时取图失败，先确认权限，再错开读屏操作手动重试。没有成功取图时不会自动改截另一块屏幕。

## 后续开发计划

1. 自由框选、剪贴板识图、自定义快捷键和系统托盘。
2. 接入用户指定的视觉模型，逐段显示答案，支持停止生成。
3. 增加多套服务配置、模型切换、自定义提示词和系统凭据管理。

以上功能尚未包含在 v0.1.0 中。

## 开发与验证

进入本目录，使用 Python 3.13 和 uv。依赖版本记录在 [uv.lock](uv.lock)。开发环境和打包版请分开运行，避免同时占用全局快捷键。

```sh
uv sync --frozen
uv run --frozen snapask
uv run --frozen pytest -q
uv run --frozen ruff check src tests packaging
uv run --frozen ruff format --check src tests packaging
```

默认测试使用合成图片，不读取真实屏幕。另有两项需要已解锁的真实桌面、允许截屏，并且两组快捷键未被占用。先退出其他 SnapAsk 实例，运行时屏幕会短暂显示彩色坐标网格。测试只在内存中比对颜色，不写入截图。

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

在目标系统的原生 Python 环境中运行下列命令。脚本通过 PyInstaller 生成桌面应用和对应的压缩包，输出到 dist 目录。Mac 构建需要系统的 iconutil、codesign 和 ditto。

```sh
uv run --frozen python packaging/build.py
```

如果当前没有 Windows 构建机，可以在开发机上单独组装 Windows x64 测试包。脚本从 Python 官方及 PyPI 获取固定版本的 Windows 文件，核对 SHA-256 后组装，不会执行这些下载件。首次构建需要联网，实际应用离线运行。

```sh
uv run --frozen python packaging/windows_portable.py
```

[第一阶段验收记录](docs/phase-1.md) 区分开发版、独立应用、模拟环境和原生系统的结果。使用的运行库、打包工具和对应许可见[第三方组件说明](docs/third-party/README.md)。
