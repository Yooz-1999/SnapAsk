"""Model requests and incremental, plain-text responses."""

import json
from dataclasses import dataclass, field

from PySide6.QtCore import QUrl

from snapask.providers import CHAT, GEMINI, LOCAL, MESSAGES, PROVIDERS, RESPONSES, endpoint

TEXT_CHECK = "请回复 OK。"
VISION_CHECK = "图中有三个数字，请按从左到右的顺序逐个读出，并说出文字颜色。仅回复三位数字和颜色。"


@dataclass(frozen=True)
class Model:
    address: str = ""
    name: str = ""
    key: str = field(default="", repr=False)
    stream: bool = True

    protocol: str = CHAT
    provider: str = "custom"
    title: str = ""
    alternatives: tuple[str, ...] = ()
    remember: bool = False

    @property
    def names(self):
        return tuple(dict.fromkeys((self.name, *self.alternatives)))

    @property
    def label(self):
        return self.title or (
            QUrl(self.address).authority()
            if self.provider == "custom"
            else PROVIDERS[self.provider].title
        )

    def validate(self, require_key=True, *, listing=False):
        if not isinstance(self.address, str) or type(self.stream) is not bool:
            raise ValueError("模型设置无效。")
        preset = PROVIDERS.get(self.provider)
        if (
            preset is None
            or self.provider != "custom"
            and (self.address != preset.address or self.protocol != preset.protocol)
        ):
            raise ValueError("提供商地址或协议不匹配，请重新选择。")
        if not listing and (
            not isinstance(self.name, str) or not self.name.strip() or not self.name.isprintable()
        ):
            raise ValueError("请填写服务商提供的模型 ID。")
        target = endpoint(self.address, self.protocol, self.name, self.stream, listing=listing)
        if self.key and (not self.key.isascii() or not self.key.isprintable() or " " in self.key):
            raise ValueError("请检查 API Key，不能包含空格或换行。")
        public_list = listing and self.provider == "openrouter"
        if require_key and QUrl(target).host() not in LOCAL and not self.key and not public_list:
            raise ValueError("请填写对应提供商的 API Key。")
        return target


def payload(model, prompt, image_url=None):
    body = {"model": model.name, "stream": model.stream}
    if model.protocol == GEMINI:
        parts = [{"text": prompt}]
        if image_url:
            parts.append(
                {"inlineData": {"mimeType": "image/png", "data": image_url.split(",", 1)[1]}}
            )
        body = {"contents": [{"role": "user", "parts": parts}]}
    elif model.protocol == RESPONSES:
        content = [{"type": "input_text", "text": prompt}]
        if image_url:
            content.append({"type": "input_image", "image_url": image_url})
        body.update(input=[{"role": "user", "content": content}], store=False)
    else:
        content = prompt
        if image_url:
            image = {"type": "image_url", "image_url": {"url": image_url}}
            if model.protocol == MESSAGES:
                image = {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": image_url.split(",", 1)[1],
                    },
                }
            content = [{"type": "text", "text": prompt}, image]
        body["messages"] = [{"role": "user", "content": content}]
        if model.protocol == MESSAGES:
            body["max_tokens"] = 4096
    return json.dumps(body, ensure_ascii=False).encode()


class ModelError(Exception):
    """Only locally written messages are safe to display."""


def service_error(status, data, retry=""):
    # Some providers echo authorization values, image data or the prompt in errors.
    detail = str(data).lower()[:8192]
    if 300 <= status < 400:
        return "服务要求跳转，已阻止转发。请填写最终接口地址。"
    if status in (401, 403):
        return "认证失败，请检查 API Key、服务地址和模型权限。"
    if status == 402 or any(k in detail for k in ("insufficient_quota", "balance", "余额不足")):
        return "可用额度不足，请检查服务商账户。"
    if status == 429:
        wait = f"请在 {retry} 秒后重试。" if retry.isdigit() and len(retry) < 8 else "请稍后重试。"
        return "请求过于频繁。" + wait
    if status == 413:
        return "图片过大，请缩小选区。"
    if status == 404 or "model_not_found" in detail:
        return "找不到接口或模型，请检查最终地址和模型 ID。"
    if any(k in detail for k in ("image", "vision", "图片", "视觉")):
        return "服务拒绝了图片，请检查图片格式并选择支持看图的模型。"
    if status >= 500:
        return f"模型服务暂时不可用（HTTP {status}），请稍后重试。"
    return "模型请求失败，请检查地址、模型 ID 和接口类型。" + (
        f"（HTTP {status}）" if status >= 400 else ""
    )


def decode(data):
    try:
        obj = json.loads(data)
    except (ValueError, RecursionError):
        raise ModelError("无法读取模型回复，请检查接口类型和流式设置。") from None
    if not isinstance(obj, dict):
        raise ModelError("模型回复格式不正确。")
    return obj


class Completion:
    """Accumulate raw bytes until an SSE event boundary, including split UTF-8."""

    def __init__(self, protocol=CHAT):
        self.protocol = protocol
        self.buffer = bytearray()
        self.lines = []
        self.stream = None
        self.done = False
        self.finished = False
        self.model = ""
        self.text = ""
        self.size = 0

    def feed(self, data):
        self.size += len(data)
        if self.size > 8 * 1024 * 1024:
            raise ModelError("模型回复过大，已停止接收。")
        self.buffer.extend(data)
        if self.stream is None:
            start = self.buffer.lstrip()
            if not start:
                return
            self.stream = not start.startswith((b"{", b"["))
        if not self.stream:
            return
        while not self.done and b"\n" in self.buffer:
            end = self.buffer.index(b"\n")
            line = bytes(self.buffer[:end]).rstrip(b"\r")
            del self.buffer[: end + 1]
            if line.startswith(b"data:"):
                self.lines.append(line[5:].removeprefix(b" "))
            elif not line and self.lines:
                self.event()

    def event(self):
        data = b"\n".join(self.lines).strip()
        self.lines.clear()
        if data == b"[DONE]" and (self.protocol == CHAT or self.finished):
            self.done = True
        elif data:
            self.process(decode(data))

    def process(self, obj):
        if obj.get("error"):
            raise ModelError(service_error(200, obj["error"]))
        if isinstance(obj.get("model"), str):
            self.model = obj["model"][:200]
        if self.protocol == GEMINI:
            self.gemini(obj)
            return
        if self.protocol == RESPONSES:
            self.responses(obj)
            return
        if self.protocol == MESSAGES:
            self.anthropic(obj)
            return
        choices = obj.get("choices")
        if choices == [] and self.stream:
            return  # Final usage-only chunk.
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ModelError("模型未返回有效的回答，请检查接口类型。")
        choice = choices[0]
        message = choice.get("delta" if self.stream else "message") or {}
        if not isinstance(message, dict):
            raise ModelError("无法读取回答内容。")
        content = message.get("content")
        if isinstance(content, str):
            self.text += content
        elif content is not None:
            raise ModelError("模型未返回文字内容。")
        reason = choice.get("finish_reason")
        if reason and reason != "stop":
            raise ModelError("达到模型输出上限。" if reason == "length" else "模型未正常完成回答。")
        self.finished = reason == "stop" or self.finished

    def gemini(self, obj):
        if isinstance(obj.get("modelVersion"), str):
            self.model = obj["modelVersion"][:200]
        candidates = obj.get("candidates")
        if (
            not isinstance(candidates, list)
            or not candidates
            or not isinstance(candidates[0], dict)
        ):
            raise ModelError("Gemini 没有返回可用内容。")
        candidate = candidates[0]
        content = candidate.get("content") or {}
        if isinstance(content, dict):
            self.text += text_parts(content.get("parts"))
        reason = candidate.get("finishReason")
        if reason and reason != "STOP":
            raise ModelError("Gemini 提前停止了回答。")
        self.finished = self.finished or reason == "STOP"

    def anthropic(self, obj):
        kind = obj.get("type")
        if not self.stream:
            self.text += text_parts(obj.get("content"), "text")
        elif kind == "message_start":
            message = obj.get("message")
            if isinstance(message, dict) and isinstance(message.get("model"), str):
                self.model = message["model"][:200]
        elif kind == "content_block_start":
            self.text += text_parts([obj.get("content_block")], "text")
        elif kind == "content_block_delta":
            self.text += text_parts([obj.get("delta")], "text_delta")
        elif kind == "message_stop":
            self.done = True
        delta = obj.get("delta") if self.stream else obj
        if isinstance(delta, dict) and delta.get("stop_reason") not in (
            None,
            "end_turn",
            "stop_sequence",
        ):
            raise ModelError("Claude 提前停止了回答。")

    def responses(self, obj):
        kind = obj.get("type")
        response = obj.get("response") if self.stream else obj
        if isinstance(response, dict) and isinstance(response.get("model"), str):
            self.model = response["model"][:200]
        if kind in ("response.failed", "response.incomplete", "error"):
            raise ModelError("Responses 请求失败或回答未完成。")
        if (
            self.stream
            and kind == "response.output_text.delta"
            and isinstance(obj.get("delta"), str)
        ):
            self.text += obj["delta"]
        if self.stream and kind != "response.completed":
            return
        if not isinstance(response, dict) or response.get("status") not in ("completed", None):
            raise ModelError("Responses 接口未正常完成。")
        if not self.text and isinstance(response.get("output"), list):
            for item in response["output"]:
                if isinstance(item, dict) and item.get("type") == "message":
                    self.text += text_parts(item.get("content"), "output_text")
        self.done = True

    def finish(self):
        if self.stream and not self.done:
            self.feed(b"\n\n")
            if not (self.done or self.finished):
                raise ModelError("流式连接提前结束，请检查接口或重试。")
        elif not self.stream and self.buffer.strip():
            self.process(decode(self.buffer))
        if not self.text.strip():
            raise ModelError("没有收到有效文字，请检查模型和接口设置。")


def text_parts(parts, kind=None):
    if not isinstance(parts, list):
        return ""
    return "".join(
        part["text"]
        for part in parts
        if isinstance(part, dict)
        and not part.get("thought")
        and (kind is None or part.get("type") == kind)
        and isinstance(part.get("text"), str)
    )
