#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""给「大肥鱼（DeepSeek-chan）」模型生成网页播放器用的 model3.json。

原版 `大肥鱼.model3.json` 是 VTube Studio 用的：贴图/moc3/物理都在，但没有
`Expressions` 和 `Motions` 引用（表情在 Exp3/、待机动作在 Animation/，靠
.vtube.json 配置）。网页播放器（pixi-live2d-display）只认 model3.json 里的
引用，所以这里生成一个 **不修改原文件** 的 web 版配置：

    avatar/model/DaFeiYu/大肥鱼.web.model3.json

表情映射（与 bot 的六个情绪一一对应）：
    委屈        -> Exp3/流泪.exp3.json
    生气        -> Exp3/黑脸.exp3.json
    惊讶        -> Exp3/圈圈眼.exp3.json
    普通        -> web/普通.exp3.json（空表情，用于恢复）
    开心闭眼笑  -> Exp3/＞＜.exp3.json
    害羞        -> Exp3/脸红.exp3.json

用法：
    python tools/make_web_model.py
    python tools/make_web_model.py --model-dir avatar/model/DaFeiYu
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_DIR = ROOT / "avatar" / "model" / "DaFeiYu"
DEFAULT_OUT = "大肥鱼.web.model3.json"

# 情绪 -> exp3 文件。名字必须与 bot/persona.py 的 EMOTIONS 一致。
EMOTION_FILES = [
    ("委屈", "Exp3/流泪.exp3.json"),
    ("生气", "Exp3/黑脸.exp3.json"),
    ("惊讶", "Exp3/圈圈眼.exp3.json"),
    ("普通", "web/普通.exp3.json"),
    ("开心闭眼笑", "Exp3/＞＜.exp3.json"),
    ("害羞", "Exp3/脸红.exp3.json"),
]

# 待机动作：模型自带的 IDLE.motion3.json
IDLE_MOTION = "Animation/IDLE.motion3.json"


def make_web_model(model_dir: Path, out_name: str) -> Path:
    src = model_dir / "大肥鱼.model3.json"
    if not src.exists():
        raise SystemExit(f"找不到 {src}：先用 scripts/import_model.ps1 导入模型，或确认路径")
    data = json.loads(src.read_text(encoding="utf-8"))
    refs = data.setdefault("FileReferences", {})

    refs["Expressions"] = [{"Name": name, "File": file} for name, file in EMOTION_FILES]
    refs["Motions"] = {
        "Idle": [{"File": IDLE_MOTION, "FadeInTime": 1.0, "FadeOutTime": 1.0}],
    }

    out = model_dir / out_name
    out.write_text(json.dumps(data, ensure_ascii=False, indent="\t"), encoding="utf-8")
    return out


def make_empty_expression(model_dir: Path) -> Path:
    web = model_dir / "web"
    web.mkdir(parents=True, exist_ok=True)
    path = web / "普通.exp3.json"
    path.write_text(
        json.dumps(
            {"Type": "Live2D Expression", "IsModelCustomizationExpression": False, "Parameters": []},
            ensure_ascii=False,
            indent="\t",
        ),
        encoding="utf-8",
    )
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description="生成大肥鱼网页播放器用 model3.json")
    ap.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR))
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args()

    model_dir = Path(args.model_dir)
    exp = make_empty_expression(model_dir)
    out = make_web_model(model_dir, args.out)
    print(f"[OK] {out}")
    print(f"[OK] {exp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
