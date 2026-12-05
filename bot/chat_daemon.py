#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只回弹幕、不打游戏。用来单独验证「弹幕 → DeepSeek → TTS → 形象」这条链。

用法（在仓库根执行）：
    python bot\\chat_daemon.py                      # 房间/音色/音量都从 config/live.json 来
    python bot\\chat_daemon.py --voice off          # 只连弹幕、只打印台词，不出声
    python bot\\chat_daemon.py --voice minimax --voice-id qiaopi_mengmei
    scripts\\run_chat.ps1                            # 效果同第一条（自动用 .venv）

配合：
    scripts\\run_avatar.ps1 开着，浏览器 / OBS 源带 ?bridge=1
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

from chat import ChatBrain
from danmaku import DanmakuChat, DanmakuReader
from memory import DanmakuMemory
from persona import WELCOME_TAIL
from voice_config import load_live_config, resolve_voice_id

ROOT = Path(__file__).resolve().parent.parent

# 同一个房间只允许一个聊天进程。旧的控制台窗口关掉后聊天进程会继续跑，
# 再开新控制台又起一个，就会变成「一条弹幕，两个人回、两个声音叠在一起」。
# 所以启动时先把上一个做掉（--no-kill-previous 可关）。
PID_FILE = ROOT / "bot" / "data" / "chat.pid"
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _kill_previous() -> None:
    """启动时结束上一个聊天进程（如果还活着），然后把自己的 pid 写进去。"""
    try:
        old = int(PID_FILE.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        old = 0
    if old and old != os.getpid():
        try:
            out = subprocess.run(["tasklist", "/FI", f"PID eq {old}", "/FO", "CSV", "/NH"],
                                 capture_output=True, text=True, timeout=5,
                                 creationflags=_NO_WINDOW)
            # 只杀 python 进程，避免 pid 被系统复用到别的程序上
            if "python" in (out.stdout or "").lower():
                subprocess.run(["taskkill", "/PID", str(old), "/F"], capture_output=True,
                               timeout=5, creationflags=_NO_WINDOW)
                print(f"[chat] 先结束了上一个聊天进程（pid {old}），否则两个进程会各回一遍", flush=True)
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        PID_FILE.parent.mkdir(parents=True, exist_ok=True)
        PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass


def _release_pid() -> None:
    try:
        if PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_FILE.unlink()
    except OSError:
        pass


class _FallbackBrain:
    """没有 DeepSeek 密钥时的兜底大脑。

    不调模型：欢迎语走固定模板（保证进房有声音），普通弹幕只记录不回复。
    这样即使密钥没填，弹幕链路也能完整跑起来、日志里能看到昵称，方便排障。
    """

    def __init__(self, reason: str = "") -> None:
        self.reason = reason
        self.persona_path = ""

    def welcome(self, user: str, uid: str = "") -> tuple[str, str]:
        return f"欢迎{user}，{WELCOME_TAIL}", "开心闭眼笑"

    def reply(self, user: str, text: str, game_hint: str = "",
              memory_block: str = "") -> tuple[str, str]:
        return "", ""


class _QuietVoice:
    """--voice off / TTS 起不来时的静音通道：台词只打印，不出声。"""

    def __init__(self) -> None:
        self.busy = False
        self.last_end = 0.0

    def say(self, text: str, emotion: str = "", priority: bool = False) -> None:
        tag = f"（{emotion}）" if emotion else ""
        print(f"[静音] {text}{tag}", flush=True)
        self.last_end = time.time()

    def close(self) -> None:
        pass


def _live_intervals() -> dict:
    """配置热更新：改 config/live.json 的间隔不用重启。"""
    live = load_live_config()
    return {
        "reply_interval": live.get("interval"),
        "welcome_interval": live.get("welcome_interval"),
    }


def build_parser() -> argparse.ArgumentParser:
    live = load_live_config()
    ap = argparse.ArgumentParser(
        description="B站弹幕 → DeepSeek → TTS → Live2D 的聊天守护进程（不玩游戏）",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("--room", type=int, default=int(live.get("room") or 0),
                    help="B站直播间号（默认读 config/live.json）")
    ap.add_argument("--voice", default=str(live.get("voice") or "doubao"),
                    choices=["doubao", "doubao_v1", "minimax", "off"],
                    help="TTS 提供方；off = 只打印不出声")
    ap.add_argument("--voice-id", default="",
                    help="音色 id；留空则读 config/live.json / secrets.toml")
    ap.add_argument("--persona", default="",
                    help="人设文件路径；留空读 config/persona.md（或环境变量 LIVE_PERSONA_FILE）")
    ap.add_argument("--audio-device", default=str(live.get("audio_device") or "") or None,
                    help="播放设备名或索引；留空用系统默认（OBS 一般填 VB-Cable）")
    ap.add_argument("--volume", type=float, default=float(live.get("volume") or 1.0),
                    help="TTS 音量增益（1.0=原始，直播默认 2.96）")
    ap.add_argument("--renderer", default=str((live.get("avatar") or {}).get("renderer") or "plugin"),
                    choices=["plugin", "web", "auto"],
                    help="形象渲染：plugin=大肥鱼桌宠（默认），web=旧网页播放器，auto=优先插件")
    ap.add_argument("--plugin-api", default=str((live.get("avatar") or {}).get("plugin_api") or ""),
                    help="大肥鱼插件 api.json 路径；留空用 %%USERPROFILE%%\\大肥鱼插件\\api.json")
    ap.add_argument("--interval", type=float, default=float(live.get("interval") or 25.0),
                    help="普通弹幕回复最小间隔（秒）")
    ap.add_argument("--welcome-interval", type=float,
                    default=float(live.get("welcome_interval") or 8.0),
                    help="欢迎语最小间隔（秒）")
    ap.add_argument("--no-kill-previous", action="store_true",
                    help="不结束上一个聊天进程（默认会先结束，避免两个声音叠在一起）")
    return ap


def main() -> int:
    live = load_live_config()
    ap = build_parser()
    args = ap.parse_args()
    if args.room <= 0:
        ap.error("没有房间号：给它 --room 11235120，或在 config/live.json 里填 room")

    if not args.no_kill_previous:
        _kill_previous()

    voice = None
    if args.voice != "off":
        try:
            from voice import Voice

            voice = Voice(
                provider=args.voice,
                voice_id=resolve_voice_id(args.voice, args.voice_id),
                device=args.audio_device,
                volume=args.volume,
                max_queue=6,
                resource_id=str(live.get("resource_id") or ""),
                model=str(live.get("model") or ""),
                renderer=args.renderer,
                plugin_api=args.plugin_api,
            )
        except Exception as e:  # noqa: BLE001
            print(f"[chat] TTS 初始化失败：{type(e).__name__}: {e}", flush=True)
            print("[chat] 以静音模式继续：台词只打印到日志（修好密钥后重开）", flush=True)
    if voice is None:
        voice = _QuietVoice()

    try:
        brain = ChatBrain(persona_path=args.persona or None)
    except Exception as e:  # noqa: BLE001
        print(f"[chat] DeepSeek 不可用：{e}", file=sys.stderr, flush=True)
        print("[chat] 用兜底大脑继续：欢迎语固定模板，普通弹幕只记录不回复",
              file=sys.stderr, flush=True)
        brain = _FallbackBrain(str(e))

    memory = DanmakuMemory()
    chat = DanmakuChat(voice=voice, brain=brain, interval=args.interval, memory=memory,
                       config_provider=_live_intervals)
    chat.welcome_interval = args.welcome_interval
    reader = DanmakuReader(args.room, on_danmaku=chat.feed, on_paid=chat.feed_paid,
                           on_enter=chat.feed_enter)
    reader.start()
    chat.start()
    persona_hint = str(brain.persona_path or "config/persona.md")
    print(f"[chat] 房间 {args.room}  语音={args.voice}  人设={persona_hint}", flush=True)
    print("[chat] Ctrl+C 退出", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[chat] 收工", flush=True)
    finally:
        reader.stop()
        chat.stop()
        memory.save()
        if hasattr(voice, "close"):
            voice.close()
        _release_pid()
    return 0


if __name__ == "__main__":
    sys.exit(main())
