#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不接 bot，直接在页面上预览「字幕气泡 + 口型」。

    python avatar\\demo_say.py "这波我赌它不敢过来。"
    python avatar\\demo_say.py --emotion 开心闭眼笑 --hold 6 "谢谢大肥鱼的船！"

它每 33ms 往 <仓库根>/avatar/state.json 写一次 {text, level, emotion, seq}，
页面（URL 带 ?bridge=1）就会张嘴 + 在嘴边弹出这句话，写完自动收起来。
脚本不依赖机器人进程，也不需要任何密钥。

⚠️ 正式直播时别和 bot 同时跑：两边都在写同一个 state.json。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # avatar 的上一级 = 仓库根
STATE = ROOT / "avatar" / "state.json"


def write(payload: dict) -> None:
    # 唯一临时名：避免和别的演示脚本撞车
    tmp = f"{STATE}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        # Windows 上目标文件可能正好被 serve.py / 浏览器读着，os.replace 偶尔报
        # WinError 5（拒绝访问），这里重试几次，别让演示因为一次抢占就断掉。
        last: OSError | None = None
        for _ in range(40):
            try:
                os.replace(tmp, STATE)
                return
            except OSError as e:  # noqa: PERF203
                last = e
                time.sleep(0.005)
        raise last if last else OSError("replace failed")
    except OSError as e:  # noqa: BLE001
        try:
            os.unlink(tmp)
        except OSError:
            pass
        print(f"[demo] 写不了 {STATE}: {e}", file=sys.stderr)


def main() -> None:
    ap = argparse.ArgumentParser(description="在 Live2D 页面上预览字幕气泡")
    ap.add_argument("text", nargs="+", help="要「说」的台词（可以带空格）")
    ap.add_argument("--emotion", default="", help="顺便切个表情（委屈/生气/惊讶/普通/开心闭眼笑/害羞）")
    ap.add_argument("--hold", type=float, default=0.0, help="说多久（秒），默认按字数估")
    ap.add_argument("--seq", type=int, default=0, help="第几句，默认用当前时间戳")
    args = ap.parse_args()

    text = " ".join(args.text).strip()
    if not text:
        return
    hold = args.hold or max(2.6, len(text) / 5.2 + 0.8)
    seq = args.seq or int(time.time() * 1000) % 100000

    print(f"[demo] 说：{text}（{hold:.1f}s）→ {STATE}")
    t0 = time.monotonic()
    try:
        while True:
            t = time.monotonic() - t0
            if t >= hold:
                break
            # 简单的音节包络：起伏 + 抖一点，看着像在说话
            env = 0.06 + 0.72 * abs(math.sin(t * 9.5)) * (0.55 + 0.45 * abs(math.sin(t * 2.3)))
            write({
                "level": round(min(1.0, env), 4),
                "emotion": args.emotion if t < 0.05 else "",
                "motion": "",
                "text": text,
                "seq": seq,
                "ts": round(time.time(), 3),
            })
            time.sleep(0.033)
    except KeyboardInterrupt:
        pass
    finally:
        write({"level": 0.0, "emotion": "", "motion": "", "text": "", "seq": seq, "ts": round(time.time(), 3)})
        print("[demo] 说完，气泡已收起")


if __name__ == "__main__":
    main()
