#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把台词送进「大肥鱼」桌宠插件（本机 HTTP 接口），由插件负责渲染和出声。

为什么不走网页播放器：
  · 大肥鱼模型是 Cubism 5；仓库原来的网页播放器是 Cubism 4 运行时，
    会加载但脸部图层叠在一起（看起来像好几张脸），不能用于直播。
  · 桌宠插件用的是 Cubism 5 Native 渲染器，和用户桌面上看到的样子一致。
  · 插件还负责口型（按 wav 音量）、〔动作/表情〕、气泡；我们把 wav 路径交给它即可。

接口文档见插件自己的 AGENTS.md：`POST /say`，正文 JSON：
    {"text": "〔歪头〕台词", "audio": "C:\\...\\tts-xxx.wav"}
请求头：Authorization: Bearer <api.json 里的 token>

api.json 位置（按优先级）：
  1. Voice(plugin_api=...) / config/live.json 的 avatar.plugin_api
  2. 环境变量 DAFEIYU_API_JSON
  3. %USERPROFILE%\\大肥鱼插件\\api.json
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

try:
    import httpx
except Exception:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

__all__ = ["PetBridge", "EMOTION_CUES"]

# bot 的六个情绪 -> 插件身体说明里的表情/动作词。
# 词必须来自插件 prompt/身体说明.md，否则插件会当成普通文字。
EMOTION_CUES = {
    "委屈": "〔流泪 低头〕",
    "生气": "〔黑脸 鼓腮〕",
    "惊讶": "〔圈圈眼 睁大〕",
    "开心闭眼笑": "〔眯眼笑 微笑〕",
    "害羞": "〔脸红 低头〕",
    "普通": "",
}


def _default_api_json() -> Path:
    env = (os.environ.get("DAFEIYU_API_JSON") or "").strip()
    if env:
        return Path(env)
    home = Path(os.environ.get("USERPROFILE") or os.path.expanduser("~"))
    return home / "大肥鱼插件" / "api.json"


class PetBridge:
    """桌宠插件客户端。没有装插件/没开时 available=False，调用方可以回退。"""

    def __init__(self, api_json: str | Path | None = None, timeout: float = 20.0) -> None:
        self.path = Path(api_json) if api_json else _default_api_json()
        self.url = ""
        self.token = ""
        self.error = ""
        self._client = None
        self._timeout = float(timeout)
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            self.error = f"没有找到 {self.path}"
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            self.error = f"读不了 {self.path}: {e}"
            return
        self.url = str(data.get("url") or "").rstrip("/")
        self.token = str(data.get("token") or "")
        if not self.url or not self.token:
            self.error = f"{self.path} 缺 url/token"

    @property
    def available(self) -> bool:
        return bool(self.url and self.token and httpx is not None)

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}

    @property
    def client(self):
        if self._client is None:
            self._client = httpx.Client(timeout=self._timeout)
        return self._client

    def ping(self) -> bool:
        """插件是否在跑（api.json 在、接口能回）。"""
        if not self.available:
            return False
        try:
            r = self.client.post(f"{self.url}/call/get_state", headers=self.headers, json={})
            return r.status_code == 200
        except Exception as e:  # noqa: BLE001
            self.error = f"插件接口连不上: {type(e).__name__}: {e}"
            return False

    def say(self, text: str, audio: str | Path = "", emotion: str = "") -> bool:
        """让桌宠说一句。text 可以带 〔表情/动作〕；audio 是 wav 完整路径。"""
        if not self.available:
            return False
        cue = EMOTION_CUES.get((emotion or "").strip(), "")
        line = (cue + (text or "")).strip()
        if not line:
            return False
        payload: dict = {"text": line}
        if audio:
            payload["audio"] = str(audio)
        try:
            r = self.client.post(f"{self.url}/say", headers=self.headers, json=payload)
        except Exception as e:  # noqa: BLE001
            log(f"插件 /say 失败：{type(e).__name__}: {e}")
            return False
        if r.status_code != 200:
            log(f"插件 /say HTTP {r.status_code}: {r.text[:200]}")
            return False
        try:
            data = r.json()
            inner = json.loads((data.get("content") or [{}])[0].get("text") or "{}")
        except Exception:  # noqa: BLE001
            inner = {}
        if inner.get("started") is False:
            log(f"插件没有开始说：{inner}")
            return False
        return True

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                pass


def log(msg: str) -> None:
    print(f"[pet] {msg}", file=sys.stderr, flush=True)
