#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""嘴：TTS 合成 + 播放队列 + 形象联动。

设计要点（直接决定「像不像人」）
------------------------------
1. **一条 utterance 一次请求**（≤40 字），不按逗号切碎。切碎 = 请求数爆炸 =
   撞 RPM 限流，而且丢掉了模型自己的韵律。停顿交给标点和接口自带的停顿标记。
2. **流式**：拿到第一块 PCM 就开始播，不等整句合成完。
3. **播放在独立线程**：合成/播放再慢，也不会卡住决策循环。
4. **优先通道**：弹幕回复 `priority=True`，插到解说前面，不会被排队中的长句堵住。
5. **数字/符号归一化**：TTS 念数字经常翻车，提前转成口语。
6. **形象联动**：每块 PCM 算 RMS 写进 avatar/state.json，页面拿它做口型；
   表情和字幕也走同一个文件。

提供方：
  · doubao      —— 豆包（火山）v3 单向流，PCM，音色复刻首选（resource_id=seed-icl-2.0）
  · doubao_v1   —— 火山 v1 HTTP，只支持 1.0 音色，留作兼容
  · minimax     —— MiniMax T2A v2，SSE 流式，备用

依赖：pip install sounddevice numpy httpx
Windows 还需虚拟声卡（VB-Cable）把声音路由给 OBS —— 见 docs/07-OBS与推流.md。
"""

from __future__ import annotations

import base64
import binascii
import collections
import json
import queue
import re
import sys
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parent.parent

MAX_UTTERANCE = 40  # 超过就截断，避免 TTS 卡住 / 单次请求过长

# 插件模式：每句 TTS 落成一个 wav，交给桌宠插件播放/对口型。
TTS_WAV_DIR = ROOT / "logs" / "tts"

# 可选：控制台里的「直播音量」滑块写这个文件，这里每次开口前读一下，
# 所以拖动滑块是实时生效的，不用重启聊天。文件不存在就沿用启动参数。
VOLUME_FILE = ROOT / "bot" / "data" / "tts_volume.json"

# 直播形象联动（可选）：
#   · plugin：交给大肥鱼桌宠插件（Cubism 5 Native，默认）
#   · web：写 avatar/state.json 给网页播放器（旧方案，仅适合 Cubism 4 模型）
try:
    from avatar_bridge import AvatarBridge, rms_of_pcm16
except Exception:  # noqa: BLE001
    AvatarBridge = None      # type: ignore[assignment]
    rms_of_pcm16 = None      # type: ignore[assignment]

try:
    from pet_bridge import PetBridge, EMOTION_CUES
except Exception:  # noqa: BLE001
    PetBridge = None         # type: ignore[assignment]
    EMOTION_CUES = {}        # type: ignore[assignment]


def log(msg: str, *args: object) -> None:
    if args:
        msg = msg % args
    print(f"[voice] {msg}", file=sys.stderr, flush=True)


def resolve_output_device(device):
    """把「设备名」解析成唯一索引。

    sounddevice 直接传名字时，只要 MME/DirectSound/WASAPI 里有同名设备就会报
    "Multiple output devices found" —— 虚拟声卡正好三个接口同名。这里按
    MME > DirectSound > WASAPI 的顺序挑一个，MME 的阻塞写在各家驱动上都最稳。
    整数索引、None 原样返回。
    """
    if not isinstance(device, str) or not device.strip():
        return device
    try:
        import sounddevice as sd

        try:
            sd.query_devices(device, "output")   # 唯一匹配就直接用它
            return device
        except Exception:  # noqa: BLE001
            pass
        hostapis = sd.query_hostapis()
        cands = []
        for i, d in enumerate(sd.query_devices()):
            if d["max_output_channels"] > 0 and device in d["name"]:
                cands.append((hostapis[d["hostapi"]]["name"], i))
        if not cands:
            return device
        for pref in ("MME", "Windows DirectSound", "Windows WASAPI", "Windows WDM-KS"):
            for name, i in cands:
                if name == pref:
                    log("设备 %r 有 %d 个同名接口，用 %s（索引 %d）", device, len(cands), pref, i)
                    return i
        return cands[0][1]
    except Exception:  # noqa: BLE001
        return device


# ---------------------------------------------------------------- 文本归一化

_CN_NUM = "零一二三四五六七八九"


def _int_to_zh(n: int) -> str:
    if n == 0:
        return "零"
    if n < 10:
        return _CN_NUM[n]
    if n < 20:
        return "十" + (_CN_NUM[n % 10] if n % 10 else "")
    if n < 100:
        return _CN_NUM[n // 10] + "十" + (_CN_NUM[n % 10] if n % 10 else "")
    return str(n)


def normalize_for_tts(text: str) -> str:
    """把不适合念的东西换成口语句子。取舍是「宁可少念，不要念错」。"""
    if not text:
        return ""

    # 1) 去掉 markdown / 括号注释
    text = re.sub(r"[*_`#>~^|]", "", text)
    text = re.sub(r"[（(][^）)]{0,30}[）)]", "", text)

    # 2) 血量分数 62/80 → "六十二"
    text = re.sub(r"(\d{1,3})\s*/\s*\d{1,3}", lambda m: _int_to_zh(int(m.group(1))), text)

    # 3) 数字 + 中文量词 → 中文读法
    text = re.sub(
        r"(?<!\d)(\d{1,2})(?=点|血|张|层|个|块|下|号|次|回合)",
        lambda m: _int_to_zh(int(m.group(1))),
        text,
    )

    # 4) 英文标点 → 中文
    text = (
        text.replace(",", "，")
        .replace(".", "。")
        .replace("!", "！")
        .replace("?", "？")
        .replace(":", "：")
        .replace(";", "；")
    )

    # 5) 折叠重复标点
    text = re.sub(r"([，。！？])\1+", r"\1", text)
    return text.strip()


# 句末/句中切分 —— 只用于字幕分行和"要不要插停顿"的判断，不用于拆 TTS 请求
_SPLIT_RE = re.compile(r"(?<=[。！？…；])|(?<=[，、])")


def split_lines(text: str, max_len: int = 20) -> list[tuple[str, int]]:
    """切成 (片段, 建议停顿毫秒)。给字幕/节流用，不要拿它去发多次 TTS 请求。"""
    raw = [s for s in _SPLIT_RE.split(text) if s and s.strip()]
    out: list[tuple[str, int]] = []
    for seg in raw:
        seg = seg.strip()
        if not seg:
            continue
        while len(seg) > max_len:
            cut = max(seg.rfind("，", 0, max_len), seg.rfind("、", 0, max_len))
            cut = cut + 1 if cut > 6 else max_len
            out.append((seg[:cut], _pause_for(seg[:cut])))
            seg = seg[cut:]
        if seg:
            out.append((seg, _pause_for(seg)))
    return out


def _pause_for(seg: str) -> int:
    if seg.endswith(("。", "！", "？", "…")):
        return 180
    if seg.endswith(("，", "、", "；")):
        return 90
    return 60


# ---------------------------------------------------------------- 提供方

@dataclass
class ProviderConfig:
    name: str
    api_key: str
    group_id: str = ""
    appid: str = ""
    access_token: str = ""
    cluster: str = "volcano_tts"
    model: str = ""
    sample_rate: int = 24000
    resource_id: str = ""


class TTSProvider:
    """所有提供方都吐裸 PCM（16bit 单声道），方便统一播放。"""

    def synth(self, text: str) -> Iterator[bytes]:
        raise NotImplementedError

    def close(self) -> None:
        """释放客户端连接（子类按需覆盖）。"""


class MiniMaxProvider(TTSProvider):
    """MiniMax T2A v2，SSE 流式，音频是 hex 分块（备用通道）。

    ⚠️ RPM 限制是这个方案最大的坑：免费 10 / 充值 20 RPM。
    所以**一条 utterance 只发一次请求**；连说会撞限流时，
    正确做法是升级到 WS 长连接（wss://api.minimax.cn/ws/v1/t2a_v2），
    或买资源包把 RPM 提到 60/200/500。
    """

    URL = "https://api.minimax.cn/v1/t2a_v2"
    URL_BJ = "https://api-bj.minimaxi.com/v1/t2a_v2"  # 华北首包更低

    def __init__(self, cfg: ProviderConfig, voice_id: str, speed: float = 1.1,
                 prefer_bj: bool = False) -> None:
        import httpx

        self.cfg = cfg
        self.voice_id = voice_id
        self.speed = speed
        self.url = self.URL_BJ if prefer_bj else self.URL
        self.client = httpx.Client(timeout=30.0)

    def _payload(self, text: str) -> dict:
        return {
            "model": self.cfg.model or "speech-2.8-turbo",
            "text": text,
            "stream": True,
            "voice_setting": {
                "voice_id": self.voice_id,
                "speed": self.speed,   # 1.1~1.2 更像直播，别动 pitch
                "vol": 1.0,
                "pitch": 0,
            },
            "audio_setting": {
                "sample_rate": self.cfg.sample_rate,
                "bitrate": 128000,
                "format": "pcm",       # 直播链路用 pcm 最省事
                "channel": 1,
            },
        }

    def synth(self, text: str) -> Iterator[bytes]:
        headers = {
            "Authorization": f"Bearer {self.cfg.api_key}",
            "Content-Type": "application/json",
        }
        seen = 0
        with self.client.stream("POST", self.url, headers=headers, json=self._payload(text)) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data in ("", "[DONE]"):
                    continue
                try:
                    obj = json.loads(data)
                except json.JSONDecodeError:
                    continue
                base_resp = obj.get("base_resp") or {}
                if base_resp.get("status_code") not in (None, 0):
                    raise RuntimeError(f"MiniMax 返回错误 {base_resp}")
                data_obj = obj.get("data") or {}
                audio_hex = data_obj.get("audio")
                if not audio_hex:
                    continue
                pcm = bytes.fromhex(audio_hex)
                # ⚠️ MiniMax 流式：status=1 是增量分片；**status=2 的最后一包是整段
                # 音频的重发**。以前一包不落地全 yield，于是每句话都被念两遍。
                if data_obj.get("status") == 2 and seen > 0 and len(pcm) >= seen:
                    continue
                seen += len(pcm)
                yield pcm

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:  # noqa: BLE001
            pass


class DoubaoProvider(TTSProvider):
    """火山引擎 —— **v1 HTTP 接口**，只能用于 1.0 音色（老方案，保留兼容）。

    ⚠️ v1 接口**不支持 2.0 的 `*_uranus_bigtts` / 音色复刻音色**，
      要用 2.0 请走 DoubaoV3Provider（v3 单向流）。
    """

    URL = "https://openspeech.bytedance.com/api/v1/tts"

    def __init__(self, cfg: ProviderConfig, voice_id: str, speed: float = 1.1) -> None:
        import httpx

        self.cfg = cfg
        self.voice_id = voice_id
        self.speed = speed
        self.client = httpx.Client(timeout=30.0)

    def _payload(self, text: str) -> dict:
        import uuid

        return {
            "app": {
                "appid": self.cfg.appid,
                "token": self.cfg.access_token,
                "cluster": self.cfg.cluster,
            },
            "user": {"uid": "dafeiyu-live-kit"},
            "audio": {
                "voice_type": self.voice_id,
                "encoding": "pcm",
                "rate": self.cfg.sample_rate,
                "speed_ratio": self.speed,
                "loudness_ratio": 1.0,
            },
            "request": {
                "reqid": str(uuid.uuid4()),
                "text": text,
                "operation": "query",
            },
        }

    def synth(self, text: str) -> Iterator[bytes]:
        headers = {
            # 注意是 "Bearer;" + token，分号是火山 v1 的规定，不是笔误
            "Authorization": f"Bearer;{self.cfg.access_token}",
            "Content-Type": "application/json",
        }
        r = self.client.post(self.URL, headers=headers, json=self._payload(text))
        r.raise_for_status()
        obj = json.loads(r.text)
        code = obj.get("code")
        if code not in (0, 3000):
            raise RuntimeError(f"豆包 TTS 返回错误 {code}: {obj.get('message')}")
        audio_b64 = obj.get("data")
        if audio_b64:
            yield base64.b64decode(audio_b64)

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:  # noqa: BLE001
            pass


class DoubaoV3Provider(TTSProvider):
    """豆包（火山）v3 单向流 —— 直播首选，支持 2.0 / 音色复刻。

    接口：POST https://openspeech.bytedance.com/api/v3/tts/unidirectional
    请求头：X-Api-Key + X-Api-Resource-Id
        · 音色复刻（icl）用 resource_id = seed-icl-2.0
        · 预置 2.0 音色用 resource_id = seed-tts-2.0
    请求体：{"user":{"uid":...},"req_params":{"text","speaker","model","audio_params"}}
    响应：**逐行 JSON**（不是 SSE），每行的 `data` 是一个 base64 音频块；
         直接解出 **PCM 16bit / 24000Hz / 单声道**，边收边播。
    错误码：0 和 20000000 都是正常，其余抛 RuntimeError。

    ⚠️ 音色复刻（seed-icl-2.0）的音色必须和 API Key 同一个账号，否则会报音色不存在。
    """

    URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
    OK_CODES = (0, 20000000)

    def __init__(
        self,
        cfg: ProviderConfig,
        voice_id: str,
        resource_id: str = "",
        model: str = "",
        uid: str = "dafeiyu-live-kit",
        client=None,
    ) -> None:
        self.cfg = cfg
        self.voice_id = (voice_id or "").strip()
        self.resource_id = (resource_id or cfg.resource_id or "seed-icl-2.0").strip()
        self.model = (model or cfg.model or "seed-tts-2.0-standard").strip()
        self.uid = uid
        self._client = client
        if not self.cfg.api_key:
            raise RuntimeError(
                "缺少豆包密钥：设置环境变量 DOUBAO_API_KEY，或写进 secrets.toml 的 [doubao].api_key"
            )
        if not self.voice_id:
            raise RuntimeError(
                "缺少豆包音色：--voice-id / config/live.json 的 voice_id（音色复刻需同账号）"
            )

    # -- httpx 客户端延迟创建：只测 payload 构造时不需要装 httpx
    @property
    def client(self):
        if self._client is None:
            import httpx

            self._client = httpx.Client(timeout=60.0)
        return self._client

    def _headers(self) -> dict:
        return {
            "X-Api-Key": self.cfg.api_key,
            "X-Api-Resource-Id": self.resource_id,
            "Content-Type": "application/json",
        }

    def _payload(self, text: str) -> dict:
        return {
            "user": {"uid": self.uid},
            "req_params": {
                "text": text,
                "speaker": self.voice_id,
                "model": self.model,
                "audio_params": {
                    "format": "pcm",
                    "sample_rate": int(self.cfg.sample_rate or 24000),
                },
            },
        }

    def _pcm_from_event(self, obj: dict) -> bytes:
        """把一行响应 JSON 变成 PCM 块；错误码抛 RuntimeError。"""
        if not isinstance(obj, dict):
            return b""
        code = obj.get("code")
        if code is not None:
            try:
                code_i = int(code)
            except (TypeError, ValueError):
                code_i = -1
            if code_i not in self.OK_CODES:
                raise RuntimeError(f"豆包 v3 TTS 返回错误 {code}: {obj.get('message') or obj}")
        data = obj.get("data")
        if not isinstance(data, str) or not data:
            return b""
        try:
            return base64.b64decode(data)
        except (binascii.Error, ValueError):
            return b""

    def synth(self, text: str) -> Iterator[bytes]:
        payload = self._payload(text)
        with self.client.stream("POST", self.URL, headers=self._headers(), json=payload) as r:
            if r.status_code != 200:
                body = r.read().decode("utf-8", "replace")[:300]
                raise RuntimeError(f"豆包 v3 TTS HTTP {r.status_code}: {body}")
            for raw in r.iter_lines():
                if not raw:
                    continue
                line = raw.strip()
                if line.startswith("data:"):      # 兼容 SSE 包装
                    line = line[5:].strip()
                if line in ("", "[DONE]"):
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                pcm = self._pcm_from_event(obj)
                if pcm:
                    yield pcm

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------- 播放队列

class SpeechQueue:
    """台词队列：priority=True 插到队首，弹幕回复不会被排队中的解说堵住。

    · 满队列时普通台词丢弃（直播里少说一句比延迟好）；
    · 优先台词满队列时挤掉队尾最不着急的一句，保证弹幕必被回；
    · close() 后 get() 返回 None，播放线程据此退出。
    """

    def __init__(self, maxsize: int = 6) -> None:
        self.maxsize = max(1, int(maxsize))
        self._items: collections.deque[str] = collections.deque()
        self._cond = threading.Condition()
        self._closed = False

    def put(self, text: str, priority: bool = False) -> bool:
        text = (text or "").strip()
        if not text:
            return False
        with self._cond:
            if self._closed:
                return False
            if len(self._items) >= self.maxsize:
                if not priority:
                    return False
                self._items.pop()            # 挤掉队尾
            if priority:
                self._items.appendleft(text)
            else:
                self._items.append(text)
            self._cond.notify()
            return True

    def get(self, timeout: float = 0.5) -> str | None:
        """取一条：超时抛 queue.Empty；已 close 返回 None。"""
        deadline = time.monotonic() + max(0.0, timeout)
        with self._cond:
            while True:
                if self._items:
                    return self._items.popleft()
                if self._closed:
                    return None
                remain = deadline - time.monotonic()
                if remain <= 0:
                    raise queue.Empty
                self._cond.wait(remain)

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    @property
    def closed(self) -> bool:
        return self._closed

    def qsize(self) -> int:
        with self._cond:
            return len(self._items)

    def __len__(self) -> int:
        return self.qsize()


class Voice:
    def __init__(
        self,
        provider: str,
        voice_id: str,
        sample_rate: int = 24000,
        device: str | int | None = None,
        speed: float = 1.1,
        volume: float = 1.0,
        max_queue: int = 6,
        min_interval: float = 0.0,
        resource_id: str = "",
        model: str = "",
        avatar=None,
        renderer: str = "auto",
        plugin_api: str = "",
        autostart: bool = True,
    ) -> None:
        from voice_config import load_provider_config

        cfg = load_provider_config(provider)
        cfg.sample_rate = int(sample_rate)
        name = (provider or "").strip().lower()
        if name == "doubao":
            self.provider: TTSProvider = DoubaoV3Provider(
                cfg, voice_id, resource_id=resource_id, model=model
            )
        elif name in ("doubao_v1", "doubao-v1"):
            self.provider = DoubaoProvider(cfg, voice_id, speed)
        elif name == "minimax":
            if not cfg.api_key:
                raise RuntimeError("缺少 MiniMax 密钥：设置 MINIMAX_API_KEY 或写进 secrets.toml")
            self.provider = MiniMaxProvider(cfg, voice_id, speed)
        else:
            raise ValueError(f"未知 TTS 提供方: {provider}（可选 doubao / doubao_v1 / minimax）")

        self.provider_name = name
        self.sample_rate = int(sample_rate)
        self.device = resolve_output_device(device)
        self.volume = max(0.1, float(volume or 1.0))
        self.min_interval = min_interval   # 两次请求的最小间隔，防撞 RPM
        self._last_req = 0.0
        self.last_end = 0.0                # 上一句播完的时刻（弹幕调度用它判断安静了没）
        self._speaking = False
        self._q = SpeechQueue(max_queue)
        self._stop = threading.Event()
        # 渲染目标：plugin = 大肥鱼桌宠（默认，Cubism 5 原生）；
        #           web    = 旧网页播放器（只适合 Cubism 4 模型）
        want = (renderer or "auto").strip().lower()
        self.plugin = None
        if want in ("auto", "plugin") and PetBridge is not None:
            pb = PetBridge(plugin_api or None)
            if pb.available and pb.ping():
                self.plugin = pb
                self.renderer = "plugin"
            elif want == "plugin":
                log("桌宠插件不可用，回退网页渲染：%s", pb.error or "未启动")
                self.renderer = "web"
            else:
                self.renderer = "web"
        else:
            self.renderer = "web"
        if self.renderer == "plugin":
            self.avatar = None
            log("形象渲染：大肥鱼桌宠插件（%s）", self.plugin.url if self.plugin else "")
        else:
            self.avatar = avatar if avatar is not None else (AvatarBridge() if AvatarBridge is not None else None)
            log("形象渲染：网页播放器（旧方案）")
        self._worker = threading.Thread(target=self._run, daemon=True, name="voice-player")
        if autostart:
            self._worker.start()
        log("TTS 就绪 provider=%s voice=%s sr=%d volume=%.2f", name, voice_id, sample_rate, self.volume)

    @property
    def busy(self) -> bool:
        """TTS 还有台词没播完（弹幕回复用它判断要不要插嘴）。"""
        try:
            return self._q.qsize() > 0 or self._speaking
        except Exception:  # noqa: BLE001
            return False

    # -- 对外：只入队，永不阻塞主循环
    def say(self, text: str, emotion: str = "", priority: bool = False) -> None:
        text = normalize_for_tts(text)
        if not text:
            return
        if len(text) > MAX_UTTERANCE:
            text = _cut(text, MAX_UTTERANCE)
        emotion = (emotion or "").strip()
        if self.renderer == "plugin" and emotion:
            # 把情绪换成插件身体说明里的表情词，跟台词一起交给 /say
            text = (EMOTION_CUES.get(emotion, "") + text).strip()
        if not self._q.put(text, priority=priority):
            log("说话队列满了，丢掉一句：%s", text[:20])
            return
        if emotion and self.renderer != "plugin" and self.avatar is not None:
            try:
                self.avatar.emotion(emotion)
            except Exception:  # noqa: BLE001
                pass

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                text = self._q.get(0.5)
            except queue.Empty:
                continue
            if text is None:
                break
            try:
                self._speak(text)
            except Exception as e:  # noqa: BLE001
                log("合成/播放失败：%s", e)
                self._speaking = False
                self.last_end = time.time()

    def _apply_volume(self, pcm: bytes) -> bytes:
        """音量增益 + tanh 软限幅。

        小音量近似线性放大，大音量被 tanh 压住，不会硬削顶爆音。
        volume≈1.0 时原样返回（也顺手省掉一次 numpy 转换）。
        """
        g = self.volume
        if not pcm or abs(g - 1.0) < 1e-3:
            return pcm
        try:
            import numpy as np

            x = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
            y = np.tanh(x * g)
            return (y * 32767.0).astype("<i2").tobytes()
        except Exception:  # noqa: BLE001
            return pcm

    def _reload_volume(self) -> None:
        """读控制台滑块的实时音量（0.5~4.0）；没有/读挂了就沿用当前值。"""
        try:
            with open(VOLUME_FILE, encoding="utf-8") as f:
                value = float((json.load(f) or {}).get("volume"))
        except (OSError, ValueError, TypeError):
            return
        if value > 0:
            self.volume = max(0.5, min(4.0, value))

    def _speak_plugin(self, text: str) -> None:
        """插件模式：整句 PCM 合成成 wav，交给桌宠插件播放 + 对口型。"""
        self._speaking = True
        self._reload_volume()
        wait = self.min_interval - (time.monotonic() - self._last_req)
        if wait > 0:
            time.sleep(wait)
        self._last_req = time.monotonic()
        try:
            pcm = bytearray()
            for chunk in self.provider.synth(text):
                if self._stop.is_set():
                    break
                pcm.extend(self._apply_volume(chunk))
            if not pcm:
                log("插件模式：TTS 没有返回音频")
                return
            wav_path = self._write_wav(bytes(pcm))
            ok = self.plugin.say(text, wav_path, emotion="")
            if not ok:
                log("插件没有说话：%s", text[:20])
            self.last_end = time.time()
        finally:
            self._speaking = False

    def _write_wav(self, pcm: bytes) -> Path:
        TTS_WAV_DIR.mkdir(parents=True, exist_ok=True)
        path = TTS_WAV_DIR / f"tts-{int(time.time() * 1000)}-{threading.get_ident()}.wav"
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.sample_rate)
            w.writeframes(pcm)
        # 只留最近 200 句，避免日志目录无限长
        try:
            files = sorted(TTS_WAV_DIR.glob("tts-*.wav"), key=lambda p: p.stat().st_mtime)
            for old in files[:-200]:
                old.unlink(missing_ok=True)
        except OSError:
            pass
        return path

    def _speak(self, text: str) -> None:
        if self.renderer == "plugin" and self.plugin is not None:
            return self._speak_plugin(text)
        import sounddevice as sd

        self._speaking = True
        self._reload_volume()

        # 节流：防 RPM 限流（MiniMax 免费 10 RPM ≈ 6 秒一次）
        wait = self.min_interval - (time.monotonic() - self._last_req)
        if wait > 0:
            time.sleep(wait)
        self._last_req = time.monotonic()

        stream = None
        try:
            stream = sd.RawOutputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="int16",
                device=self.device,
            )
            stream.start()
            # 字幕：这句话一开始就写进 state.json，页面在嘴边弹气泡（播完 silence() 收起来）
            if self.avatar is not None:
                try:
                    self.avatar.speech(text)
                except Exception:  # noqa: BLE001
                    pass
            gain = 3.2          # 口型增益：人声 RMS 一般 0.02~0.25
            try:
                for pcm in self.provider.synth(text):
                    if self._stop.is_set():
                        break
                    pcm = self._apply_volume(pcm)
                    stream.write(pcm)      # 边合成边播，首包一到就出声
                    if self.avatar is not None and rms_of_pcm16 is not None:
                        try:
                            level = min(1.0, rms_of_pcm16(pcm) * gain)
                            self.avatar.level(level)
                        except Exception:  # noqa: BLE001
                            pass
            finally:
                try:
                    stream.stop()
                    stream.close()
                except Exception:  # noqa: BLE001
                    pass
                stream = None
                if self.avatar is not None:
                    try:
                        self.avatar.silence()
                    except Exception:  # noqa: BLE001
                        pass
        finally:
            self._speaking = False
            self.last_end = time.time()

    def close(self) -> None:
        self._stop.set()
        if self.avatar is not None:
            try:
                self.avatar.silence()
            except Exception:  # noqa: BLE001
                pass
        if self.plugin is not None:
            self.plugin.close()
        self._q.close()
        if self._worker.is_alive():
            self._worker.join(timeout=3)
        try:
            self.provider.close()
        except Exception:  # noqa: BLE001
            pass


def _cut(text: str, limit: int) -> str:
    cut = max(text.rfind("。"), text.rfind("！"), text.rfind("？"), text.rfind("，"))
    return text[: cut + 1] if 6 < cut <= limit else text[:limit]


__all__ = [
    "Voice",
    "SpeechQueue",
    "TTSProvider",
    "DoubaoV3Provider",
    "DoubaoProvider",
    "MiniMaxProvider",
    "ProviderConfig",
    "normalize_for_tts",
    "split_lines",
    "resolve_output_device",
    "MAX_UTTERANCE",
]
