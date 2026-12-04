#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""密钥 / 配置读取。所有敏感信息只从环境变量或本地 secrets.toml 来。

优先级：环境变量 > secrets.toml > config/live.json > 内置默认值

secrets.toml 不要提交进 git（.gitignore 已排除），模板见 config/config.example.toml。
本文件里不许出现任何真实密钥。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LIVE_JSON = ROOT / "config" / "live.json"
# 两个位置都认：仓库根优先，其次 bot/（老提示里写的是 bot/secrets.toml）。
SECRETS_PATHS = (ROOT / "secrets.toml", HERE / "secrets.toml")

# 各提供方「不指定音色」时的默认值。
# MiniMax 实测最贴合皮套直播的女声：qiaopi_mengmei（俏皮萌妹）。
DEFAULT_VOICE = {
    "minimax": "qiaopi_mengmei",
    "doubao": "",
    "doubao_v1": "",
}

DEFAULT_RESOURCE_ID = "seed-icl-2.0"          # 音色复刻
DEFAULT_DOUBAO_MODEL = "seed-tts-2.0-standard"
DEFAULT_MINIMAX_MODEL = "speech-2.8-turbo"


def _load_toml_file(path: Path) -> dict:
    try:
        import tomllib  # Python 3.11+
    except ModuleNotFoundError:  # pragma: no cover
        try:
            import tomli as tomllib  # type: ignore
        except ModuleNotFoundError:
            return {}
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _from_toml(section: str) -> dict:
    for path in SECRETS_PATHS:
        if not path.exists():
            continue
        data = _load_toml_file(path)
        found = data.get(section)
        if isinstance(found, dict) and found:
            return dict(found)
    return {}


def load_live_config() -> dict[str, Any]:
    """读 config/live.json（房间/音色/节奏/形象）。读失败返回空 dict，绝不抛。"""
    try:
        data = json.loads(LIVE_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def get_secret(section: str, key: str, env: str | None = None, default: str = "") -> str:
    """取一条密钥：环境变量（env，默认 key 大写）> secrets.toml 的 [section].key。"""
    value = os.environ.get(env or key.upper())
    if value:
        return str(value)
    value = _from_toml(section).get(key)
    return str(value) if value else default


def resolve_voice_id(provider: str, cli_value: str = "") -> str:
    """决定用哪个音色：命令行 > secrets.toml > config/live.json > 内置默认。"""
    if cli_value:
        return cli_value
    name = (provider or "").strip().lower()
    if name in ("doubao_v1", "doubao-v1"):
        name = "doubao"
    live = load_live_config()
    live_voice = str(live.get("voice_id") or "")
    configured = str(_from_toml(name).get("voice_id") or "")
    if configured:
        return configured
    if live_voice and (str(live.get("voice") or name) == name):
        return live_voice
    return DEFAULT_VOICE.get(provider, "")


def load_provider_config(name: str):
    """返回 voice.ProviderConfig。"""
    from voice import ProviderConfig

    key = (name or "").strip().lower()
    live = load_live_config()
    section = "doubao" if key.startswith("doubao") else key

    def get(field: str, env: str, default: str = "") -> str:
        return get_secret(section, field, env, default)

    if key.startswith("doubao"):
        return ProviderConfig(
            name="doubao",
            api_key=get("api_key", "DOUBAO_API_KEY"),
            appid=get("appid", "DOUBAO_APPID"),
            access_token=get("access_token", "DOUBAO_ACCESS_TOKEN"),
            cluster=get("cluster", "DOUBAO_CLUSTER", "volcano_tts"),
            resource_id=get("resource_id", "DOUBAO_RESOURCE_ID",
                            str(live.get("resource_id") or DEFAULT_RESOURCE_ID)),
            model=get("model", "DOUBAO_TTS_MODEL",
                      str(live.get("model") or DEFAULT_DOUBAO_MODEL)),
        )
    if key == "minimax":
        return ProviderConfig(
            name="minimax",
            api_key=get("api_key", "MINIMAX_API_KEY"),
            group_id=get("group_id", "MINIMAX_GROUP_ID"),
            model=get("model", "MINIMAX_TTS_MODEL", DEFAULT_MINIMAX_MODEL),
        )
    raise ValueError(f"未知 TTS 提供方: {name}")


__all__ = [
    "load_provider_config",
    "load_live_config",
    "resolve_voice_id",
    "get_secret",
    "SECRETS_PATHS",
    "LIVE_JSON",
    "DEFAULT_VOICE",
]
