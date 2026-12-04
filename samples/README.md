# 示范音频 · 豆包 TTS

这里放 12 段用**豆包 v3 单向流 TTS**（音色复刻）合成的示范音频，用来：

- 试听这套直播音色的实际效果；
- 给 `avatar/` 页面当「载入音频」的素材，验证声音驱动口型（包络）好不好看；
- 给 `bot/voice.py` / `tools/make_doubao_demo.py` 联调时当参考输入输出。

音频总计约 **0.9 MiB**，文件名统一成纯 ASCII。原始文件名、台词来源和用途都记在
[`doubao/transcripts.json`](doubao/transcripts.json) 里，两者一一对应。

## 使用前须知

- 这些 mp3 是**示范素材**，只用于本地联调和效果试听；音色是「音色复刻」产物，
  重新分发或商用前请确认你拥有该音色的授权（见仓库根 `NOTICE.md`）。
- 仓库里**没有任何 API key**。要重新生成，用自己的豆包 key 走环境变量（见下文）。
- 音频采样率、编码以文件为准；机器人正式直播时不用这些文件，而是实时合成。

## 清单

| 文件 | 原名 | 台词 | 用途 |
|---|---|---|---|
| `01-gift.mp3` | `doubao_gift.mp3` | 感谢飞光送出的梯子，谢谢飞光。 | 礼物感谢固定句 |
| `02-test.mp3` | `doubao_test.mp3` | 关注肥鱼喵，关注肥鱼谢谢喵。 | 欢迎语固定尾巴 |
| `03-song.mp3` | `doubao_song.mp3` | 小鲸鱼，慢慢游，灯还亮着，你别走。今晚的潮水很轻，我陪你到天亮。 | 原创小调（长句气口） |
| `04-song2.mp3` | `doubao_song2.mp3` | 啦啦啦，白饭香，鲸鱼娘要开饭啦。 | 轻快短句 |
| `05-song3.mp3` | `doubao_song3.mp3` | 时光是琥珀，泪一滴滴被反锁。 | 抒情歌片段 |
| `06-song4.mp3` | `doubao_song4.mp3` | 主银—— | 撒娇拖长音 |
| `07-song5.mp3` | `doubao_song5.mp3` | 啦啦啦，白饭香，大肥鱼要开饭。 | 同句式变体 |
| `08-yua.mp3` | `doubao_yua.mp3` | 听——雨的——声音——，一滴滴——清晰——；你的呼吸——像雨滴——渗入——我的——爱里—— | 慢速抒情念白 |
| `09-yua2.mp3` | `doubao_yua2.mp3` | 窗外的天气——就像你——多变的表情—— | 念白第二段 |
| `10-jp.mp3` | `doubao_jp.mp3` | みなさん、私のチャンネルを応援してください。…… | 日语多语种效果 |
| `11-log1.mp3` | `doubao_log1.mp3` | 牛至这两天的工作日志，我替他念一下。…… | 长稿念白（上） |
| `12-log2.mp3` | `doubao_log2.mp3` | 直播这边做了 OBS 画面和鲸鱼娘皮套，…… | 长稿念白（下） |

> 完整台词（含被表格省略的全文）以 `doubao/transcripts.json` 的 `text` 字段为准。

## 怎么用

### 1. 试听

任意播放器双击即可；也可以直接拖进 `avatar/index.html` 页面，页面会解码音频、
按播放头算包络，驱动模型口型（不需要麦克风或系统声音权限）。

### 2. 配合形象页面

1. 在仓库根启动服务：`start.cmd` 或 `python avatar/serve.py`；
2. 打开 `http://127.0.0.1:8791/avatar/index.html`；
3. 点页面上的 **载入音频**，选 `samples/doubao/01-gift.mp3`（或把文件拖进页面）；
4. 模型嘴巴会跟着声音开合；想看嘴边字幕就不加载音频，改用
   `python avatar/demo_say.py "<台词>"`。

### 3. 给机器人做联调参考

`bot/voice.py` 的 `DoubaoV3Provider` 返回的是 24kHz/mono/int16 的 PCM。
把这里的 mp3 当「期望效果」比对：音色、语速、停顿（`——` 处）是否接近。

## 怎么重新生成

需要自己的豆包 key（音色复刻要求 key 与音色同账号）：

```powershell
# 1) 在仓库根设置环境变量（不会写进任何文件）
$env:DOUBAO_API_KEY = "你自己的 key"
$env:DOUBAO_VOICE_ID = "你自己的音色 id"   # 可选，默认用工具里的示例音色

# 2) 先空跑一遍检查参数（不发网络请求，不需要 key）
python tools/make_doubao_demo.py --dry-run --text "关注肥鱼喵，关注肥鱼谢谢喵。" --out samples/doubao/02-test.mp3

# 3) 单条生成（台词取自 transcripts.json 的 text 字段）
python tools/make_doubao_demo.py --text "感谢飞光送出的梯子，谢谢飞光。" --out samples/doubao/01-gift.mp3
```

批量生成时，`--manifest` 吃的是 `{输出文件名: 台词}` 的简单 JSON（不是本目录这份带元数据的
`transcripts.json`），再配合 `--out-dir`：

```powershell
# 自己建一个临时清单，比如 tmp/demos.json：
# {"01-gift.mp3": "感谢飞光送出的梯子，谢谢飞光。", "02-test.mp3": "关注肥鱼喵，关注肥鱼谢谢喵。"}
python tools/make_doubao_demo.py --manifest tmp/demos.json --out-dir samples/doubao
```

- 工具默认 `resource_id=seed-icl-2.0`、`model=seed-tts-2.0-standard`、`format=mp3`、
  `sample_rate=24000`，与正式直播一致；需要时可用 `--resource` / `--model` / `--format` 覆盖；
- 想换成任意 TTS 自己录一段也行，**保持文件名不变**即可；
- **不要把 key 写进任何文件**：仓库只接受环境变量或仓库根 `secrets.toml`（已在 `.gitignore` 里）；
- 没有音色复刻权限时，可以在 `config/config.example.toml` 里切到备用 MiniMax 音色。

## 重新生成后要做什么

1. 覆盖 `samples/doubao/` 下对应文件；
2. 如果台词改了，同步更新 `doubao/transcripts.json` 的 `text`；
3. 用 `avatar/` 页面「载入音频」跑一遍，确认口型包络正常；
4. 别把生成过程的临时文件、raw/pcm、日志提交进仓库。
