#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""纯离线冒烟测试：不联网、不需要任何密钥。

跑法（仓库根）：
    .venv\\Scripts\\python.exe -m pytest tests -q
    python -m pytest tests -q

覆盖：
  · TTS 文本归一化 normalize_for_tts
  · 人设加载（config/persona.md / 环境变量 / 参数覆盖）与 clean_line
  · 观众记忆 DanmakuMemory 的读写与落盘
  · AvatarBridge 写 avatar/state.json（临时目录，不动真实文件）
  · 豆包 v3 单向流的 payload 构造与逐行响应解析
  · 优先队列（弹幕插队）
  · config/live.json 与 SPEC 一致
  · chat.py 不 import brain.py、没有写死源工程路径、没有真实密钥
"""

from __future__ import annotations

import base64
import json
import queue
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
BOT = ROOT / "bot"
if str(BOT) not in sys.path:
    sys.path.insert(0, str(BOT))


# ---------------------------------------------------------------- 文本归一化

def test_normalize_for_tts():
    from voice import normalize_for_tts

    assert normalize_for_tts("") == ""
    assert normalize_for_tts("这波吾赌它不敢过来。") == "这波吾赌它不敢过来。"
    # 血量分数 + 「数字+量词」都转成中文读法
    out = normalize_for_tts("这波 62/80 的血，他还有3张牌！")
    assert "六十二" in out and "三张牌" in out
    # markdown、括号注释被去掉
    assert normalize_for_tts("**注意**（很重要）") == "注意"
    # 英文标点转中文、重复标点折叠
    assert normalize_for_tts("真的吗??") == "真的吗？"
    assert normalize_for_tts("好，,，") == "好，"


# ---------------------------------------------------------------- 人设

def test_persona_emotions_and_loading():
    from persona import EMOTIONS, load_persona, system_prompt

    assert EMOTIONS == ("委屈", "生气", "惊讶", "普通", "开心闭眼笑", "害羞")
    text = load_persona()
    assert len(text) > 500
    assert "小鲸鱼" in text
    assert "白饭" in text
    # 人设 + 输出契约：契约里必须有 "json" 这个词（DeepSeek json_object 的硬要求）
    prompt = system_prompt(text)
    assert prompt.startswith(text)
    assert "json_object" in prompt


def test_persona_env_and_arg_override(tmp_path, monkeypatch):
    from persona import load_persona, resolve_persona_path

    own = tmp_path / "mine.md"
    own.write_text("你是一只测试用的鲸鱼。", encoding="utf-8")

    monkeypatch.setenv("LIVE_PERSONA_FILE", str(own))
    assert resolve_persona_path() == own
    assert load_persona() == "你是一只测试用的鲸鱼。"

    # 参数优先于环境变量
    other = tmp_path / "other.md"
    other.write_text("另一份人设。", encoding="utf-8")
    assert load_persona(other) == "另一份人设。"

    # 文件不存在时返回空串（调用方退回默认 CHAT_SYSTEM）
    assert load_persona(tmp_path / "nope.md") == ""


def test_clean_line():
    from persona import clean_line

    assert clean_line("") == ""
    assert clean_line("“吾才没有。*笑*（小声）") == "吾才没有。笑"
    long_line = "哎呀" * 40
    assert len(clean_line(long_line)) == 60


def test_chat_brain_offline(tmp_path, monkeypatch):
    openai = pytest.importorskip("openai")
    from chat import ChatBrain

    class _FakeCompletions:
        def __init__(self):
            self.payload = {"line": "", "emotion": ""}

        def create(self, **kwargs):
            content = json.dumps(self.payload, ensure_ascii=False)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    class _FakeClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.chat = SimpleNamespace(completions=_FakeCompletions())

    # 不真的建 OpenAI 客户端（创建一次要好几秒），用假的顶掉
    monkeypatch.setattr(openai, "OpenAI", _FakeClient)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-offline")

    brain = ChatBrain()
    assert brain.model
    assert "json_object" in brain.system_text()
    fake = brain.client.chat.completions

    persona = tmp_path / "p.md"
    persona.write_text("自定义人设：一只会算账的鲸鱼。", encoding="utf-8")
    brain2 = ChatBrain(persona_path=persona)
    fake2 = brain2.client.chat.completions
    assert "会算账的鲸鱼" in brain2.system_text()

    # 欢迎语：模型漏了关注语时要自动补上固定尾巴
    fake2.payload = {"line": "欢迎阿强，今天来得挺早", "emotion": "开心闭眼笑"}
    line, emo = brain2.welcome("阿强", "123")
    assert line.endswith("关注肥鱼喵，关注肥鱼谢谢喵")
    assert emo == "开心闭眼笑"

    # 普通回复：情绪只在六种里，非法情绪归空
    fake2.payload = {"line": "诶？这题超纲了", "emotion": "发呆"}
    line, emo = brain2.reply("阿强", "你会唱鲸鱼之歌吗")
    assert line == "诶？这题超纲了"
    assert emo == ""

    # 没给 key 时给明确错误，而不是静默失败
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr("voice_config.get_secret", lambda *a, **kw: "")
    with pytest.raises(RuntimeError):
        ChatBrain()


# ---------------------------------------------------------------- 记忆

def test_memory_roundtrip(tmp_path):
    from memory import DanmakuMemory

    path = tmp_path / "mem.json"
    mem = DanmakuMemory(path)
    mem.observe("阿强", "你好可爱")
    mem.observe("阿强", "怎么又输了")
    mem.observe("小美", "主播好强")

    block = mem.context_for("阿强", "怎么又输了")
    assert "阿强" not in block or "观众" in block
    assert "说了 2 次话" in block
    assert "夸过你 1 次" in block

    mem.remember_reply("阿强", "吾才没有。")
    mem.save()
    assert path.exists()

    again = DanmakuMemory(path)
    assert again.users["阿强"]["count"] == 2
    assert "吾才没有。" in list(again.replies)


# ---------------------------------------------------------------- 形象桥

def test_avatar_bridge_writes_state(tmp_path):
    from avatar_bridge import DEFAULT_STATE_PATH, AvatarBridge, rms_of_pcm16

    bridge = AvatarBridge(tmp_path / "state.json", min_interval=0.0)
    bridge.emotion("害羞")
    data = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert data["emotion"] == "害羞"
    assert data["seq"] == 0

    bridge.speech("这波吾赌它不敢过来。")
    bridge.level(0.42)
    data = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert data["text"] == "这波吾赌它不敢过来。"
    assert data["seq"] == 1
    assert data["level"] == pytest.approx(0.42, abs=1e-3)

    bridge.silence()
    data = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
    assert data["text"] == ""
    assert data["seq"] == 1

    assert DEFAULT_STATE_PATH == ROOT / "avatar" / "state.json"
    assert rms_of_pcm16(b"") == 0.0
    assert rms_of_pcm16(b"\x00\x00" * 100) == 0.0
    assert rms_of_pcm16(b"\x00\x40" * 100) > 0.4     # 0x4000 ≈ 半个满量程


# ---------------------------------------------------------------- 豆包 v3

def test_doubao_v3_payload():
    from voice import DoubaoV3Provider, ProviderConfig

    cfg = ProviderConfig(
        name="doubao",
        api_key="test-key",
        sample_rate=24000,
        resource_id="seed-icl-2.0",
        model="seed-tts-2.0-standard",
    )
    provider = DoubaoV3Provider(cfg, "S_xIJN9WRi2")
    payload = provider._payload("关注肥鱼喵")
    req = payload["req_params"]
    assert payload["user"]["uid"]
    assert req["text"] == "关注肥鱼喵"
    assert req["speaker"] == "S_xIJN9WRi2"
    assert req["model"] == "seed-tts-2.0-standard"
    assert req["audio_params"] == {"format": "pcm", "sample_rate": 24000}

    headers = provider._headers()
    assert headers["X-Api-Key"] == "test-key"
    assert headers["X-Api-Resource-Id"] == "seed-icl-2.0"

    # 缺密钥 / 缺音色时给明确的 RuntimeError，而不是静默失败
    with pytest.raises(RuntimeError):
        DoubaoV3Provider(ProviderConfig(name="doubao", api_key=""), "S_xIJN9WRi2")
    with pytest.raises(RuntimeError):
        DoubaoV3Provider(cfg, "")


def test_doubao_v3_response_parsing():
    from voice import DoubaoV3Provider, ProviderConfig

    cfg = ProviderConfig(name="doubao", api_key="k", sample_rate=24000)
    provider = DoubaoV3Provider(cfg, "S_xIJN9WRi2")
    pcm = b"\x01\x02\x03\x04"
    encoded = base64.b64encode(pcm).decode()

    assert provider._pcm_from_event({"code": 0, "data": encoded}) == pcm
    assert provider._pcm_from_event({"code": 20000000, "data": encoded}) == pcm
    assert provider._pcm_from_event({"code": 0}) == b""
    assert provider._pcm_from_event({"code": 0, "data": "not-base64!!"}) == b""
    with pytest.raises(RuntimeError):
        provider._pcm_from_event({"code": 100001, "message": "invalid resource"})


# ---------------------------------------------------------------- 优先队列

def test_speech_queue_priority():
    from voice import SpeechQueue

    q = SpeechQueue(maxsize=3)
    assert q.put("普通一")
    assert q.put("普通二")
    assert q.put("弹幕回复", priority=True)     # 插到队首
    assert q.qsize() == 3
    assert q.get(0) == "弹幕回复"
    assert q.get(0) == "普通一"
    assert q.get(0) == "普通二"

    with pytest.raises(queue.Empty):
        q.get(0.01)

    q.close()
    assert q.get(0) is None


def test_speech_queue_full_drops_or_preempts():
    from voice import SpeechQueue

    q = SpeechQueue(maxsize=2)
    assert q.put("一")
    assert q.put("二")
    assert q.put("三") is False               # 普通台词满了丢掉
    assert q.put("弹幕", priority=True) is True  # 优先台词挤掉队尾
    assert q.qsize() == 2
    assert q.get(0) == "弹幕"
    assert q.get(0) == "一"


# ---------------------------------------------------------------- 弹幕

def test_danmaku_welcome_fallback(tmp_path, monkeypatch):
    import danmaku
    from danmaku import DanmakuChat

    class _Voice:
        busy = False
        last_end = 0.0

        def __init__(self):
            self.said = None

        def say(self, line, emotion="", priority=False):
            self.said = (line, emotion, priority)

    class _BadBrain:
        def welcome(self, user, uid=""):
            raise RuntimeError("模型挂了")

        def reply(self, user, text, game_hint="", memory_block=""):
            raise RuntimeError("模型挂了")

    voice = _Voice()
    chat = DanmakuChat(voice=voice, brain=_BadBrain(), log=lambda m: None)
    chat._do_welcome("阿强", "123")
    assert voice.said[0] == "欢迎阿强，关注肥鱼喵，关注肥鱼谢谢喵"
    assert voice.said[2] is True             # 欢迎语走优先通道

    # 打赏指挥：sts2 可选模块不存在时静默（不建目录、不报错）
    monkeypatch.setattr(danmaku, "_RUN_TARGET_DIR", tmp_path / "sts2" / "runtime")
    chat._paid_command("阿强", "换战士", "gift¥0")
    assert not (tmp_path / "sts2").exists()


def test_danmaku_credential_sources(tmp_path, monkeypatch):
    import danmaku
    import voice_config

    for name in ("BILI_CREDENTIAL_JSON", "SESSDATA", "BILI_JCT", "BUVID3", "DEDEUSERID"):
        monkeypatch.delenv(name, raising=False)

    # 1) BILI_CREDENTIAL_JSON 指向的 json
    cred_file = tmp_path / "cred.json"
    cred_file.write_text(json.dumps({"sessdata": "sess-abc", "bili_jct": "jct"}), encoding="utf-8")
    monkeypatch.setenv("BILI_CREDENTIAL_JSON", str(cred_file))
    cred = danmaku._credential_from_env()
    assert cred and cred["sessdata"] == "sess-abc"

    # 2) 环境变量 SESSDATA
    monkeypatch.delenv("BILI_CREDENTIAL_JSON")
    monkeypatch.setenv("SESSDATA", "sess-env")
    cred = danmaku._credential_from_env()
    assert cred and cred["sessdata"] == "sess-env"

    # 3) secrets.toml 的 [bilibili] 段（通过 voice_config.get_secret 回退）
    monkeypatch.delenv("SESSDATA")
    monkeypatch.setattr(
        voice_config, "get_secret",
        lambda section, key, env=None, default="": {"sessdata": "sess-toml", "bili_jct": "j2"}.get(key, default),
    )
    cred = danmaku._credential_from_env()
    assert cred and cred["sessdata"] == "sess-toml"

    # 4) 什么都没有 → None（匿名连接）
    monkeypatch.setattr(
        voice_config, "get_secret",
        lambda section, key, env=None, default="": default,
    )
    assert danmaku._credential_from_env() is None


# ---------------------------------------------------------------- 配置与仓库卫生

def test_live_json_matches_spec():
    data = json.loads((ROOT / "config" / "live.json").read_text(encoding="utf-8"))
    assert data["room"] == 11235120
    assert data["voice"] == "doubao"
    assert data["voice_id"] == "S_xIJN9WRi2"
    assert data["resource_id"] == "seed-icl-2.0"
    assert data["model"] == "seed-tts-2.0-standard"
    assert data["volume"] == pytest.approx(2.96)
    assert data["interval"] == pytest.approx(25.0)
    assert data["welcome_interval"] == pytest.approx(8.0)
    assert data["audio_device"] == ""
    assert data["avatar"]["model"] == "/avatar/model/WhaleMaid_v04/whale-maid-facial-v02.model3.json"


def test_chat_does_not_import_brain():
    source = (BOT / "chat.py").read_text(encoding="utf-8")
    # 只看真正的 import 语句（文档里提到 brain.py 不算）
    imports = [line.strip() for line in source.splitlines()
               if re.match(r"^(from|import)\s+brain\b", line.strip())]
    assert not imports, f"chat.py 不该 import brain：{imports}"
    assert "from persona import" in source


def test_no_hardcoded_source_path_or_secrets():
    """仓库里不许出现源工程路径，也不许出现真实密钥。"""
    needle = "F:" + chr(92) + "DSH"
    files: list[Path] = []
    for sub in ("bot", "scripts", "tools", "tests", "config"):
        base = ROOT / sub
        if not base.is_dir():
            continue
        for p in base.rglob("*"):
            if p.is_file() and p.suffix.lower() in (".py", ".json", ".toml", ".ps1", ".txt", ".md"):
                files.append(p)
    assert files, "没扫到文件，检查目录结构"

    secret_re = re.compile(r"(sk-[A-Za-z0-9]{20,}|SESSDATA\s*=\s*[\"'][A-Za-z0-9%]{8,})")
    for p in files:
        text = p.read_text(encoding="utf-8")
        assert needle not in text, f"{p} 里写死了源工程路径"
        assert not secret_re.search(text), f"{p} 里可能有真实密钥"


def test_tool_dry_run(tmp_path):
    """tools/make_doubao_demo.py 没密钥也能 --dry-run，参数构造正确。"""
    import os
    import subprocess

    script = ROOT / "tools" / "make_doubao_demo.py"
    out = tmp_path / "demo.mp3"
    # 子进程输出是中文：中文 Windows 下管道默认按 GBK 编码，
    # 这里显式让子进程用 UTF-8，父进程也按 UTF-8 解，避免跨编码炸掉。
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(
        [sys.executable, str(script), "--text", "关注肥鱼喵", "--out", str(out), "--dry-run"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60, env=env,
    )
    assert result.returncode == 0, result.stderr
    assert "DRY-RUN" in result.stdout
    payload = json.loads(result.stdout.strip().splitlines()[-1])
    assert payload["req_params"]["text"] == "关注肥鱼喵"
    assert payload["req_params"]["audio_params"]["format"] == "mp3"
    assert not out.exists()                   # dry-run 不落盘
