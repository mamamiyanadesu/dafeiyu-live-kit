#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""弹幕记忆：让「鲸鲸」记得观众、记得刚才被谁整活。

记三类东西：
  users    —— 每个观众：见过几次、最后一句、夸过/怼过各几次
  events   —— 最近值得回应的瞬间（被夸、被怼、问问题），带时间
  replies  —— 自己最近说过的台词（防止复读）

全部落地成一个 JSON（默认 bot/data/danmaku_memory.json），下次开播还认识老观众。
纯标准库，不依赖网络。
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from pathlib import Path

__all__ = ["DanmakuMemory"]

PRAISE_WORDS = ("可爱", "厉害", "牛", "强", "666", "好萌", "萌", "好看", "好好听", "老婆")
INSULT_WORDS = ("笨", "菜", "垃圾", "滚", "就这", "弱", "拉胯", "打不过", "重开", "下去")
QUESTION_WORDS = ("?", "？", "吗", "呢", "怎么", "为什么", "是不是", "什么", "多久", "哪")

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MEMORY_PATH = ROOT / "bot" / "data" / "danmaku_memory.json"


class DanmakuMemory:
    def __init__(
        self,
        path: str | Path | None = None,
        max_users: int = 300,
        max_events: int = 40,
        max_replies: int = 30,
    ) -> None:
        self.path = Path(path) if path else DEFAULT_MEMORY_PATH
        self.lock = threading.Lock()
        self.users: dict[str, dict] = {}
        self.events: deque[dict] = deque(maxlen=max_events)
        self.replies: deque[str] = deque(maxlen=max_replies)
        self.max_users = max_users
        self._dirty = 0
        self.load()

    # ---------------- 读 ----------------

    def observe(self, user: str, text: str) -> None:
        """每条弹幕都过一遍（只做统计，不调模型，很便宜）。"""
        user = (user or "").strip()
        text = (text or "").strip()
        if not user or not text:
            return
        now = time.time()
        with self.lock:
            rec = self.users.get(user)
            if rec is None:
                if len(self.users) >= self.max_users:
                    # 淘汰最久没来的
                    oldest = min(self.users.items(), key=lambda kv: kv[1].get("last", 0))[0]
                    self.users.pop(oldest, None)
                rec = {"count": 0, "first": now, "last": now, "last_text": "", "praise": 0, "insult": 0}
                self.users[user] = rec
            rec["count"] += 1
            rec["last"] = now
            rec["last_text"] = text[:60]

            kind = None
            if any(w in text for w in INSULT_WORDS):
                rec["insult"] += 1
                kind = "insult"
            elif any(w in text for w in PRAISE_WORDS):
                rec["praise"] += 1
                kind = "praise"
            elif any(w in text for w in QUESTION_WORDS):
                kind = "question"

            if kind:
                self.events.append({"t": now, "user": user, "kind": kind, "text": text[:60]})
            self._dirty += 1
            if self._dirty >= 50:
                self._dirty = 0
                self._save_locked()

    def remember_reply(self, user: str, line: str, emotion: str = "") -> None:
        with self.lock:
            self.replies.append(line[:60])
            self._dirty += 5
            if self._dirty >= 50:
                self._dirty = 0
                self._save_locked()

    # ---------------- 写进 prompt ----------------

    def context_for(self, user: str, text: str = "") -> str:
        """生成给 DeepSeek 的记忆块（没人认识时返回空串）。"""
        now = time.time()
        with self.lock:
            rec = self.users.get((user or "").strip())
            lines: list[str] = []

            if rec and rec["count"] > 1:
                gap = now - rec.get("first", now)
                if gap > 3600:
                    lines.append(f"· 你认识这个观众：见过 {rec['count']} 次，是老观众了。")
                else:
                    lines.append(f"· 这个观众今晚已经说了 {rec['count']} 次话。")
                if rec.get("last_text") and rec["last_text"] != text:
                    lines.append(f"· 他上一条说：{rec['last_text']}")
                if rec.get("praise"):
                    lines.append(f"· 他夸过你 {rec['praise']} 次。")
                if rec.get("insult"):
                    lines.append(f"· 他怼过你 {rec['insult']} 次。")

            recent = [e for e in self.events if now - e["t"] < 180]
            if recent:
                parts = []
                for e in recent[-4:]:
                    tag = {"praise": "夸你", "insult": "怼你", "question": "问你"}[e["kind"]]
                    parts.append(f"{e['user']} {tag}「{e['text']}」")
                lines.append("· 刚才弹幕里：" + "；".join(parts))

            if self.replies:
                lines.append("· 你最近说过：" + " / ".join(list(self.replies)[-3:]) + "（别重复这些）")

            return "\n".join(lines)

    # ---------------- 持久化 ----------------

    def load(self) -> None:
        if not self.path or not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return
        self.users = {str(k): v for k, v in (raw.get("users") or {}).items() if isinstance(v, dict)}
        self.replies.extend([str(x) for x in (raw.get("replies") or [])][-self.replies.maxlen:])
        for e in (raw.get("events") or [])[-self.events.maxlen:]:
            if isinstance(e, dict):
                self.events.append(e)

    def save(self) -> None:
        with self.lock:
            self._save_locked()

    def _save_locked(self) -> None:
        if not self.path:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "users": self.users,
                "events": list(self.events),
                "replies": list(self.replies),
                "saved_at": time.time(),
            }
            tmp = str(self.path) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass
