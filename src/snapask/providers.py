"""Provider presets are suggestions. A fetched ID is never selected automatically."""

from dataclasses import dataclass

from PySide6.QtCore import QUrl

CHAT = "chat"
RESPONSES = "responses"
MESSAGES = "messages"
GEMINI = "gemini"
PROTOCOLS = {
    CHAT: "OpenAI Chat Completions",
    RESPONSES: "OpenAI Responses",
    MESSAGES: "Anthropic Messages",
    GEMINI: "Gemini API",
}
LOCAL = {"127.0.0.1", "::1", "localhost"}


@dataclass(frozen=True)
class Provider:
    title: str
    address: str
    protocol: str
    suggestions: tuple[str, ...]
    group: str = "官方服务"


PROVIDERS = {
    "deepseek": Provider(
        "DeepSeek", "https://api.deepseek.com/chat/completions", CHAT, ("deepseek-flash",)
    ),
    "openai": Provider("OpenAI", "https://api.openai.com/v1", CHAT, ("gpt-5.4-mini", "gpt-5.4")),
    "anthropic": Provider(
        "Anthropic · Claude",
        "https://api.anthropic.com/v1",
        MESSAGES,
        ("claude-sonnet-5-5", "claude-haiku-5-5"),
    ),
    "google": Provider(
        "Google · Gemini",
        "https://generativelanguage.googleapis.com/v1beta",
        GEMINI,
        ("gemini-3.5-flash", "gemini-3.5-flash-lite"),
    ),
    "moonshot": Provider(
        "Kimi · 月之暗面", "https://api.moonshot.cn/v1", CHAT, ("kimi-k3.1-pro", "kimi-k2.5")
    ),
    "siliconflow": Provider(
        "硅基流动",
        "https://api.siliconflow.cn/v1",
        CHAT,
        ("Qwen/Qwen3-VL-8B-Instruct", "Qwen/Qwen3-VL-30B-A3B-Instruct"),
        "第三方平台",
    ),
    "openrouter": Provider(
        "OpenRouter",
        "https://openrouter.ai/api/v1",
        CHAT,
        ("openai/gpt-5.4-mini", "google/gemini-3.5-flash"),
        "第三方平台",
    ),
    "custom": Provider("自定义 API", "", CHAT, (), "自定义 API"),
}


def base_url(address, protocol):
    if protocol not in PROTOCOLS:
        raise ValueError("请选择支持的接口协议。")
    if not address or any(c.isspace() for c in address) or "\\" in address:
        raise ValueError("请输入完整的 API 地址。")
    url = QUrl(address, QUrl.StrictMode)
    if (
        not url.isValid()
        or not url.host()
        or url.scheme() not in ("https", "http")
        or "@" in url.authority()
        or url.hasQuery()
        or url.hasFragment()
        or url.port() == 0
    ):
        raise ValueError("请使用有效的服务地址，不要在地址中填写账号、密钥或查询参数。")
    if url.scheme() == "http" and url.host() not in LOCAL:
        raise ValueError("远程服务请使用 HTTPS。只有本机地址可以用 HTTP。")
    base = url.toString(QUrl.FullyEncoded).rstrip("/")
    suffix = {
        CHAT: "/chat/completions",
        RESPONSES: "/responses",
        MESSAGES: "/messages",
        GEMINI: "/models",
    }[protocol]
    if url.path().rstrip("/").endswith(suffix) and base.endswith(suffix):
        return base.removesuffix(suffix)
    if not url.path().rstrip("/"):
        return base + ("/v1beta" if protocol == GEMINI else "/v1")
    if protocol == MESSAGES and not base.endswith("/v1"):
        return base + "/v1"
    return base


def endpoint(address, protocol=CHAT, name="", stream=False, *, listing=False):
    base = base_url(address, protocol)
    if listing:
        return (
            base + "/models" + {MESSAGES: "?limit=1000", GEMINI: "?pageSize=1000"}.get(protocol, "")
        )
    if protocol == GEMINI:
        name = name.removeprefix("models/")
        if not name or name in (".", "..") or any(c in name for c in "/?#%:\\"):
            raise ValueError("请填写有效的 Gemini 模型 ID。")
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return f"{base}/models/{name}:{action}"
    return (
        base + {CHAT: "/chat/completions", RESPONSES: "/responses", MESSAGES: "/messages"}[protocol]
    )


def model_ids(obj, protocol):
    """Keep gateway aliases and unknown capabilities, omit explicitly incompatible models."""
    entries = obj.get("data", obj.get("models"))
    if isinstance(entries, dict):
        entries = [
            dict(meta, id=alias) for alias, meta in entries.items() if isinstance(meta, dict)
        ]
    if not isinstance(entries, list):
        raise TypeError("服务没有返回可识别的模型列表。")
    ids = {}
    for entry in entries:
        if isinstance(entry, str):
            entry = {"id": entry}
        if not isinstance(entry, dict):
            continue
        architecture = entry.get("architecture")
        if isinstance(architecture, dict):
            inputs = architecture.get("input_modalities")
            outputs = architecture.get("output_modalities")
            if (isinstance(inputs, list) and "image" not in inputs) or (
                isinstance(outputs, list) and "text" not in outputs
            ):
                continue
        methods = entry.get("supportedGenerationMethods")
        if protocol == GEMINI and isinstance(methods, list) and "generateContent" not in methods:
            continue
        value = entry.get("id") or entry.get("name")
        if isinstance(value, str) and value.strip() and value.isprintable() and len(value) <= 256:
            name = value.strip().removeprefix("models/") if protocol == GEMINI else value.strip()
            if name:
                ids[name] = None
    return list(ids)
