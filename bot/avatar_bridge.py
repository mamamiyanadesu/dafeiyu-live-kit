#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 TTS 播放的音量 / 表情 / 台词写到 avatar/state.json，供网页播放器读取。

用法（在 bot 里）：
    from avatar_bridge import AvatarBridge
    bridge = AvatarBridge()              # 默认写 <仓库根>/avatar/state.json
    bridge.speech("这波吾赌它不敢过来。")  # 说话前调一次：页面会在嘴边弹出字幕气泡
    bridge.level(0.42)                   # 0~1，每块音频调一次（内部限频到 ~30Hz）
    bridge.emotion("害羞")                # 下一次轮询时生效一次
    bridge.silence()                     # 一句话播完（同时清掉字幕）

页面读到的字段：
    {"level": 0~1, "emotion": 表情名, "motion": 动作组, "text": 台词, "seq": 第几句, "ts": 时间戳}

网页每 45ms 轮询一次 state.json，所以这里必须原子写（先写 .tmp 再 os.replace），
否则页面会读到半个文件、当成空状态，字幕就闪一下没了。
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from persona import EMOTIONS

MAX_TEXT = 120  # 字幕最长留多少字（TTS 一条 utterance 本来就 ≤40 字，这里只是兜底）

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE_PATH = ROOT / "avatar" / "state.json"


class AvatarBridge:
    def __init__(self, state_path: str | Path | None = None, min_interval: float = 0.033) -> None:
        if state_path is None:
            state_path = DEFAULT_STATE_PATH
        self.path = Path(state_path)
        self._lock = threading.Lock()
        self._last = 0.0
        self._min = min_interval
        self._emo = ""
        self._motion = ""
        self._text = ""
        self._seq = 0
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    # -- 内部：原子写，避免页面读到半个文件
    def _write(self, level: float, force: bool = False) -> None:
        now = time.monotonic()
        with self._lock:
            if not force and now - self._last < self._min:
                return
            self._last = now
            payload = {
                "level": round(float(level), 4),
                "emotion": self._emo,
                "motion": self._motion,
                "text": self._text,
                "seq": self._seq,
                "ts": round(time.time(), 3),
            }
            self._emo = ""      # 表情/动作是一次性的，取走即清空
            self._motion = ""
        tmp = str(self.path) + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass

    # -- 对外
    def level(self, level: float) -> None:
        """0~1 的嘴开合量（建议用播放 PCM 的 RMS 归一化后乘个口型增益）。"""
        self._write(max(0.0, min(1.0, float(level))))

    def speech(self, text: str) -> None:
        """开始念一句台词。页面把它当字幕显示在嘴边，seq+1 让页面知道这是新的一句。"""
        text = " ".join(str(text or "").split())[:MAX_TEXT]
        self._text = text
        if text:
            self._seq += 1
        self._write(0.0, force=True)

    def emotion(self, name: str) -> None:
        self._emo = name if name in EMOTIONS else ""
        self._write(0.0, force=True)

    def motion(self, group: str) -> None:
        self._motion = group
        self._write(0.0, force=True)

    def silence(self) -> None:
        """一句播完：嘴闭上，字幕气泡也收起来。"""
        self._text = ""
        self._write(0.0, force=True)

    def snapshot(self) -> dict:
        """当前状态（调试用；不读文件、不加锁）。"""
        return {
            "level": 0.0,
            "emotion": self._emo,
            "motion": self._motion,
            "text": self._text,
            "seq": self._seq,
            "path": str(self.path),
        }


def rms_of_pcm16(pcm: bytes) -> float:
    """int16 单声道 PCM 的 RMS（0~1）。不依赖 audioop（3.13 起已移除）。"""
    import array
    import math

    if not pcm:
        return 0.0
    usable = (len(pcm) // 2) * 2
    a = array.array("h")
    a.frombytes(pcm[:usable])
    if len(a) == 0:
        return 0.0
    total = 0
    for s in a:
        total += s * s
    return math.sqrt(total / len(a)) / 32768.0


__all__ = ["AvatarBridge", "rms_of_pcm16", "EMOTIONS", "DEFAULT_STATE_PATH", "MAX_TEXT"]
