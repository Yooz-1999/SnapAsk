"""Answer instructions, independent of providers, credentials and image history."""

import json
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from snapask.settings import write_json

DEFAULT_MODE = "minimal"


@dataclass(frozen=True)
class Prompt:
    name: str
    text: str


BUILTINS = {
    DEFAULT_MODE: Prompt(
        "极简回答",
        "直接回答截图中的问题，只输出最终答案，通常一行即可。\n"
        "问词义或翻译时只给译文。判断题只写正确或错误，计算题只写结果。\n"
        "若是选择题，写出求得的结果，再注明对应的选项字母。\n"
        "其他问题用一句中文回答，多题按顺序每题一行。\n"
        "不要复述题目、描述画面、添加标题或解释步骤。看不清时请直说，不要猜测。",
    ),
    "brief": Prompt(
        "简短解析",
        "用中文先给出答案，再用一两句话解释最关键的依据。选择题写明选项和对应内容。"
        "不复述题目，不描述无关画面。缺少必要信息时简短说明。",
    ),
    "detailed": Prompt(
        "详细解题",
        "请严格依据图片解题。用简洁中文说明解题方法，分步列出关键计算或依据，核验结果，最后单列答案。\n"
        "只有原题给出了选项时才写对应的选项字母，不自行添加题干或选项。\n"
        "多题按顺序分开解答。若信息不足请说明原因。使用纯文本，不使用 Markdown 或 LaTeX。",
    ),
    "translate": Prompt(
        "截图翻译",
        "只翻译图片中的文字，默认译为简体中文。原文已经是中文时译为英文。"
        "尽量保留段落、顺序、专有名词和数字。只输出译文，不回答图片里的问题，不加解释。",
    ),
    "extract": Prompt(
        "提取文字",
        "逐字转录图片中的可见文字，保留原文语言、标点、大小写和换行，按原来的阅读顺序输出。"
        "不翻译、不纠错、不回答问题、不补写。看不清的字用 [无法辨认] 标出。只输出转录结果。",
    ),
    "code": Prompt(
        "代码分析",
        "分析截图中的代码或报错，用中文说清代码的作用、最可能的问题和依据，再给出具体修改办法。"
        "保留关键变量名和错误原文，必要时给出最小修改示例。区分已确认的事实和推测，信息不足时明确指出。",
    ),
}


def prompt_path():
    return Path(QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)) / "prompts.json"


class PromptError(ValueError):
    def __init__(self, uid, message):
        super().__init__(message)
        self.uid = uid


def validate_prompts(items):
    seen = set()
    for uid, prompt in items.items():
        if (
            not isinstance(prompt.name, str)
            or not prompt.name.strip()
            or not prompt.name.isprintable()
        ):
            raise PromptError(uid, "请填写提示词名称。")
        if not isinstance(prompt.text, str) or not prompt.text.strip():
            raise PromptError(uid, "请填写提示词内容。")
        key = prompt.name.strip().casefold()
        if key in seen:
            raise PromptError(uid, "名称重复，请换一个名称。")
        seen.add(key)


class Prompts:
    def __init__(self):
        self.items = BUILTINS.copy()
        self.active = DEFAULT_MODE
        self.warning = ""

    @property
    def current(self):
        return self.items[self.active]

    @classmethod
    def load(cls):
        prompts = cls()
        try:
            data = json.loads(prompt_path().read_text(encoding="utf-8"))
            for uid, text in data["overrides"].items():
                if uid in BUILTINS:
                    prompts.items[uid] = Prompt(BUILTINS[uid].name, text)
            for uid, custom in data["custom"].items():
                if uid and uid not in BUILTINS:
                    prompts.items[uid] = Prompt(custom["name"], custom["text"])
            validate_prompts(prompts.items)
            if data["active"] in prompts.items:
                prompts.active = data["active"]
        except FileNotFoundError:
            pass
        except (OSError, TypeError, ValueError, KeyError, AttributeError):
            prompts = cls()
            prompts.warning = "提示词文件无法读取，已临时使用极简回答。"
        return prompts

    def save(self, items, active):
        if active not in items or not BUILTINS.keys() <= items.keys():
            raise ValueError("请选择有效的回答模式。")
        validate_prompts(items)
        # Only locally edited built-ins shadow the defaults shipped with each release.
        write_json(
            prompt_path(),
            {
                "active": active,
                "overrides": {
                    uid: p.text
                    for uid, p in items.items()
                    if uid in BUILTINS and p.text != BUILTINS[uid].text
                },
                "custom": {
                    uid: {"name": p.name, "text": p.text}
                    for uid, p in items.items()
                    if uid not in BUILTINS
                },
            },
        )
        self.items = items.copy()
        self.active = active
        self.warning = ""
