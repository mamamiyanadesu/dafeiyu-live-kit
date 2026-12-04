#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用豆包（火山）v3 单向流生成示范 mp3。

密钥只从环境变量或 secrets.toml 读，不会写进任何文件：

    $env:DOUBAO_API_KEY = "..."
    python tools/make_doubao_demo.py --text "关注肥鱼喵，关注肥鱼谢谢喵" ^
        --out samples/doubao/doubao_test.mp3

批量（清单 JSON 是 {文件名: 台词}）：

    python tools/make_doubao_demo.py --manifest samples/doubao/demos.json ^
        --out-dir samples/doubao

只检查参数、不发请求（不需要密钥）：

    python tools/make_doubao_demo.py --text "你好" --out demo.mp3 --dry-run

接口：POST https://openspeech.bytedance.com/api/v3/tts/unidirectional
响应逐行 JSON，data 是 base64 音频块；本脚本按 mp3 申请、原样落盘。
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
OK_CODES = (0, 20000000)


def load_api_key() -> str:
    """环境变量 DOUBAO_API_KEY > secrets.toml 的 [doubao].api_key。"""
    key = (os.environ.get("DOUBAO_API_KEY") or "").strip()
    if key:
        return key
    try:
        import tomllib
    except ModuleNotFoundError:
        return ""
    for path in (ROOT / "secrets.toml", ROOT / "bot" / "secrets.toml"):
        if not path.exists():
            continue
        try:
            with path.open("rb") as f:
                data = tomllib.load(f)
        except (OSError, ValueError):
            continue
        block = data.get("doubao") or {}
        key = str(block.get("api_key") or "").strip() if isinstance(block, dict) else ""
        if key:
            return key
    return ""


def build_payload(text: str, voice_id: str, model: str, resource_id: str,
                  uid: str, fmt: str, sample_rate: int, language: str) -> dict:
    req = {
        "text": text,
        "speaker": voice_id,
        "model": model,
        "audio_params": {"format": fmt, "sample_rate": sample_rate},
    }
    if language:
        # ⚠️ v3 的 additions 必须是「JSON 字符串」，不能直接传对象：
        # 传对象会报 55000000 "cannot unmarshal object ... additions of type string"。
        req["additions"] = json.dumps({"explicit_language": language}, ensure_ascii=False)
    return {"user": {"uid": uid}, "req_params": req}


def synth(text: str, out: Path, *, api_key: str, voice_id: str, model: str,
          resource_id: str, uid: str, fmt: str, sample_rate: int, language: str) -> int:
    try:
        import httpx
    except ModuleNotFoundError:
        print("[错误] 缺 httpx：pip install httpx（或先跑 scripts\\install.ps1）", file=sys.stderr)
        return 2

    headers = {
        "X-Api-Key": api_key,
        "X-Api-Resource-Id": resource_id,
        "Content-Type": "application/json",
    }
    payload = build_payload(text, voice_id, model, resource_id, uid, fmt, sample_rate, language)

    audio = bytearray()
    errors = 0
    with httpx.stream("POST", URL, headers=headers, json=payload, timeout=60.0) as resp:
        print(f"HTTP={resp.status_code} RESOURCE={resource_id} "
              f"LOGID={resp.headers.get('X-Tt-Logid')}", flush=True)
        if resp.status_code != 200:
            print(resp.read().decode("utf-8", "replace")[:1000], file=sys.stderr)
            return 2
        for line in resp.iter_lines():
            line = (line or "").strip()
            if not line:
                continue
            if line.startswith("data:"):
                line = line[5:].strip()
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            code = obj.get("code")
            if code is not None:
                try:
                    code_i = int(code)
                except (TypeError, ValueError):
                    code_i = -1
                if code_i not in OK_CODES:
                    errors += 1
                    print("ERR=" + json.dumps(obj, ensure_ascii=False)[:300], file=sys.stderr)
            data = obj.get("data")
            if isinstance(data, str) and data:
                audio.extend(base64.b64decode(data))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(bytes(audio))
    print(f"BYTES={len(audio)} OUT={out}", flush=True)
    if not audio:
        print("[错误] 没拿到音频：检查音色 id 是否和 API Key 同账号", file=sys.stderr)
        return 3
    return 0 if errors == 0 else 3


def main() -> int:
    ap = argparse.ArgumentParser(description="用豆包 v3 单向流生成示范 mp3（读 env / secrets.toml）")
    ap.add_argument("--text", default="", help="要合成的台词")
    ap.add_argument("--text-file", default="", help="台词文件（UTF-8，取全文）")
    ap.add_argument("--manifest", default="", help="批量清单 JSON：{输出文件名: 台词}")
    ap.add_argument("--out", default="", help="单条输出路径（.mp3）")
    ap.add_argument("--out-dir", default=str(ROOT / "samples" / "doubao"),
                    help="批量输出目录（默认 samples/doubao）")
    ap.add_argument("--voice-id", default=os.environ.get("DOUBAO_VOICE_ID", "S_xIJN9WRi2"))
    ap.add_argument("--resource", default=os.environ.get("DOUBAO_RESOURCE_ID", "seed-icl-2.0"),
                    help="seed-icl-2.0（音色复刻）或 seed-tts-2.0")
    ap.add_argument("--model", default=os.environ.get("DOUBAO_TTS_MODEL", "seed-tts-2.0-standard"))
    ap.add_argument("--uid", default="dafeiyu-live-kit")
    ap.add_argument("--format", default="mp3", choices=["mp3", "pcm", "wav", "ogg_opus"])
    ap.add_argument("--sample-rate", type=int, default=24000)
    ap.add_argument("--language", default="zh", help="显式语言，传空串关闭")
    ap.add_argument("--dry-run", action="store_true", help="只打印请求体，不发网络请求")
    args = ap.parse_args()

    # 收集任务：[(输出路径, 台词)]
    jobs: list[tuple[Path, str]] = []
    if args.manifest:
        try:
            manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"[错误] 读不了清单 {args.manifest}：{e}", file=sys.stderr)
            return 2
        if not isinstance(manifest, dict) or not manifest:
            print("[错误] 清单必须是 {文件名: 台词} 的 JSON 对象", file=sys.stderr)
            return 2
        out_dir = Path(args.out_dir)
        for name, text in manifest.items():
            text = str(text or "").strip()
            if not text:
                continue
            jobs.append((out_dir / str(name), text))
    else:
        text = args.text.strip()
        if not text and args.text_file:
            try:
                text = Path(args.text_file).read_text(encoding="utf-8").strip()
            except OSError as e:
                print(f"[错误] 读不了台词文件 {args.text_file}：{e}", file=sys.stderr)
                return 2
        if not text:
            print("[错误] 给 --text / --text-file / --manifest 之一", file=sys.stderr)
            return 2
        out = Path(args.out) if args.out else ROOT / "samples" / "doubao" / "doubao_demo.mp3"
        jobs.append((out, text))

    if args.dry_run:
        for out, text in jobs:
            payload = build_payload(text, args.voice_id, args.model, args.resource,
                                    args.uid, args.format, args.sample_rate, args.language)
            print(f"DRY-RUN out={out}")
            print(json.dumps(payload, ensure_ascii=False))
        return 0

    api_key = load_api_key()
    if not api_key:
        print("[错误] 没有 DOUBAO_API_KEY：设置环境变量，或写进 secrets.toml 的 [doubao].api_key",
              file=sys.stderr)
        return 2

    failed = 0
    for out, text in jobs:
        print(f"[..] {len(text)} 字 -> {out}", flush=True)
        code = synth(
            text, out,
            api_key=api_key,
            voice_id=args.voice_id,
            model=args.model,
            resource_id=args.resource,
            uid=args.uid,
            fmt=args.format,
            sample_rate=args.sample_rate,
            language=args.language,
        )
        if code != 0:
            failed += 1
    return 0 if failed == 0 else 3


if __name__ == "__main__":
    sys.exit(main())
