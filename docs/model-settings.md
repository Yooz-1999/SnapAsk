# 模型设置与验收记录

2026-12-17 · SnapAsk v0.4.1 · [使用说明](../README.md) · [安装包校验值](v0.4.1-SHA256SUMS.txt)

## 选择服务

第一次打开「模型设置」可以直接选添加方式。已有配置时，左侧勾号表示当前使用的配置，点「我的配置」旁的「添加」可查看三个入口。点击已有配置会打开编辑页。要修改提供商，请添加新配置，避免把旧密钥带给另一家服务。

| 入口 | 适用场景 | 操作 |
| --- | --- | --- |
| 官方服务 | DeepSeek、OpenAI、Anthropic、Google、Kimi | 选择厂商，填写该厂商的 API Key，检查模型 |
| 第三方平台 | 硅基流动、OpenRouter | 选择平台，使用平台发放的密钥和模型 ID |
| 自定义 API | 中转站、自建兼容服务、本机模型 | 选择协议，填服务地址和该服务需要的密钥。可自定义名称 |

![添加第三方平台的示例，左侧是演示配置](ui/dark-third.png)

「当前模型」可以直接输入。内置选项是示例，能否调用取决于服务和账号。「获取可用模型」只向当前地址查询模型目录，不发送截图。结果中已明确不支持图片输入或文字输出的 OpenRouter 模型会被过滤。未声明能力的候选项可能包含纯文字模型。查询只读取首批结果，最多 4 MiB，超时 15 秒。列表不全或查询失败时仍可手动输入。

在弹出的窗口中搜索、勾选，点击「更新列表」。用「添加模型」或「管理模型」也可以离线维护多个 ID。每次只对当前模型发起识图请求，切换模型不会自动发送图片。

![自定义 API 配置示例](ui/light-custom.png)

### 自定义地址示例

| 协议 | 输入的地址示例 | 实际调用的接口 |
| --- | --- | --- |
| [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) | `https://gateway.example/proxy/v1` | `/proxy/v1/chat/completions` |
| [OpenAI Responses](https://developers.openai.com/api/reference/resources/responses/streaming-events) | `https://gateway.example/v1` | `/v1/responses` |
| [Anthropic Messages](https://platform.claude.com/docs/en/build-with-claude/streaming) | `https://gateway.example` | `/v1/messages` |
| [Gemini API](https://ai.google.dev/api/generate-content) | `https://gateway.example/v1beta` | `/v1beta/models/模型ID:generateContent`，流式请求使用 `streamGenerateContent?alt=sse` |

请把示例换成自己的地址。确认页面上的最终请求地址，远程服务使用 HTTPS。只有 localhost、127.0.0.1 和 ::1 允许使用 HTTP 或不填密钥。OpenRouter 公共模型列表可免密查询，模型调用仍需密钥。程序会阻止 HTTP 跳转，不会因请求失败就把截图发给其他服务。

### 保存和切换

- 先点「测试连接」验证文字请求，再点「测试看图」验证随机数字图片。两种测试都可能产生费用。只有点击「保存并使用」，当前编辑的配置才生效。
- 选择系统托盘中的「切换模型」，再选配置和模型。识图尚未结束时需先停止，避免两次回答混在一起。确认后旧答案清空，最近一张图仍可手动识别。
- 密钥默认只保留到退出。主动勾选「用系统凭据记住密钥」后，程序使用 macOS 钥匙串或 Windows 凭据管理器。凭据按配置、提供商、协议和服务地址区分。系统不允许写入时会提示失败，可取消勾选后重试。删除配置或取消勾选并保存会清理旧凭据。若清理失败，主窗口显示需手动清理的凭据名称。
- 配置保存在应用配置目录的 `profiles.json`，不写入 API Key。首次找不到这个文件时会读取 v0.3.0 的 `model.json`，按自定义 Chat Completions 导入，不修改旧文件。删除当前配置后不自动启用别的配置。

## v0.4.0 模型接入实测记录

新版的界面和验收范围见 [v0.4.1 界面记录](ui/README.md)。

| 环境 | 实际验证 |
| --- | --- |
| OpenRouter 公共目录 | 未带密钥请求目录，解析和筛选后得到 343 个候选，未发起云端推理 |
| 本机视觉模型 | 临时运行 llama.cpp 的 SmolVLM-256M-Instruct。通过新版设置查询本机目录，勾选、保存并识别合成的 123 图片，服务返回模型与已选模型一致，结果为 123。测试后已停止服务 |
| macOS 26.2 · Apple Silicon | 原生桌面 103 项通过，跳过 5 项需隔离运行的测试。单独验证临时密钥写入、重新读取和清理 |
| Mac 两个架构 | Apple Silicon、Rosetta x86_64 离屏各 105 项通过，另各跳过 3 项桌面测试。解压、校验签名后启动两套包内程序，分别验证旧配置读取、获取可用模型、更新列表和文字测试 |
| Windows x64 · Wine 11.23 | 使用便携包内 Python 和 Qt 验证获取、选择、保存、实际调用本机视觉模型并显示 123，独立验证临时凭据读写及删除。原生 Windows 待测 |
| 本地模拟接口 | 四种协议分别覆盖列表查询、鉴权头、图片请求、普通和分段回答。托盘切换前后检查同一图片的请求路径、模型名和密钥。另覆盖提前断流、失败保留配置、切换草稿隔离及旧配置迁移 |

这些测试不能证明每个厂商账号都有对应的模型权限。未使用真实云端密钥逐家测试推理，没有接入厂商账号登录。Mac 安装包为临时签名，未经公证。尚未验证物理 Intel Mac。
