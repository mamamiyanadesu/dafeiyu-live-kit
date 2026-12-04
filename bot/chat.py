#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弹幕回复的大脑：DeepSeek 人设聊天，返回 (台词, 情绪)。

跟「游戏解说」的区别：
  · 解说看的是牌局，这个看的是观众那句话
  · 人设更「主播」一点：嘴硬、爱自嘲、会接梗
  · 输出同样是 JSON，emotion 直接驱动 Live2D 表情

人设来源（优先级从高到低）：
  构造参数 persona_path > 环境变量 LIVE_PERSONA_FILE > config/persona.md > 内置 CHAT_SYSTEM
本模块**不 import brain.py**：六情绪、clean_line、人设加载都在 persona.py。
"""

from __future__ import annotations

import json
import os
import time

from persona import (
    EMOTIONS,
    OUTPUT_CONTRACT,
    WELCOME_SYSTEM,
    WELCOME_TAIL,
    clean_line,
    load_persona,
    system_prompt,
)

__all__ = ["ChatBrain"]


class ChatBrain:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        temperature: float = 1.05,
        timeout: float = 20.0,
        persona_path: str | os.PathLike | None = None,
    ) -> None:
        from openai import OpenAI

        from voice_config import get_secret

        key = str(api_key or "").strip()
        if not key:
            key = (os.environ.get("DEEPSEEK_API_KEY") or
                   get_secret("deepseek", "api_key", "DEEPSEEK_API_KEY")).strip()
        if not key:
            raise RuntimeError(
                "没有找到 DEEPSEEK_API_KEY。设置：$env:DEEPSEEK_API_KEY=\"sk-...\"，"
                "或把它写进 secrets.toml 的 [deepseek].api_key"
            )
        base = (base_url or os.environ.get("DEEPSEEK_BASE_URL") or
                get_secret("deepseek", "base_url", "DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
        self.model = (model or os.environ.get("DEEPSEEK_MODEL") or
                      get_secret("deepseek", "model", "DEEPSEEK_MODEL", "deepseek-chat"))
        self.client = OpenAI(api_key=key, base_url=base, timeout=timeout)
        self.temperature = temperature
        self.persona_path = persona_path
        self.history: list[tuple[str, str]] = []      # 最近几条（观众, 内容）

    # -- 人设：每次调用都重读，改完 config/persona.md 立即生效，不用重启
    def system_text(self) -> str:
        return system_prompt(path=self.persona_path)

    def welcome(self, user: str, uid: str = "") -> tuple[str, str]:
        """进房欢迎语。返回 (台词, 情绪)。"""
        who = f"「{user}」" + (f"（ID：{uid}）" if uid else "")
        user_msg = f"观众{who}刚进直播间。说一句欢迎。"
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": WELCOME_SYSTEM + OUTPUT_CONTRACT},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.9,
                max_tokens=120,
                response_format={"type": "json_object"},
            )
            raw = (resp.choices[0].message.content or "").strip()
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"welcome 调用失败: {e}") from e
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return clean_line(raw), ""
        line = clean_line(str(data.get("line") or data.get("台词") or ""))
        emo = str(data.get("emotion") or data.get("情绪") or "").strip()
        if emo not in EMOTIONS:
            emo = ""
        # 兜底：万一模型漏了关注语，补上（这是直播间的固定尾巴）
        if line and "关注肥鱼" not in line:
            line = line.rstrip("。！～~ ") + "，" + WELCOME_TAIL
        return line, emo

    def reply(self, user: str, text: str, game_hint: str = "",
              memory_block: str = "") -> tuple[str, str]:
        """返回 (台词, 情绪)。调用失败时抛 RuntimeError。"""
        recent = "\n".join(f"· {u}：{t}" for u, t in self.history[-5:]) or "（刚开始，没人说话）"
        memory = f"\n\n你记得的事：\n{memory_block}" if memory_block else ""
        user_msg = (
            f"观众「{user}」刚说：{text}\n\n"
            f"最近弹幕：\n{recent}{memory}\n\n"
            f"你现在的局面：{game_hint or '（暂时不在游戏里）'}"
        )
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self.system_text()},
                    {"role": "user", "content": user_msg},
                ],
                temperature=self.temperature,
                max_tokens=200,
                response_format={"type": "json_object"},
            )
            raw = (resp.choices[0].message.content or "").strip()
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"chat 调用失败: {e}") from e

        self.history.append((user, text))
        if len(self.history) > 20:
            self.history = self.history[-20:]

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return clean_line(raw), ""

        line = clean_line(str(data.get("line") or data.get("台词") or ""))
        emo = str(data.get("emotion") or data.get("情绪") or "").strip()
        if emo not in EMOTIONS:
            emo = ""
        return line, emo
