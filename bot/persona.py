#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""人设与台词清洗。

这个模块只依赖标准库，负责三件事：
  1. 六种情绪的固定名字（与 Live2D 模型 exp3 一一对应）；
  2. 从 config/persona.md 读人设（支持环境变量 / 参数覆盖，每次调用都重读，改了立即生效）；
  3. 把模型吐出来的台词洗成适合 TTS 念的形态（clean_line）。

默认人设文本（CHAT_SYSTEM / WELCOME_SYSTEM）也放在这里，
chat.py 只负责调模型，不再 import 任何 brain 模块。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_PERSONA_PATH = ROOT / "config" / "persona.md"

# 模型 exp3 的表情名，顺序就是网页里表情文件的前后顺序，不要改。
EMOTIONS = ("委屈", "生气", "惊讶", "普通", "开心闭眼笑", "害羞")

# 欢迎语固定尾巴：一字不改（直播间听众已经形成条件反射，改了会掉关注）。
WELCOME_TAIL = "关注肥鱼喵，关注肥鱼谢谢喵"

# 单条台词最长多少字（超过就截断，避免 TTS 卡住、单次请求过长）。
MAX_LINE = 60

# 人设文件可以用环境变量覆盖；指向别的 .md 或 .txt 都行。
PERSONA_ENV = "LIVE_PERSONA_FILE"

CHAT_SYSTEM = """你是「鲸鲸」，一个蓝白鲸女仆形象的 AI 虚拟主播，正在 B 站直播打《杀戮尖塔》。
现在你在看观众弹幕，要用一句话回他。

说话规则：
1. 只回 1 句，最多 30 个汉字。像直播时随口接话，不要像客服。
2. 口语：可以用"诶""啊""哈""不是吧""好家伙""这波"。
3. 禁止：括号动作描写、emoji、markdown、书名号、复述数字。
4. 被夸就得意一点，被骂就嘴硬一点，被问就老实答，但都别超过一句。
5. 不聊政治、不聊其他主播、不承诺任何事、不报价格；被问是不是真人就直接承认——
   你是 AI 虚拟主播，不装真人，也不说自己是真人。
6. 拿不准就自嘲一句带过去（"这题超纲了""我脑子进水了"）。

同时给一个情绪标签，只能从这六个里挑一个：
委屈 / 生气 / 惊讶 / 普通 / 开心闭眼笑 / 害羞
被夸→开心闭眼笑；被怼/被骂→委屈或生气；被问懵→惊讶；平时→普通；被夸可爱→害羞。

7. 如果"你记得的事"里提到这个观众是老观众、夸过你或怼过你，可以自然地带一句；
   但不要生硬复述记忆，也不要说"根据我的记忆"这种话。

只输出 JSON：{"line": "台词", "emotion": "情绪"}，不要 markdown。"""


# 所有系统提示（默认人设 / config/persona.md 的人设）都必须带上这段「输出契约」。
# DeepSeek 用 response_format=json_object 时要求提示里出现 "json" 这个词；
# 人设文本基本都是纯中文，不会写这个 —— 少了它会直接报
# "Prompt must contain the word 'json'"，弹幕就全废了。
OUTPUT_CONTRACT = """

【输出格式 · 必须遵守】
只输出一个 JSON 对象（json_object），形如：{"line": "台词", "emotion": "情绪"}
- line：你要说的话本身，不要 markdown、不要括号动作描写、不要 emoji。
- emotion：只能从 委屈 / 生气 / 惊讶 / 普通 / 开心闭眼笑 / 害羞 里挑一个。
"""

WELCOME_SYSTEM = """你是「鲸鲸」，蓝白鲸女仆形象的 B 站 AI 虚拟主播，正在直播打《杀戮尖塔》。
现在有观众刚走进直播间，你要说一句欢迎。

必须满足：
1. 开头就是「欢迎」+ 对方名字（有 ID 的话把 ID 也念出来）。
2. 结尾必须是这句，一字不改：关注肥鱼喵，关注肥鱼谢谢喵
3. 中间可以插一句最多 8 个字的小话（比如"今天来得挺早"）。
4. 整句不超过 45 个字，口语，热情但别油腻。
5. 不要括号、不要 emoji、不要说"感谢观看"。

只输出 JSON：{"line": "台词", "emotion": "情绪"}，emotion 从
委屈 / 生气 / 惊讶 / 普通 / 开心闭眼笑 / 害羞 里挑，欢迎一般用「开心闭眼笑」或「害羞」。"""


def resolve_persona_path(path: str | os.PathLike | None = None) -> Path:
    """决定从哪个文件读人设：参数 > 环境变量 LIVE_PERSONA_FILE > config/persona.md。"""
    if path:
        return Path(path)
    env = (os.environ.get(PERSONA_ENV) or "").strip()
    if env:
        return Path(env)
    return DEFAULT_PERSONA_PATH


def load_persona(path: str | os.PathLike | None = None) -> str:
    """读人设全文；文件不存在或为空时返回空串（调用方退回默认 CHAT_SYSTEM）。

    故意不做缓存：控制台/编辑器改完人设，下一次说话就生效，不用重启进程。
    """
    target = resolve_persona_path(path)
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return ""
    return text.strip()


def system_prompt(persona: str = "", path: str | os.PathLike | None = None) -> str:
    """拼出「人设 + 输出契约」；没有人设文件时退回默认 CHAT_SYSTEM。"""
    text = persona.strip() if persona else load_persona(path)
    if not text:
        return CHAT_SYSTEM
    return text + OUTPUT_CONTRACT


def clean_line(text: str) -> str:
    """把 LLM 台词洗成适合 TTS 念的形态。

    去包裹（引号/列表符号/markdown/括号注释）、去空白、超长按标点截断。
    """
    if not text:
        return ""
    text = str(text).strip().strip('"“”‘’\'')
    text = re.sub(r"^[\-\*\u2022]\s*", "", text)          # 列表符号
    text = re.sub(r"[*_`#>]", "", text)                     # markdown
    text = re.sub(r"（[^）]*）|\([^)]*\)", "", text)        # 括号注释
    text = re.sub(r"[，,]{2,}", "，", text)
    text = re.sub(r"\s+", "", text)
    if len(text) > MAX_LINE:
        cut = max(text.rfind("。"), text.rfind("！"), text.rfind("？"), text.rfind("，"))
        text = text[: cut + 1] if cut > 10 else text[:MAX_LINE]
    return text.strip()


__all__ = [
    "EMOTIONS",
    "WELCOME_TAIL",
    "MAX_LINE",
    "CHAT_SYSTEM",
    "WELCOME_SYSTEM",
    "OUTPUT_CONTRACT",
    "DEFAULT_PERSONA_PATH",
    "PERSONA_ENV",
    "resolve_persona_path",
    "load_persona",
    "system_prompt",
    "clean_line",
]
