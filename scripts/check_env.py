#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境体检：Python / 依赖 / 配置 / 密钥 / 形象文件 / 端口。

    python scripts/check_env.py

输出约定（每行一项）：
    [OK  ] 正常
    [SKIP] 可选或还没配置，不算错（缺密钥就是这一类）
    [WARN] 能用但有隐患（比如端口被占）
    [FAIL] 真问题，必须先修

退出码：有 FAIL → 1，否则 0。整个脚本只用标准库，任何一项出错都不会把体检带崩。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import socket
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OK, SKIP, WARN, FAIL = "OK", "SKIP", "WARN", "FAIL"

REQUIRED_CODE = (
    "bot/chat_daemon.py",
    "bot/chat.py",
    "bot/persona.py",
    "bot/danmaku.py",
    "bot/voice.py",
    "bot/voice_config.py",
    "bot/memory.py",
    "bot/avatar_bridge.py",
    "bot/pet_bridge.py",
    "bot/requirements.txt",
    "config/live.json",
    "config/persona.md",
    "config/config.example.toml",
    "scripts/install.ps1",
    "scripts/run_avatar.ps1",
    "scripts/run_chat.ps1",
    "scripts/import_model.ps1",
    "tools/make_web_model.py",
)

# 运行时依赖：import 名 → pip 包名
DEPS = {
    "openai": "openai",
    "httpx": "httpx",
    "sounddevice": "sounddevice",
    "numpy": "numpy",
    "bilibili_api": "bilibili-api-python",
    # bilibili-api 连弹幕 WebSocket 必须能挑到 aiohttp 客户端；
    # 只有 httpx 时它会选 HTTPXClient，直接抛「httpx 库暂未实现 WebSocket」。
    "aiohttp": "aiohttp",
}


class Report:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []

    def add(self, status: str, title: str, detail: str = "") -> None:
        self.rows.append((status, title, detail))

    def ok(self, title: str, detail: str = "") -> None:
        self.add(OK, title, detail)

    def skip(self, title: str, detail: str = "") -> None:
        self.add(SKIP, title, detail)

    def warn(self, title: str, detail: str = "") -> None:
        self.add(WARN, title, detail)

    def fail(self, title: str, detail: str = "") -> None:
        self.add(FAIL, title, detail)

    def count(self, status: str) -> int:
        return sum(1 for r in self.rows if r[0] == status)

    def print(self) -> None:
        for status, title, detail in self.rows:
            line = f"[{status:<4}] {title}"
            if detail:
                line += f"  —— {detail}"
            print(line)
        print()
        print(f"汇总：OK {self.count(OK)} / SKIP {self.count(SKIP)} / "
              f"WARN {self.count(WARN)} / FAIL {self.count(FAIL)}")
        if self.count(FAIL):
            print("结论：有 FAIL，先修上面的红项。")
        else:
            print("结论：环境可用（SKIP 的项按提示补齐即可；不影响已能跑的部分）。")


def _read_toml(path: Path) -> dict:
    try:
        import tomllib
    except ModuleNotFoundError:
        return {}
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except (OSError, ValueError):
        raise
    return data if isinstance(data, dict) else {}


def _find_secrets() -> Path | None:
    for p in (ROOT / "secrets.toml", ROOT / "bot" / "secrets.toml"):
        if p.exists():
            return p
    return None


def _secret(toml: dict, section: str, key: str, env: str) -> tuple[str, str]:
    """返回 (值, 来源)。环境变量优先。"""
    value = os.environ.get(env) or ""
    if value:
        return value, f"环境变量 {env}"
    block = toml.get(section) or {}
    value = str(block.get(key) or "")
    if value:
        return value, "secrets.toml"
    return "", ""


def check_python(rep: Report) -> None:
    info = sys.version_info
    text = f"{info.major}.{info.minor}.{info.micro}（{sys.executable}）"
    if (info.major, info.minor) >= (3, 11):
        rep.ok("Python 版本", text)
    else:
        rep.fail("Python 版本", f"{text}；需要 3.11+（低版本没有 tomllib、array 行为也不同）")


def check_tree(rep: Report) -> None:
    missing = [rel for rel in REQUIRED_CODE if not (ROOT / rel).exists()]
    if missing:
        rep.fail("代码/配置文件完整性", "缺：" + "、".join(missing))
    else:
        rep.ok("代码/配置文件完整性", f"{len(REQUIRED_CODE)} 个文件都在")

    webpage = ("avatar/index.html", "avatar/serve.py")
    miss_web = [p for p in webpage if not (ROOT / p).exists()]
    if miss_web:
        rep.fail("形象页面文件", "缺：" + "、".join(miss_web) + "（见 docs/05-Live2D形象.md）")
    else:
        rep.ok("形象页面文件", "avatar/index.html + avatar/serve.py")


def load_live_json(rep: Report) -> dict:
    path = ROOT / "config" / "live.json"
    if not path.exists():
        rep.fail("config/live.json", "文件不存在")
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        rep.fail("config/live.json", f"解析失败：{e}")
        return {}
    if not isinstance(data, dict):
        rep.fail("config/live.json", "顶层必须是 JSON 对象")
        return {}

    problems = []
    room = data.get("room")
    if not isinstance(room, int) or room <= 0:
        problems.append("room 必须是正整数")
    if not str(data.get("voice") or ""):
        problems.append("缺 voice")
    for field, minimum in (("volume", 0.1), ("interval", 0.0), ("welcome_interval", 0.0)):
        value = data.get(field)
        try:
            if float(value) < minimum:
                problems.append(f"{field} 太小")
        except (TypeError, ValueError):
            problems.append(f"{field} 不是数字")
    avatar = data.get("avatar")
    model = str((avatar or {}).get("model") or "") if isinstance(avatar, dict) else ""
    if not model:
        problems.append("缺 avatar.model")
    elif not model.startswith("/avatar/model/"):
        problems.append("avatar.model 应形如 /avatar/model/...")
    if problems:
        rep.fail("config/live.json 字段", "；".join(problems))
    else:
        rep.ok("config/live.json 字段", f"房间 {room}、音色 {data.get('voice')}、"
                                        f"音量 {data.get('volume')}、间隔 {data.get('interval')}s")
    return data


def check_persona(rep: Report) -> None:
    path = ROOT / "config" / "persona.md"
    if not path.exists():
        rep.fail("人设文件", "config/persona.md 不存在")
        return
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError as e:
        rep.fail("人设文件", f"读不了：{e}")
        return
    if not text:
        rep.fail("人设文件", "config/persona.md 是空的")
    else:
        rep.ok("人设文件", f"config/persona.md（{len(text)} 字）")


def check_deps(rep: Report) -> None:
    missing = []
    for mod, pkg in DEPS.items():
        try:
            found = importlib.util.find_spec(mod) is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            missing.append(pkg)
    if missing:
        rep.fail("Python 依赖", "缺：" + "、".join(missing) +
                 "；在仓库根执行 scripts\\install.ps1（或 pip install -r bot\\requirements.txt）")
    else:
        rep.ok("Python 依赖", f"{len(DEPS)} 个都在")


def check_secrets(rep: Report) -> dict:
    path = _find_secrets()
    toml: dict = {}
    if path is None:
        rep.skip("secrets.toml", "没有；复制 config\\config.example.toml 为 secrets.toml（也可以用环境变量）")
    else:
        try:
            toml = _read_toml(path)
        except (OSError, ValueError) as e:
            rep.fail("secrets.toml", f"解析失败：{e}")
            toml = {}
        else:
            rep.ok("secrets.toml", str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path))

    # DeepSeek：没有它弹幕回复起不来
    value, source = _secret(toml, "deepseek", "api_key", "DEEPSEEK_API_KEY")
    if value:
        rep.ok("DeepSeek 密钥", source)
    else:
        rep.skip("DeepSeek 密钥", "未配置（DEEPSEEK_API_KEY）→ 弹幕回复不可用；骨架/形象仍能跑")

    # 豆包：没有它 TTS 不出声
    value, source = _secret(toml, "doubao", "api_key", "DOUBAO_API_KEY")
    if value:
        rep.ok("豆包 TTS 密钥", source)
        resource, _ = _secret(toml, "doubao", "resource_id", "DOUBAO_RESOURCE_ID")
        rep.ok("豆包 resource_id", resource or "seed-icl-2.0（默认，音色复刻）")
    else:
        rep.skip("豆包 TTS 密钥", "未配置（DOUBAO_API_KEY）→ 可用 --voice off 或 MiniMax 备用")

    # MiniMax：纯备用，没配不算错
    value, source = _secret(toml, "minimax", "api_key", "MINIMAX_API_KEY")
    if value:
        rep.ok("MiniMax 备用密钥", source)
    else:
        rep.skip("MiniMax 备用密钥", "未配置（MINIMAX_API_KEY，可选）")

    # B 站登录态：没有也能匿名连，只是昵称被打码
    cred_path = (os.environ.get("BILI_CREDENTIAL_JSON") or "").strip()
    if cred_path:
        if Path(cred_path).exists():
            rep.ok("B 站登录态", f"BILI_CREDENTIAL_JSON -> {cred_path}")
        else:
            rep.warn("B 站登录态", f"BILI_CREDENTIAL_JSON 指向的文件不存在：{cred_path}")
    else:
        sessdata, source = _secret(toml, "bilibili", "sessdata", "SESSDATA")
        if sessdata:
            rep.ok("B 站登录态", source)
        else:
            rep.skip("B 站登录态", "匿名连接（昵称会被打码）；要真实昵称见 docs/03")
    return toml


def check_avatar(rep: Report, live: dict) -> None:
    avatar_cfg = live.get("avatar")
    if not isinstance(avatar_cfg, dict):
        avatar_cfg = {}
    renderer = str(avatar_cfg.get("renderer") or "plugin").lower()

    # 默认：大肥鱼桌宠插件（Cubism 5 Native）；网页播放器只作为旧方案。
    if renderer in ("plugin", "auto"):
        api_path = str(avatar_cfg.get("plugin_api") or "").strip()
        if api_path:
            api_file = Path(api_path)
        else:
            api_file = Path(os.environ.get("USERPROFILE") or str(Path.home())) / "大肥鱼插件" / "api.json"
        if not api_file.exists():
            rep.skip("桌宠插件", f"没找到 {api_file}；装大肥鱼桌宠插件，或把 config/live.json 的 avatar.renderer 改成 web")
        else:
            try:
                api = json.loads(api_file.read_text(encoding="utf-8"))
                url = str(api.get("url") or "").rstrip("/")
                token = str(api.get("token") or "")
                req = urllib.request.Request(
                    url + "/call/get_state",
                    data=b"{}",
                    headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=3) as r:
                    body = json.loads(r.read().decode("utf-8", "replace"))
                text = (body.get("content") or [{}])[0].get("text") or "{}"
                state = json.loads(text)
                rep.ok("桌宠插件", f"{url} · 已连接（saying={state.get('saying')}）")
            except Exception as e:  # noqa: BLE001
                rep.fail("桌宠插件", f"api.json 在，但接口连不上：{type(e).__name__}: {e}（先运行 大肥鱼插件\\bin\\FishPet.exe）")
        return

    avatar_dir = ROOT / "avatar"
    if not avatar_dir.is_dir():
        rep.skip("avatar 目录", "不存在（形象文件还没放进来，见 docs/05）")
        return
    state = avatar_dir / "state.json"
    if not state.exists():
        rep.warn("avatar/state.json", "不存在；TTS 第一次说话时会自动创建")
    else:
        try:
            data = json.loads(state.read_text(encoding="utf-8"))
            rep.ok("avatar/state.json", f"level={data.get('level')} seq={data.get('seq')}")
        except (OSError, ValueError):
            rep.warn("avatar/state.json", "内容不是合法 JSON（不影响，会被覆盖）")

    model = str(avatar_cfg.get("model") or "")
    model_path = ROOT / model.lstrip("/") if model else None
    if model_path is None:
        rep.skip("Live2D 模型", "config/live.json 没给 avatar.model")
    elif model_path.exists():
        rep.ok("Live2D 模型", model)
        # 网页播放器还需要 web 版 model3.json（import_model.ps1 生成）
        if model.endswith(".web.model3.json"):
            pass
        elif (model_path.parent / "大肥鱼.web.model3.json").exists():
            rep.warn("Live2D 网页配置", "模型在，但 config 指向原版 model3；跑 tools/make_web_model.py 或 import_model.ps1")
    else:
        rep.skip("Live2D 模型（需手动导入）",
                 "没找到 " + model + "；先跑 scripts\\import_model.ps1 -Source <模型文件夹>（作者条款禁止随仓库分发，见 NOTICE.md）")


def check_writable(rep: Report) -> None:
    probe = None
    try:
        fd, name = tempfile.mkstemp(prefix=".check_env_", suffix=".tmp", dir=str(ROOT))
        os.close(fd)
        probe = Path(name)
        rep.ok("仓库目录可写", str(ROOT))
    except OSError as e:
        rep.fail("仓库目录可写", f"写不进去：{e}")
    finally:
        if probe is not None:
            try:
                probe.unlink()
            except OSError:
                pass


def check_port(rep: Report) -> None:
    try:
        port = int(os.environ.get("LIVE2D_PORT", "8791"))
    except ValueError:
        port = 8791
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
    except OSError:
        rep.warn(f"端口 {port}", "已被占用（形象服务可能已经在跑；换端口设 LIVE2D_PORT）")
    else:
        rep.ok(f"端口 {port}", "空闲")
    finally:
        sock.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="dafeiyu-live-kit 环境体检")
    ap.add_argument("--quiet", action="store_true", help="只打印 FAIL / WARN / 汇总")
    args = ap.parse_args()

    rep = Report()
    check_python(rep)
    check_tree(rep)
    live = load_live_json(rep)
    check_persona(rep)
    check_deps(rep)
    check_secrets(rep)
    check_avatar(rep, live)
    check_writable(rep)
    check_port(rep)

    if args.quiet:
        rep.rows = [r for r in rep.rows if r[0] in (FAIL, WARN)]
    rep.print()
    return 1 if rep.count(FAIL) else 0


if __name__ == "__main__":
    sys.exit(main())
