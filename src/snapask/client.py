"""One asynchronous inference or model-list request per client, without automatic retries."""

import time

from PySide6.QtCore import QObject, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from snapask.capture import CaptureError
from snapask.images import encode_image
from snapask.model import Completion, ModelError, decode, payload, service_error
from snapask.providers import GEMINI, MESSAGES, model_ids

ATTR = QNetworkRequest.Attribute
TIMEOUT_MS = 120_000


class EncoderSignals(QObject):
    # A worker may outlive the settings dialog. Qt disconnects the deleted receiver.
    prepared = Signal(int, bytes, str)


class ChatClient(QObject):
    updated = Signal(str)
    ended = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.timeout)
        self.encoder = EncoderSignals()
        self.encoder.prepared.connect(self.post)
        self.serial = 0
        self.active = None
        self.reply = None
        self.result = Completion()

    @property
    def running(self):
        return self.active is not None

    def clear(self):
        self.cancel()
        self.result = Completion()

    def discover(self, model):
        return self.start(model, None)

    def start(self, model, prompt, image=None):
        if self.running:
            return False
        self.listing = prompt is None
        self.target = model.validate(listing=self.listing)
        self.candidates = []
        self.serial += 1
        self.active = token = self.serial
        self.model = model
        self.result = Completion(model.protocol)
        self.started = time.monotonic()
        self.elapsed = self.first = None
        self.timer.start(15000 if self.listing else TIMEOUT_MS)
        if self.listing:
            self.post(token, b"", "")
        elif image is None:
            self.post(token, payload(model, prompt), "")
        else:
            # QImage shares pixels until written. Never use a screen or QPixmap on a worker.
            encoder = self.encoder

            def prepare():
                try:
                    body = payload(model, prompt, encode_image(image))
                except (CaptureError, RuntimeError, ValueError, MemoryError):
                    encoder.prepared.emit(token, b"", "图片编码失败，请缩小选区再试。")
                else:
                    encoder.prepared.emit(token, body, "")

            QThreadPool.globalInstance().start(prepare)
        return True

    def post(self, token, body, error):
        if token != self.active:
            return
        if error:
            self.end(error)
            return
        request = QNetworkRequest(QUrl(self.target))
        request.setAttribute(ATTR.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        for attr in (
            ATTR.CookieLoadControlAttribute,
            ATTR.CookieSaveControlAttribute,
            ATTR.AuthenticationReuseAttribute,
        ):
            request.setAttribute(attr, QNetworkRequest.Manual)
        request.setRawHeader(b"Content-Type", b"application/json")
        if self.model.protocol == MESSAGES:
            request.setRawHeader(b"anthropic-version", b"2023-06-01")
        if self.model.key:
            key = self.model.key.encode("ascii")
            if self.model.protocol == MESSAGES:
                request.setRawHeader(b"x-api-key", key)
            elif self.model.protocol == GEMINI:
                request.setRawHeader(b"x-goog-api-key", key)
            else:
                request.setRawHeader(b"Authorization", b"Bearer " + key)
        self.reply = self.network.get(request) if self.listing else self.network.post(request, body)
        self.reply.readyRead.connect(lambda: self.read(token))
        self.reply.finished.connect(lambda: self.read(token, final=True))

    def read(self, token, final=False):
        if token != self.active:
            return
        reply = self.reply
        status = reply.attribute(ATTR.HttpStatusCodeAttribute) or 0
        if status >= 300:
            if not final and reply.bytesAvailable() < 8192:
                return
            retry = bytes(reply.rawHeader("Retry-After")).decode("ascii", "ignore")
            detail = bytes(reply.read(8192)).decode("utf-8", "ignore")
            self.end(service_error(status, detail, retry))
            return
        previous = len(self.result.text)
        error = ""
        try:
            if reply.bytesAvailable():
                if self.listing:
                    if len(self.result.buffer) + reply.bytesAvailable() > 4 * 1024 * 1024:
                        raise ModelError("模型列表过大，请手动输入模型 ID。")
                    self.result.buffer.extend(bytes(reply.readAll()))
                else:
                    self.result.feed(bytes(reply.readAll()))
            if final or self.result.done:
                if reply.error() == QNetworkReply.SslHandshakeFailedError:
                    raise ModelError("HTTPS 证书验证或安全连接失败，请检查服务地址和证书。")
                if reply.error() != QNetworkReply.NoError or not 200 <= status < 300:
                    raise ModelError("连接失败或中断，请检查服务地址和网络。")
                if self.listing:
                    self.candidates = model_ids(decode(self.result.buffer), self.model.protocol)
                    if not self.candidates:
                        raise ModelError("没有找到可选模型，可以手动输入模型 ID。")
                else:
                    self.result.finish()
        except (ModelError, ValueError, TypeError) as exc:
            error = str(exc)
        if len(self.result.text) > previous:
            if self.first is None and self.result.text.strip():
                self.first = time.monotonic() - self.started
            self.updated.emit(self.result.text[previous:])
        if token == self.active and (error or final or self.result.done):
            self.end(error)

    def cancel(self):
        self.end("已停止")

    def timeout(self):
        self.end(f"请求超时（{self.timer.interval() / 1000:g} 秒），请手动重试。")

    def end(self, error):
        if not self.running:
            return
        # abort() can emit finished synchronously. Invalidate both network and encoder first.
        self.active = None
        self.timer.stop()
        self.elapsed = time.monotonic() - self.started
        reply, self.reply = self.reply, None
        if reply is not None:
            if not reply.isFinished():
                reply.abort()
            reply.deleteLater()
        if error and self.result.text and error != "已停止":
            error = "回答未完成 · " + error
        self.result.buffer.clear()
        self.result.lines.clear()
        self.model = None
        self.ended.emit(error)
