"""Persist model choices separately from optional per-endpoint OS credentials."""

import hashlib
import json
import secrets
import sys
from dataclasses import replace
from pathlib import Path

from keyring.errors import KeyringError
from PySide6.QtCore import QStandardPaths

from snapask.model import Model
from snapask.providers import base_url
from snapask.settings import write_json


def model_path():
    return Path(QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)) / "profiles.json"


def native_store():
    # Never let an installed third-party backend fall back to a plaintext file.
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring

        return Keyring()
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        backend = WinVaultKeyring()
        backend.persist = "local_machine"
        return backend
    raise OSError("没有可用的系统凭据服务。")


def credential_id(uid, model):
    base = base_url(model.address, model.protocol)
    scope = json.dumps([uid, model.provider, model.protocol, base]).encode()
    return "SnapAsk/" + hashlib.sha256(scope).hexdigest()


def credential(uid, model, *, write=None):
    service = credential_id(uid, model)
    try:
        store = native_store()
        existing = store.get_password(service, "API Key") or ""
        if write is not None and existing != write:
            if write:
                store.set_password(service, "API Key", write)
            else:
                store.delete_password(service, "API Key")
        return existing
    except (KeyringError, OSError, RuntimeError, ImportError, AttributeError, ValueError):
        raise OSError("无法访问系统凭据。请检查系统授权，或取消勾选「记住密钥」后重试。") from None


def public_fields(model):
    return {
        "provider": model.provider,
        "title": model.title,
        "protocol": model.protocol,
        "address": model.address,
        "name": model.name,
        "alternatives": list(model.alternatives),
        "stream": model.stream,
        "remember": model.remember,
    }


def parse_model(data):
    if not isinstance(data, dict):
        raise TypeError
    model = Model(
        data["address"],
        data["name"],
        stream=data["stream"],
        provider=data["provider"],
        title=data["title"],
        protocol=data["protocol"],
        alternatives=tuple(data["alternatives"]),
        remember=data["remember"],
    )
    if (
        not isinstance(data["alternatives"], list)
        or not isinstance(model.title, str)
        or type(model.remember) is not bool
        or not all(isinstance(n, str) and n.strip() and n.isprintable() for n in model.names)
    ):
        raise ValueError
    model.validate(require_key=False)
    return model


class Profiles:
    def __init__(self):
        self.items = {}
        self.active = ""
        self.warning = ""

    @classmethod
    def load(cls):
        catalog = cls()
        try:
            path = model_path()
            if not path.exists():
                path = path.with_name("model.json")
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise TypeError
            if "profiles" not in data:
                # v0.3.0 stored just one custom endpoint. Do not infer a vendor or import a key.
                old = Model(data["address"], data["name"], stream=data["stream"])
                old.validate(require_key=False)
                catalog.items["legacy"] = old
                catalog.active = "legacy"
            else:
                items = {uid: parse_model(row) for uid, row in data["profiles"].items() if uid}
                active = data.get("active", "")
                catalog.items = items
                catalog.active = active if active in items else ""
        except FileNotFoundError:
            pass
        except (ValueError, TypeError, KeyError, AttributeError, OSError):
            catalog.warning = "无法读取模型设置，请检查本地配置后重新保存。"
        return catalog

    def resolve(self, uid):
        model = self.items[uid]
        if model.remember and not model.key:
            key = credential(uid, model)
            if key:
                model = replace(model, key=key)
                self.items[uid] = model
        return model

    def current(self):
        if not self.active:
            return Model()
        try:
            return self.resolve(self.active)
        except OSError as exc:
            self.warning = str(exc)
            return self.items[self.active]

    def commit(self, items, active):
        write_json(
            model_path(),
            {"active": active, "profiles": {uid: public_fields(m) for uid, m in items.items()}},
        )
        self.items, self.active = items, active
        self.warning = ""

    def save(self, uid, model):
        model.validate()
        if model.remember and not model.key:
            raise ValueError("请先填写密钥，或取消勾选「记住密钥」。")
        uid = uid or secrets.token_hex(16)
        if any(
            other != uid and m.label.casefold() == model.label.casefold()
            for other, m in self.items.items()
        ):
            raise ValueError("配置名称已存在，请换一个名称。")
        old = self.items.get(uid)
        purge = (
            old
            and old.remember
            and (not model.remember or credential_id(uid, old) != credential_id(uid, model))
        )
        before = credential(uid, model, write=model.key) if model.remember else None
        try:
            self.commit({**self.items, uid: model}, uid)
        except OSError:
            if before is not None:
                credential(uid, model, write=before)
            raise
        if purge:
            self.remove_secret(uid, old)

    def remove_secret(self, uid, model):
        try:
            credential(uid, model, write="")
        except OSError:
            self.warning = "配置已更新，但旧密钥清理失败。请在系统凭据中删除 " + credential_id(
                uid, model
            )

    def delete(self, uid):
        items = self.items.copy()
        old = items.pop(uid)
        self.commit(items, "" if uid == self.active else self.active)
        if old.remember:
            self.remove_secret(uid, old)

    def switch(self, uid, name):
        model = self.resolve(uid)
        if name not in model.names:
            raise ValueError("模型已不在当前列表。")
        selected = replace(
            model, name=name, alternatives=tuple(n for n in model.names if n != name)
        )
        selected.validate()
        self.commit({**self.items, uid: selected}, uid)
        return selected
