# dafeiyu-live-kit · B 站 AI 虚拟主播直播套件

> 弹幕 → DeepSeek → 豆包语音 → Live2D 形象 → OBS → B 站直播间。
> 一份能照着部署、也能看明白原理的开源配置。代码 MIT；形象 / 人设 / 示范音频的授权见 [NOTICE.md](NOTICE.md)。

## 它长什么样

![Live2D 形象](docs/images/live2d-demo.png)

> 实拍：`DeepSeek-chan（大肥鱼）` 桌宠插件（Cubism 5 Native）——和直播时渲染一致。
> 模型不随仓库分发，获取方式见 [docs/05-Live2D形象.md](docs/05-Live2D形象.md)。

## 形象渲染（重要）

大肥鱼模型是 **Cubism 5**。仓库原来的网页播放器（pixi + Cubism 4）能加载它，但脸部图层会叠在一起，
**不能用于直播**。所以默认渲染方式是用户现在在用的 **大肥鱼桌宠插件（Cubism 5 Native）**：

- `bot/voice.py` 把每句 TTS 落成 wav，通过插件本机 HTTP 接口 `/say` 交给插件；
- 插件负责出声、口型、〔表情/动作〕、气泡，渲染和桌面上看到的一致；
- OBS 采集 `FishPet.exe` 的窗口（勾选透明），而不是浏览器源；
- 网页播放器 `avatar/` 保留为**旧方案**，只适合 Cubism 4 模型，需要 `avatar.renderer = "web"`。

## 这是什么

这不是一个「TTS 调用示例」，而是一条**完整的 AI 虚拟主播直播链路**：

- 观众发弹幕，`bot/danmaku.py` 连 B 站直播间收下来；
- `bot/chat.py` 带着「小鲸鱼」人设调 DeepSeek，输出一句台词 + 一个情绪；
- `bot/voice.py` 用豆包 v3 单向流把台词合成为 24kHz PCM，**落成 wav 交给桌宠插件**；
- 插件用 Cubism 5 Native 渲染口型/表情/气泡，和用户桌面上看到的形象一致；
- OBS 采集桌宠窗口（透明），叠加游戏/桌面画面，推流到 B 站。

另有一份**可选的自动打塔模块**（《杀戮尖塔 2》，不随仓库分发），只保留一个「打赏指定下一局角色」的文件接口，见 [docs/10-可选-自动打塔.md](docs/10-可选-自动打塔.md)。

## 能复刻的配置

| 项 | 值 |
|---|---|
| B 站直播间 | `11235120`（牛至的大肥鱼；复刻时改成你自己的） |
| Live2D 形象 | `DeepSeek-chan（大肥鱼）`，六表情：委屈 / 生气 / 惊讶 / 普通 / 开心闭眼笑 / 害羞；原画/拆分 神宫凉子，建模 霓虹猫_NeonNeko，来源 B 站 BV1KmxY66EZ3 |
| 人设 | 「小鲸鱼·活泼版」：自称「吾」、短句轻快、会接梗、边界清楚（全文 `config/persona.md`） |
| 欢迎语 | 结尾固定「关注肥鱼喵，关注肥鱼谢谢喵」，模型失败也有模板兜底 |
| TTS | 豆包 v3 单向流，`resource_id=seed-icl-2.0`（复刻音色），`voice_id=S_xIJN9WRi2`（示例，需同账号），`model=seed-tts-2.0-standard`，24kHz PCM |
| 备用 TTS | MiniMax `speech-2.8-turbo` / `qiaopi_mengmei` |
| 回复节奏 | 普通弹幕最小间隔 25 秒，欢迎最小间隔 8 秒，TTS 增益 2.96 |
| 形象渲染 | **大肥鱼桌宠插件**（Cubism 5 Native，默认）：bot 写 wav → 插件 `/say` → 出声/口型/气泡；网页播放器仅旧方案 |
| 示范音频 | `samples/doubao/` 12 段豆包复刻音色 mp3 + `transcripts.json` |

## 架构

```
B 站直播间
   │ WebSocket：弹幕 / 进房 / SC / 礼物
   ▼
bot/danmaku.py ── 冷却、优先级、欢迎队列 ──▶ bot/chat.py ── DeepSeek ──▶ {"line","emotion"}
   │                                                                        │
   ▼                                                                        ▼
bot/voice.py ◀────────────────────────────────────────────────────── 台词 + 情绪
   │ 豆包 v3 单向流 → PCM 24k/mono → 音量增益 → logs/tts/*.wav
   ▼
大肥鱼桌宠插件（Cubism 5 Native）
   ├── 播放 wav → 嘴按音量动
   ├── 应用表情/动作/气泡
   └── 透明窗口 ──▶ OBS 窗口/游戏采集（允许透明）──▶ B 站
```

三个进程互相独立：**形象插件挂了不影响弹幕/大脑，bot 挂了不影响推流，OBS 不需要知道 bot 存在。**
详细数据流见 [docs/01-架构与数据流.md](docs/01-架构与数据流.md)。

## 5 分钟快速开始

前提：Windows 10/11、Python 3.11+（实测 3.14）、Git，已拿到 DeepSeek 与豆包（或 MiniMax）API Key。**首次装依赖另算 2~5 分钟。**

```powershell
# 1) 克隆，进入仓库根
git clone <你的仓库地址> dafeiyu-live-kit
cd dafeiyu-live-kit

# 2) 建 .venv、装依赖、生成 secrets.toml
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
# 国内网络慢/venv 建不起来时：
#   加 -IndexUrl https://pypi.tuna.tsinghua.edu.cn/simple 换 PyPI 镜像
#   仓库路径尽量用纯英文（避免中文路径下 venv/杀软偶发「拒绝访问」）

# 2.5) 形象：安装并启动大肥鱼桌宠插件（默认渲染器）
#      插件和模型不随本仓库分发，按插件自己的 AGENTS.md 装好（模型来源 BV1KmxY66EZ3）
#      装好后确认 %USERPROFILE%\大肥鱼插件\api.json 存在

# 3) 填密钥（DeepSeek 必填；豆包或 MiniMax 二选一；B 站登录态可选）
notepad secrets.toml
#   [deepseek] api_key = "sk-..."
#   [doubao]   api_key = "..."
#   可选：[minimax] api_key，或 B 站登录态 BILI_CREDENTIAL_JSON

# 4) 体检：允许 SKIP，不允许 FAIL
.\.venv\Scripts\python.exe scripts\check_env.py

# 5) 启动/连接桌宠（别关；没有黑窗口）
.\scripts\run_avatar.ps1

# 6) 窗口 B：起聊天进程
.\scripts\run_chat.ps1
#   日志出现「[弹幕] 已连上房间 11235120」即成功

# 7) OBS：采集桌宠窗口
#   来源 → 窗口采集 / 游戏采集 → 选 FishPet.exe，勾选「允许透明」
#   音频：应用程序音频采集 FishPet.exe（插件自己播放 TTS）
```

> 没有桌宠插件 / 想用网页播放器：把 `config/live.json` 的 `avatar.renderer` 改成 `"web"`，
> 再按 [docs/05-Live2D形象.md](docs/05-Live2D形象.md) 导入模型；网页播放器只适合 Cubism 4 模型。

预期：

- 桌面上出现大肥鱼（DeepSeek-chan），待机有呼吸/摆动；
- 发一条弹幕，1~3 秒内日志出现 `[弹幕] 回 @你：...`，有声音、嘴在动、嘴边有字幕；
- 有观众进房，8 秒内（且嘴闲）会听到欢迎语，结尾是「关注肥鱼喵，关注肥鱼谢谢喵」。

> ⚠️ 别把大肥鱼模型交给网页播放器直播：模型是 Cubism 5，旧网页播放器会把脸部图层叠在一起。

### 没有密钥，先做无密钥冒烟

不用任何真实密钥也能验证「装好了、没写坏」：

```powershell
# 1) 导入链 + 参数
.\.venv\Scripts\python.exe bot\chat_daemon.py --help

# 2) 环境体检（缺密钥显示 SKIP，不是崩溃）
.\.venv\Scripts\python.exe scripts\check_env.py

# 3) 离线单测
.\.venv\Scripts\python.exe -m pytest tests -q

# 4) 形象/气泡/口型（不需要密钥）
.\.venv\Scripts\python.exe avatar\demo_say.py "这波吾赌它不敢过来。"
```

要验证「弹幕真的连上了」而又没有任何密钥：用 `--voice off`。没有 DeepSeek key 时进程不会退出，会切到「兜底大脑」——欢迎语用固定模板、普通弹幕只记录不回复，正好用来验证连接：

```powershell
.\scripts\run_chat.ps1 -ChatArgs "--voice","off"
# 或：.\.venv\Scripts\python.exe bot\chat_daemon.py --voice off
```

期望日志出现 `[弹幕] 已连上房间 11235120`。昵称是否真实取决于有没有 B 站登录态（匿名时会被打码成 `bili` 开头）。如果看到「第 1 次连接没成功」，先查网络/房间号，进程本身没崩。

Agent 的完整无密钥/分步验收流程见 [AGENTS.md](AGENTS.md)。

## 目录

```
dafeiyu-live-kit/
├── README.md                  本文件：人看的总览
├── AGENTS.md                  Agent 入口：读法、硬约束、部署 SOP、验收
├── LICENSE                    MIT（仅代码）
├── NOTICE.md                  形象 / 人设 / 示范音频授权
├── config/
│   ├── config.example.toml    密钥模板（全空值）
│   ├── live.json              房间/音色/节奏/形象（无密钥）
│   └── persona.md             小鲸鱼人设全文
├── docs/                      11 篇中文文档（见下方索引）
├── sop/
│   ├── deploy.yaml            机器可读部署步骤
│   └── verify.yaml            机器可读验收步骤
├── bot/
│   ├── chat_daemon.py         入口：弹幕 → DeepSeek → TTS → 形象
│   ├── danmaku.py             弹幕/进房/SC/礼物读取 + 调度
│   ├── chat.py                DeepSeek 人设聊天 + 欢迎语
│   ├── persona.py             人设加载 + 六情绪 + clean_line
│   ├── voice.py               TTS（豆包 v3 / MiniMax）+ 播放队列
│   ├── voice_config.py        密钥/配置读取（env > secrets.toml）
│   ├── memory.py              观众记忆
│   ├── avatar_bridge.py       写 avatar/state.json
│   └── requirements.txt
├── avatar/
│   ├── index.html             网页播放器（口型/表情/气泡/OBS）
│   ├── serve.py               本地静态服务（根=仓库根，端口 8791）
│   ├── start.cmd              一键起服务 + 开浏览器
│   ├── demo_say.py            不接 bot，预览「说话 + 气泡」
│   ├── state.json             bot → 页面的实时状态
│   ├── README.md
│   ├── model/DaFeiYu/         模型目录（模型文件不提交，先跑 import_model.ps1）
│   └── vendor/                pixi / cubism4 / live2dcubismcore
├── samples/
│   ├── README.md              示范音频清单 + 台词 + 重新生成方法
│   └── doubao/                12 段 mp3 + transcripts.json
├── scripts/
│   ├── install.ps1            建 venv + 装依赖 + 生成 secrets.toml
│   ├── import_model.ps1       导入大肥鱼模型（本地，不提交）
│   ├── check_env.py           体检（缺密钥/模型 SKIP，不崩）
│   ├── run_avatar.ps1         起形象服务
│   └── run_chat.ps1           起聊天进程
├── tools/
│   ├── make_doubao_demo.py    用豆包 v3 重新生成示范音频
│   └── make_web_model.py      给大肥鱼模型生成网页版 model3.json
└── tests/
    └── test_smoke.py          纯离线：导入、清洗、记忆、状态、payload
```

## 示范音频

`samples/doubao/` 里有 12 段用豆包 v3 复刻音色生成的示范音频，用来试听音色、验证形象口型包络：

| 文件 | 台词 | 用途 |
|---|---|---|
| `01-gift.mp3` | 感谢飞光送出的梯子，谢谢飞光。 | 礼物感谢 |
| `02-test.mp3` | 关注肥鱼喵，关注肥鱼谢谢喵。 | 欢迎语尾巴 |
| `03-song.mp3` | 小鲸鱼，慢慢游，灯还亮着，你别走…… | 长句气口 |
| `04-song2.mp3` | 啦啦啦，白饭香，鲸鱼娘要开饭啦。 | 轻快短句 |
| `05-song3.mp3` | 时光是琥珀，泪一滴滴被反锁。 | 抒情片段 |
| `06-song4.mp3` | 主银—— | 撒娇拖长音 |
| `07-song5.mp3` | 啦啦啦，白饭香，大肥鱼要开饭。 | 同句式变体 |
| `08-yua.mp3` | 听——雨的——声音——…… | 慢速念白 |
| `09-yua2.mp3` | 窗外的天气——就像你——多变的表情—— | 念白第二段 |
| `10-jp.mp3` | みなさん、私のチャンネルを…… | 日语多语种 |
| `11-log1.mp3` | 牛至这两天的工作日志…… | 长稿念白（上） |
| `12-log2.mp3` | 直播这边做了 OBS 画面…… | 长稿念白（下） |

完整台词、来源和重新生成方法见 [samples/README.md](samples/README.md) 与 [samples/doubao/transcripts.json](samples/doubao/transcripts.json)。

> 这些音频只用于本地联调和效果试听。音色是复刻产物，**不得单独再分发或商用**；重新生成需要你自己的豆包 key 与同账号音色。

## 想改成自己的直播间

| 要改什么 | 改哪里 |
|---|---|
| 房间号 | `config/live.json` 的 `room`，或 `--room` 启动参数（**先核对主播名，别连别人房间**） |
| 音色 | `config/live.json` 的 `voice_id` / `resource_id`，或 `--voice-id` |
| 人设 | `config/persona.md`（改完下一句生效，不用重启） |
| 回复频率 | `config/live.json` 的 `interval`（普通）/ `welcome_interval`（欢迎） |
| 音量 | `config/live.json` 的 `volume`，或 `--volume` |
| 形象 | 换 `avatar/model/` 下的模型，改 `config/live.json` 的 `avatar.model` |
| 声音设备 | `--audio-device "CABLE Input (VB-Audio Virtual Cable)"` |

## 合规（别跳过）

- **画面常驻 AI 标识**：OBS 最上层放文字源「AI 虚拟主播 · 内容由 AI 生成」，账号简介与直播间标题也标注。
- **真人值守**：能随时接管、能按停；不承诺无人值守 24 小时挂机，不做循环录像。
- **单账号单房间**；复刻音色要有声音本人的书面授权。
- 平台规则会更新，开播前自己再看一遍 B 站《直播管理规范》。细节见 [docs/07-OBS与推流.md](docs/07-OBS与推流.md)。

## 文档索引

| 文档 | 内容 |
|---|---|
| [00-这是什么](docs/00-这是什么.md) | 项目定位、需要什么、不做什么 |
| [01-架构与数据流](docs/01-架构与数据流.md) | 拓扑、一条弹幕的旅程、state.json、线程与背压 |
| [02-部署SOP](docs/02-部署SOP.md) | 从克隆到开播的分步说明 |
| [03-弹幕接入与欢迎语](docs/03-弹幕接入与欢迎语.md) | 匿名/登录态、INTERACT_WORD_V2、冷却/优先级/兜底 |
| [04-豆包语音](docs/04-豆包语音.md) | v3 单向流、resource_id、PCM、复刻音色、成本 |
| [05-Live2D形象](docs/05-Live2D形象.md) | 默认桌宠插件渲染、口型/表情/气泡、OBS、旧网页方案 |
| [06-人设与回复风格](docs/06-人设与回复风格.md) | 人设要点、六武器、边界、JSON 契约 |
| [07-OBS与推流](docs/07-OBS与推流.md) | 浏览器源、VB-Cable、推流参数、AI 标识 |
| [08-验收清单](docs/08-验收清单.md) | 开播前逐项勾选 |
| [09-排障](docs/09-排障.md) | 弹幕/昵称/声音/形象/端口/密钥 |
| [10-可选-自动打塔](docs/10-可选-自动打塔.md) | 可选模块接口，不打包代码 |

## 许可

- **代码**：MIT，见 [LICENSE](LICENSE)。
- **Live2D 形象（DeepSeek-chan / 大肥鱼）**：原画/拆分 **神宫凉子**，Live2D 建模 **霓虹猫_NeonNeko**，来源 B 站 **BV1KmxY66EZ3**。作者允许个人直播/视频/二创（需署名），**禁止重新分发完整模型文件**——所以本仓库只带导入脚本，不带模型。详见 [NOTICE.md](NOTICE.md)。
- **大肥鱼桌宠插件**（默认渲染器）：PolyForm Noncommercial 1.0.0，作者另外允许个人直播/录播/视频（含平台收益）；不随本仓库分发，见 [NOTICE.md](NOTICE.md)。
- **人设 / 示范音频**：版权归「牛至的大肥鱼」，仅授权学习交流与个人直播使用，不得单独再分发或商用。
- **Live2D Cubism Core**：受 Live2D 专有许可约束；商用前自行确认。
- 仓库内**不含任何真实密钥**；示例值均为占位符。
