# SnapAsk · 截问

**v0.4.2 首次使用默认选择极简回答。** 点按取景框开始截图，点按已截取的图片切换悬浮预览。可以选择官方服务、第三方平台或自定义 API，从托盘切换模型。框选、固定截图和剪贴板图片都可使用。普通截图留在内存中，双击选区复制，Enter 仅预览。只有主动点「AI 识别」或「重新识别」才把当前图片和提示词发给你配置的服务。

[回答模式与实测记录](docs/answer-modes/README.md) · [界面](docs/ui/README.md) · [模型设置](docs/model-settings.md) · [v0.4.2 校验值](docs/v0.4.2-SHA256SUMS.txt) · [上一版识图记录](docs/phase-3.md)

## 下载 v0.4.2

[GitHub 预发布页面](https://github.com/Yooz-1999/SnapAsk/releases/tag/v0.4.2) · [旧版 v0.2.1](https://github.com/Yooz-1999/SnapAsk/releases/tag/v0.2.1)

| 平台 | v0.4.2 测试包 | 框选截图 |
| --- | --- | --- |
| Apple Silicon Mac（M 系列） | [下载 arm64 版](https://github.com/Yooz-1999/SnapAsk/releases/download/v0.4.2/SnapAsk-macOS-arm64.zip) | ⌘ + Shift + 2 |
| Intel Mac | [下载 x86_64 版](https://github.com/Yooz-1999/SnapAsk/releases/download/v0.4.2/SnapAsk-macOS-x86_64.zip) | ⌘ + Shift + 2 |
| Windows x64 | [下载便携版](https://github.com/Yooz-1999/SnapAsk/releases/download/v0.4.2/SnapAsk-Windows-x64.zip) | Ctrl + Shift + 2 |

Mac 版为临时签名，未经公证，升级后可能需要重新授权截屏。Windows 版已在 Wine 中验证，仍待原生 Windows 实机测试。使用 AI 识别需自行配置支持图片输入的模型。

![主窗口与回答模式](docs/answer-modes/dark-main.png)

## 选择回答模式

主窗口左上角或托盘菜单可切换极简回答、简短解析、详细解题、截图翻译、提取文字、代码分析，也能选择自定义提示词。重启后恢复上次选择。只想临时换一次，可在框选工具栏里选模式，然后点击「AI 识别」。

打开「提示词设置」可以修改、恢复内置模板或管理自定义提示词。点「保存并使用」生效。切换模式不会发起模型请求。[查看操作说明和实际回答](docs/answer-modes/README.md)

## 配置并试用 AI 识别

1. 完全退出旧版后打开 v0.4.2。进入「模型设置」。如果已有旧配置，点击「我的配置」旁的「添加」可看到三个入口。
2. 「官方服务」可选 DeepSeek、OpenAI、Anthropic、Google 和 Kimi。「第三方平台」可选硅基流动和 OpenRouter。用自己的中转站或本机服务时选「自定义 API」，填写地址并选择服务支持的协议。安装包不含账号、模型和额度。
3. 填写 API Key，选择模型或点「获取可用模型」搜索并勾选。可手填模型 ID。「测试连接」只发文字，「测试看图」使用随机生成的数字图，两种测试都可能消耗额度。点「保存并使用」生效。默认不保存密钥到磁盘，勾选「用系统凭据记住密钥」后由系统保存。
4. 按下框选快捷键，拖动鼠标选择区域，点「AI 识别」。如果先打开了设置页，保存后再点主窗口的「AI 识别」。固定截图、开启松开即预览或导入剪贴板图片时，在主窗口或托盘菜单中主动识别最近一张图。
5. 悬浮窗可以滚动、隐藏、复制完整回答或停止生成。隐藏不会中断请求。点「停止生成」会断开本地请求并保留已有文字，服务端是否继续计费取决于服务商。点「重新识别」才会再次发送请求。默认总超时为 120 秒，失败不自动重发。

只发送当前图片可见像素，最长边超过 2048 像素时等比缩小。复制和另存为仍然使用原始尺寸。确认新图、清除或退出会清理旧答案。云端服务能看到你发送的内容，请核对服务地址和选区。

![框选后点击 AI 识别](docs/answer-modes/dark-selection.png)

## 截图操作

1. 如果正在使用旧版本，先处理好旧窗口中要保留的图片，再完全退出旧版。两个版本同时运行会争用快捷键。
2. Mac 解压后打开对应版本的 SnapAsk 应用。确认右上角有“截图设置”。Windows 完整解压便携包，保留旁边的 runtime 文件夹，双击 SnapAsk.exe。
3. 点击主窗口的 **框选截图**，或在任意应用里按 **Mac ⌘ Shift 2 / Windows Ctrl Shift 2**。鼠标当前所在的屏幕会冻结，一次选择一块屏幕。
4. 按住鼠标左键拖动，松开后可以移动选区、拖动边框上的圆点调整大小，或在选区外重新拖动。标注的宽高是实际图片像素。
5. 在选区内双击鼠标左键或点击“完成并复制”，看到“已复制”后即可粘贴。按 Enter 或点击“仅预览”不改变剪贴板。按 Esc 或右键取消，上一张图保持不变。

| 操作 | macOS | Windows | 结果 |
| --- | --- | --- | --- |
| 完成并复制 | 选区内双击左键 | 选区内双击左键 | 结束框选并复制图片，保留原分辨率 |
| 仅预览 | Enter | Enter | 只保留最新选区，显示 7 秒悬浮预览，不更改剪贴板 |
| 复制图片 | ⌘ C | Ctrl + C | 在选区或主窗口中主动将原分辨率图片放入系统剪贴板 |
| 另存为 | ⌘ S | Ctrl + S | 打开保存对话框，确认后写入 PNG 文件 |
| 取消框选 | Esc 或右键 | Esc 或右键 | 释放冻结画面，不替换上一张图 |
| 固定截图 | ⌥ 2 | Ctrl + 2 | 以鼠标为中心截取默认 800 × 300 区域，靠近边缘时向屏内平移 |
| 导入剪贴板图片 | ⌘ ⌥ V | Ctrl + Alt + V | 仅在触发时读取图片，主窗口也支持 ⌘ V 或 Ctrl + V |
| 显示或隐藏悬浮窗 | ⌘ ⌥ H | Ctrl + Alt + H | 有 AI 回答时切换答案窗，否则切换可穿透点击的截图预览 |

**图片存放位置**　完成或取消框选后会释放整屏画面。下一张确认的截图、导入图片、点击“清除”或退出会替换或释放当前图片。取消保存或保存失败后，截图仍可从主窗口重新保存。清除和退出不影响你已导出的文件或系统剪贴板。

**设置和托盘**　点击“截图设置”可修改固定尺寸、延时、边框颜色和粗细、开启边框跟随鼠标，或调整四组全局快捷键。启用“松开鼠标直接预览”后跳过工具栏，图片仍只保留在内存中。保存设置时仅将这些偏好写入应用配置目录的 `capture.json`。快捷键冲突时保留旧键位。

有托盘时，关闭主窗口会继续在后台运行。Mac 在菜单栏、Windows 在通知区域点击 SnapAsk 图标可打开菜单、复制或另存最近一张图片。选择“退出截问”可完全退出。没有可用托盘时关闭窗口即退出。

**Mac 首次授权**　首次打开或更换版本后，如出现权限提示，点击“允许截屏”，在「系统设置 → 隐私与安全性 → 录屏与系统录音」中找到带版本号的条目，授权并退出重开。只有旧版 SnapAsk 的开关时，可点击列表下方的加号，选择刚打开的新版应用。开发环境和独立应用的权限可能不同。参见 [Apple 权限说明](https://support.apple.com/zh-cn/guide/mac-help/mchld6aa7d23/mac)。

**验证范围**　Mac 测试包为临时签名，未经公证。截图基线见[第二阶段验收记录](docs/phase-2.md)。AI 识图见[第三阶段验收记录](docs/phase-3.md)，新版模型设置见[模型配置验收记录](docs/model-settings.md)。Windows 仅在 Wine 兼容环境验证。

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

如果当前没有 Windows 构建机，可以在开发机上单独组装 Windows x64 测试包。脚本从 Python 官方及 PyPI 获取固定版本的 Windows 文件，核对 SHA-256 后组装，不会执行这些下载件。首次构建需要联网。普通截图可以离线使用，模型测试和识图需要能连接到配置的服务。

```sh
uv run --frozen python packaging/windows_portable.py
```

[第一阶段验收记录](docs/phase-1.md) 区分开发版、独立应用、模拟环境和原生系统的结果。使用的运行库、打包工具和对应许可见[第三方组件说明](docs/third-party/README.md)。
