#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B站直播弹幕：读取 → 挑话 → DeepSeek 回复 → TTS → Live2D 表情。

两个类：
  DanmakuReader —— 后台线程连直播间，把弹幕和「进房」事件抛给回调
  DanmakuChat   —— 队列 + 冷却 + 优先级 + 记忆，决定什么时候说什么

设计原则：
  · 游戏解说优先：TTS 队列忙的时候不插嘴（voice.busy）
  · 弹幕不丢：没到冷却 / 嘴忙时留在缓冲区，最多留 3 分钟
  · 欢迎有兜底：模型挂了也要说出欢迎语
  · 打赏指挥是可选模块：只有 bot/sts2/runtime/ 存在时才写 run_target.json
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from persona import WELCOME_TAIL

__all__ = ["DanmakuReader", "DanmakuChat"]

_REPLY_HINTS = ("?", "？", "吗", "呢", "怎么", "为什么", "是不是", "什么", "多久", "哪")
_NAME_HINTS = ("鲸", "主播", "女仆", "肥鱼")

# 匿名读弹幕时 B 站会把昵称打码（比如 bili76533315470）。给了登录态就是真昵称。
_CRED_FIELDS = ("sessdata", "bili_jct", "buvid3", "dedeuserid")

# 可选模块「自动打塔」的指挥文件：bot/sts2/runtime/run_target.json。
# 没装这个模块（目录不存在）时静默跳过，不影响弹幕回复。
_RUN_TARGET_DIR = Path(__file__).resolve().parent / "sts2" / "runtime"


def _credential_from_env() -> Optional[dict]:
    """登录态来源（优先级从高到低）：

    1. 环境变量 BILI_CREDENTIAL_JSON 指向的 json 文件；
    2. 环境变量 SESSDATA / BILI_JCT / BUVID3 / DEDEUSERID；
    3. secrets.toml 的 [bilibili] 段（对应 config/config.example.toml 里的模板）。

    都没有就返回 None，走匿名连接（昵称会被 B 站打码）。
    """
    path = (os.environ.get("BILI_CREDENTIAL_JSON") or "").strip()
    if path:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("sessdata"):
                return {k: str(data.get(k) or "") for k in _CRED_FIELDS}
        except (OSError, ValueError):
            pass
    sess = (os.environ.get("SESSDATA") or "").strip()
    if sess:
        return {
            "sessdata": sess,
            "bili_jct": (os.environ.get("BILI_JCT") or "").strip(),
            "buvid3": (os.environ.get("BUVID3") or "").strip(),
            "dedeuserid": (os.environ.get("DEDEUSERID") or "").strip(),
        }
    # 回退：按 config/config.example.toml 填进 secrets.toml 的 [bilibili]
    try:
        from voice_config import get_secret
    except Exception:      # noqa: BLE001
        return None
    sess = get_secret("bilibili", "sessdata", "SESSDATA")
    if not sess:
        return None
    return {
        "sessdata": sess,
        "bili_jct": get_secret("bilibili", "bili_jct", "BILI_JCT"),
        "buvid3": get_secret("bilibili", "buvid3", "BUVID3"),
        "dedeuserid": get_secret("bilibili", "dedeuserid", "DEDEUSERID"),
    }


def _default_log(msg: str) -> None:
    """默认写 stderr —— 游戏里 stdout 是给 CommunicationMod 的协议通道，print 会被吞掉。"""
    try:
        print(msg, file=sys.stderr, flush=True)
    except Exception:      # noqa: BLE001
        pass


# ====================================================================== 读取

class DanmakuReader:
    """后台线程读弹幕。回调：on_danmaku(user, text) / on_enter(user, uid)。"""

    def __init__(self, room_id: int, on_danmaku: Callable[[str, str], None],
                 on_enter: Optional[Callable[[str, str], None]] = None,
                 credential: Optional[dict] = None,
                 on_paid: Optional[Callable[[str, str, str, int], None]] = None,
                 log: Callable[[str], None] = _default_log) -> None:
        self.room_id = int(room_id)
        self.on_danmaku = on_danmaku
        self.on_enter = on_enter
        self.on_paid = on_paid
        self.credential = credential or _credential_from_env()
        self.log = log
        if self.credential:
            self.log("[弹幕] 用登录态连接（能拿到真实昵称）")
        else:
            self.log("[弹幕] 匿名连接（昵称会被 B 站打码）")
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="danmaku-reader")
        self._dm = None
        self.connected = False

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    # -- 内部

    def _run(self) -> None:
        try:
            asyncio.run(self._main())
        except Exception as e:      # noqa: BLE001
            self.log(f"[弹幕] 读取线程退出：{type(e).__name__}: {e}")

    async def _main(self) -> None:
        from bilibili_api import live

        cred = None
        try:
            if self.credential:
                from bilibili_api import Credential
                c = self.credential
                cred = Credential(sessdata=c.get("sessdata", ""), bili_jct=c.get("bili_jct", ""),
                                  buvid3=c.get("buvid3", ""), dedeuserid=c.get("dedeuserid", ""))
        except Exception:      # noqa: BLE001
            cred = None

        async def on_danmaku(*args, **kwargs):
            text, user = self._extract(args, kwargs)
            if text:
                try:
                    self.on_danmaku(user, text)
                except Exception:      # noqa: BLE001
                    pass

        def _data(args, kwargs) -> dict:
            payload = args[0] if args else kwargs
            if isinstance(payload, (list, tuple)):
                payload = payload[0] if payload else {}
            if not isinstance(payload, dict):
                return {}
            data = payload.get("data")
            if isinstance(data, (list, tuple)):
                data = data[0] if data else {}
            return data if isinstance(data, dict) else payload

        async def on_gift(*args, **kwargs):
            """SEND_GIFT：礼物（付费）。"""
            d = _data(args, kwargs)
            user = str(d.get("uname") or "")
            gift = str(d.get("giftName") or d.get("gift_name") or "礼物")
            try:
                num = int(d.get("num") or 1)
            except (TypeError, ValueError):
                num = 1
            coin = d.get("total_coin") or d.get("price") or 0
            try:
                coin = int(coin)
            except (TypeError, ValueError):
                coin = 0
            if not user:
                return
            try:
                self.log(f"[打赏] {user} 送 {gift}×{num}")
                self.on_paid(user, "gift", f"{gift}×{num}", coin)
            except Exception:      # noqa: BLE001
                pass

        async def on_super_chat(*args, **kwargs):
            """SUPER_CHAT_MESSAGE：醒目留言（付费，带文字）。"""
            d = _data(args, kwargs)
            user = str(d.get("uname") or "")
            text = str(d.get("message") or "")
            try:
                price = int(d.get("price") or 0)
            except (TypeError, ValueError):
                price = 0
            if not user:
                return
            try:
                self.log(f"[打赏] {user} SC ¥{price}: {text[:30]}")
                self.on_paid(user, "sc", text, price)
            except Exception:      # noqa: BLE001
                pass

        async def on_interact(*args, **kwargs):
            """INTERACT_WORD / INTERACT_WORD_V2 = 进房、关注、分享。"""
            payload = args[0] if args else kwargs
            if isinstance(payload, (list, tuple)):
                payload = payload[0] if payload else {}
            data = payload.get("data") if isinstance(payload, dict) else None
            if isinstance(data, (list, tuple)):
                data = data[0] if data else {}
            if not isinstance(data, dict):
                return
            d = data.get("data") if isinstance(data.get("data"), dict) else data
            user, uid = "", ""

            if d.get("pb"):      # V2 是 protobuf，用官方解析器拿真实昵称
                try:
                    parsed = live.parse_interact_word_v2(base64.b64decode(d["pb"]))
                    if int(parsed.get("msg_type") or 0) != 1:      # 只要"进入直播间"
                        return
                    user = str(parsed.get("uname") or "")
                    info = parsed.get("user_info") or {}
                    if not user and isinstance(info.get("base"), dict):
                        user = str(info["base"].get("name") or "")
                except Exception as e:      # noqa: BLE001
                    self.log(f"[弹幕] 进房事件(V2)解析失败：{type(e).__name__}: {e}")
                    return
            if not user:
                msg_type = str(d.get("msg_type") or d.get("msgType") or "")
                if msg_type not in ("1", "enter", ""):
                    return
                user = str(d.get("uname") or "")
                uid = str(d.get("uid") or "")

            if user and self.on_enter:
                try:
                    self.on_enter(user, uid)
                except Exception:      # noqa: BLE001
                    pass

        attempt = 0
        while not self._stop.is_set():
            attempt += 1
            dm = live.LiveDanmaku(self.room_id, credential=cred) if cred else live.LiveDanmaku(self.room_id)
            self._dm = dm
            dm.on("DANMU_MSG")(on_danmaku)
            dm.on("INTERACT_WORD")(on_interact)
            dm.on("INTERACT_WORD_V2")(on_interact)
            if self.on_paid is not None:
                dm.on("SEND_GIFT")(on_gift)
                dm.on("SUPER_CHAT_MESSAGE")(on_super_chat)

            task = asyncio.create_task(dm.connect())
            established = False
            for _ in range(60):          # 最多等 15 秒
                await asyncio.sleep(0.25)
                if dm.get_status() == dm.STATUS_ESTABLISHED:
                    established = True
                    break
                if self._stop.is_set():
                    break
            if established:
                self.connected = True
                self.log(f"[弹幕] 已连上房间 {self.room_id}")
                while not self._stop.is_set() and dm.get_status() == dm.STATUS_ESTABLISHED:
                    await asyncio.sleep(1.0)
                self.log(f"[弹幕] 房间 {self.room_id} 连接断开，准备重连")
            else:
                self.log(f"[弹幕] 第 {attempt} 次连接没成功（房间 {self.room_id}），5 秒后重试")
            self.connected = False
            try:
                await dm.disconnect()
            except Exception:      # noqa: BLE001
                pass
            task.cancel()
            if not self._stop.is_set():
                await asyncio.sleep(5.0)

    @staticmethod
    def _extract(args, kwargs) -> tuple[str, str]:
        """兼容两种分发形状：直接给事件 dict，或 __ALL__ 的 {name, data:(event,)}。"""
        payload = args[0] if args else kwargs
        if isinstance(payload, (list, tuple)):
            payload = payload[0] if payload else {}
        if not isinstance(payload, dict):
            return "", ""
        data = payload.get("data")
        if isinstance(data, (list, tuple)):
            data = data[0] if data else {}
        if not isinstance(data, dict):
            data = payload

        info = data.get("info") or {}
        text = ""
        if isinstance(info, (list, tuple)) and len(info) > 1:
            text = str(info[1] or "")
        user = ""
        if isinstance(info, (list, tuple)) and len(info) > 2 and isinstance(info[2], (list, tuple)):
            user = str(info[2][0] if info[2] else "")
        if not text:
            text = str(data.get("msg") or data.get("text") or "")
        if not user:
            user = str(data.get("uname") or "")
        return text.strip(), user.strip()


# ====================================================================== 回复

class DanmakuChat:
    """弹幕回复调度：冷却、优先级、记忆、欢迎。"""

    def __init__(self, voice, brain, interval: float = 25.0,
                 state_provider: Optional[Callable[[], str]] = None,
                 memory=None,
                 config_provider: Optional[Callable[[], dict]] = None,
                 log: Callable[[str], None] = _default_log) -> None:
        self.voice = voice
        self.brain = brain
        self.interval = float(interval)
        self.state_provider = state_provider
        self.memory = memory
        self.config_provider = config_provider
        self.log = log
        self._q: "queue.Queue[tuple[float, str, str]]" = queue.Queue(maxsize=200)
        self._welcome_q: "queue.Queue[tuple[float, str, str]]" = queue.Queue(maxsize=50)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="danmaku-chat")
        # 注意：不能在这里放 time.time()。那会让启动后的第一条弹幕白等一个
        # interval（25 秒）—— 实测就是「发完弹幕 20 多秒才回」的主因之一。
        self._last_reply = 0.0
        self._last_welcome = 0.0
        self.welcome_interval = 8.0
        self._last_user: dict[str, float] = {}
        self.replied = 0

    # -- 对外

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def feed_enter(self, user: str, uid: str = "") -> None:
        """有人进直播间：排队等一句欢迎。"""
        if not user:
            return
        try:
            self.log(f"[进房] {user}")
        except Exception:      # noqa: BLE001
            pass
        try:
            self._welcome_q.put_nowait((time.time(), user, uid))
        except queue.Full:
            try:
                self._welcome_q.get_nowait()
                self._welcome_q.put_nowait((time.time(), user, uid))
            except Exception:      # noqa: BLE001
                pass

    def feed(self, user: str, text: str, paid: bool = False, meta: str = "") -> None:
        text = (text or "").strip()
        if not text or len(text) > 200:
            return
        try:
            self.log(f"[收到{'(打赏)' if paid else ''}] {user}: {text[:40]}")
        except Exception:      # noqa: BLE001
            pass
        if paid:
            self._paid_command(user, text, meta)
        if self.memory is not None:
            try:
                self.memory.observe(user, text)
            except Exception:      # noqa: BLE001
                pass
        try:
            self._q.put_nowait((time.time(), user, text))
        except queue.Full:
            try:
                self._q.get_nowait()
                self._q.put_nowait((time.time(), user, text))
            except Exception:      # noqa: BLE001
                pass

    def feed_paid(self, user: str, kind: str, text: str, price: int = 0) -> None:
        """打赏回调：SC / 礼物。

        打赏的弹幕可以「指挥」——目前支持指定下一局角色；普通弹幕只回复。
        """
        meta = f"{kind}¥{price}" if price else kind
        if text:
            self.feed(user, text, paid=True, meta=meta)
        else:
            # 纯礼物没文字：也走一次指挥解析（礼物名里可能带角色名），并回一句
            self._paid_command(user, "", meta)
            try:
                self._q.put_nowait((time.time(), user, f"送了我{kind}，说句谢谢"))
            except queue.Full:
                pass

    # -- 打赏指挥（可选模块 sts2）

    CHARACTER_ALIASES = {
        "ironclad": "IRONCLAD", "铁甲战士": "IRONCLAD", "战士": "IRONCLAD",
        "silent": "SILENT", "静默猎手": "SILENT", "猎手": "SILENT",
        "regent": "REGENT", "摄政王": "REGENT", "君主": "REGENT",
        "necrobinder": "NECROBINDER", "亡灵契约师": "NECROBINDER", "亡灵": "NECROBINDER",
        "defect": "DEFECT", "故障机器人": "DEFECT", "机器人": "DEFECT",
        "random": "RANDOM_CHARACTER", "随机": "RANDOM_CHARACTER",
    }

    def _paid_command(self, user: str, text: str, meta: str) -> None:
        low = (text or "").lower()
        picked = ""
        for alias, cid in self.CHARACTER_ALIASES.items():
            if alias in low:
                picked = cid
                break
        if not picked:
            return
        # 可选模块不在就静默：没有 sts2 的部署照样能直播
        if not _RUN_TARGET_DIR.is_dir():
            return
        target = {"character": picked, "by": f"{meta}:{user}", "ts": time.time()}
        try:
            path = _RUN_TARGET_DIR / "run_target.json"
            with open(path, "w", encoding="utf-8") as f:
                json.dump(target, f, ensure_ascii=False, indent=1)
            self.log(f"[打赏指挥] {user}（{meta}）→ 下一局角色 {picked}")
        except OSError as e:
            self.log(f"[打赏指挥] 写入失败：{e}")

    # -- 内部

    def _loop(self) -> None:
        last_beat = 0.0
        pending: list[tuple[float, str, str]] = []      # (时间, 用户, 内容)
        while not self._stop.is_set():
            if time.time() - last_beat >= 30:
                last_beat = time.time()
                # 配置热更新：改 danmaku.json 的间隔不用重启
                if self.config_provider is not None:
                    try:
                        cfg = self.config_provider() or {}
                        iv = float(cfg.get("reply_interval") or 0)
                        wv = float(cfg.get("welcome_interval") or 0)
                        if iv > 0 and abs(iv - self.interval) > 0.01:
                            self.log(f"[配置] 回复间隔 {self.interval:.0f}s → {iv:.0f}s")
                            self.interval = iv
                        if wv > 0 and abs(wv - self.welcome_interval) > 0.01:
                            self.log(f"[配置] 欢迎间隔 {self.welcome_interval:.0f}s → {wv:.0f}s")
                            self.welcome_interval = wv
                    except Exception:      # noqa: BLE001
                        pass
                try:
                    self.log(f"[心跳] 待回={len(pending)} 欢迎队列={self._welcome_q.qsize()} 已回={self.replied}")
                except Exception:      # noqa: BLE001
                    pass

            # 1) 新弹幕全部收进待回缓冲（先收走但不丢）
            while True:
                try:
                    pending.append(self._q.get_nowait())
                except queue.Empty:
                    break
            if not pending:
                try:
                    pending.append(self._q.get(timeout=0.3))
                except queue.Empty:
                    pass
            now = time.time()
            pending = [m for m in pending if now - m[0] <= 180]     # 3 分钟前的不回了

            # 2) 欢迎优先
            if (not self._welcome_q.empty()
                    and now - self._last_welcome >= self.welcome_interval
                    and self._voice_idle()
                    and self._quiet_for(3.0)):
                item = None
                while True:
                    try:
                        item = self._welcome_q.get_nowait()
                    except queue.Empty:
                        break
                    if now - item[0] <= 90:        # 进房超过 1 分半就不提了
                        break
                    item = None
                if item:
                    self._do_welcome(item[1], item[2])
                    continue

            # 3) 普通回复：冷却到了 + 嘴闲着，才从缓冲里挑一条
            if pending and now - self._last_reply >= self.interval and self._voice_idle():
                user, text = self._pick([(u, t) for (_, u, t) in pending])
                if not text:
                    time.sleep(0.2)
                    continue
                pending = [m for m in pending if not (m[1] == user and m[2] == text)]
                game_hint = ""
                if self.state_provider is not None:
                    try:
                        game_hint = self.state_provider() or ""
                    except Exception:      # noqa: BLE001
                        game_hint = ""
                memory_block = ""
                if self.memory is not None:
                    try:
                        memory_block = self.memory.context_for(user, text)
                    except Exception:      # noqa: BLE001
                        memory_block = ""
                try:
                    line, emotion = self.brain.reply(user, text, game_hint=game_hint,
                                                    memory_block=memory_block)
                except Exception as e:      # noqa: BLE001
                    self.log(f"[弹幕] DeepSeek 调用失败：{type(e).__name__}: {e}")
                    continue
                if not line:
                    continue
                self._last_reply = time.time()
                self._last_user[user] = time.time()
                self.replied += 1
                tag = f"（{emotion}）" if emotion else ""
                self.log(f"[弹幕] 回 @{user}：{line}{tag}")
                try:
                    self._say(line, emotion)
                    if self.memory is not None:
                        self.memory.remember_reply(user, line, emotion)
                except Exception as e:      # noqa: BLE001
                    self.log(f"[弹幕] 送 TTS 失败：{e}")
                continue

            time.sleep(0.1)

    def _say(self, line: str, emotion: str) -> None:
        """弹幕回复走优先通道，别被排队中的游戏解说挡住。"""
        try:
            self.voice.say(line, emotion=emotion, priority=True)
        except TypeError:
            self.voice.say(line, emotion=emotion)

    def _do_welcome(self, user: str, uid: str) -> None:
        line, emotion = "", ""
        try:
            line, emotion = self.brain.welcome(user, uid)
        except Exception as e:      # noqa: BLE001
            self.log(f"[弹幕] 欢迎语生成失败（用固定模板兜底）：{type(e).__name__}: {e}")
        if not line:
            line = f"欢迎{user}，{WELCOME_TAIL}"
            emotion = emotion or "开心闭眼笑"
        self._last_welcome = time.time()
        self.replied += 1
        self.log(f"[弹幕] 欢迎 {user}（ID {uid}）：{line}")
        try:
            self._say(line, emotion)
            if self.memory is not None:
                self.memory.remember_reply(user, line, emotion)
        except Exception as e:      # noqa: BLE001
            self.log(f"[弹幕] 送 TTS 失败：{e}")

    def _quiet_for(self, seconds: float) -> bool:
        """上一句播完后至少安静 seconds 秒（避免连着说）。"""
        try:
            return time.time() - float(getattr(self.voice, "last_end", 0.0) or 0.0) >= seconds
        except Exception:      # noqa: BLE001
            return True

    def _voice_idle(self) -> bool:
        """游戏解说优先：TTS 队列里还有东西就先别插嘴。"""
        try:
            return self.voice.busy is False
        except Exception:      # noqa: BLE001
            return True

    # 同一个人刚被回过之后，**只降权、不丢弃**。
    # 以前是「60 秒内直接 continue 掉」，直播间只有一个人在说话时，
    # 他发第二句就要干等到满 60 秒（实测 19:33:53 收到、19:34:26 才回）。
    _SAME_USER_COOLDOWN = 20.0

    def _pick(self, batch: list[tuple[str, str]]) -> tuple[str, str]:
        """问句 / 喊主播的优先，其次最新的；刚回过的人排到别人后面，但不丢。"""
        now = time.time()
        scored = []
        for i, (user, text) in enumerate(batch):
            score = 0
            if any(h in text for h in _REPLY_HINTS):
                score += 2
            if any(h in text for h in _NAME_HINTS):
                score += 3
            if now - self._last_user.get(user, 0) < self._SAME_USER_COOLDOWN:
                score -= 4          # 降权：别人有话说就先回别人；只有他说话时照样回
            scored.append((score, i, user, text))
        if not scored:
            return "", ""
        scored.sort(key=lambda x: (-x[0], -x[1]))
        return scored[0][2], scored[0][3]
