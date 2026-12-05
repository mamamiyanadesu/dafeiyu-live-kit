# AGENTS.md · Agent 部署入口

> 你是另一个 Agent，任务是在一台 **Windows 10/11** 机器上把本仓库部署成可直播的
> 「B 站弹幕 → DeepSeek → 豆包 TTS → Live2D → OBS」链路。
>
> 这份文件是**唯一入口**。按顺序读、按步骤做、每步验预期；不要跳步，不要猜。
> 面向人的原理说明在 `docs/`；本文件只讲「怎么做、怎么确认、失败怎么办」。

---

## 0. 任务目标与成功定义

### 目标

1. 在仓库根跑通 `scripts/install.ps1`，生成 `.venv` 和 `secrets.toml`；
2. 填好密钥后，`scripts/check_env.py` **没有 FAIL**（SKIP 可以）；
3. 桌宠插件能渲染 `DeepSeek-chan（大肥鱼）`，bot 的 TTS 能让它出声、嘴动、出气泡；
4. `chat_daemon.py` 能连上房间 **11235120**，收到弹幕、生成回复、出声；
5. OBS 能采到透明形象与 TTS 声音，画面有常驻 AI 标识。

### 成功不是

- 不是「文档写完了」；每一步都要有**命令输出或截图**作为证据。
- 不是「跑起来一次」；要能在重启后按同样步骤复现。
- 不是「无人值守」；本套件不承诺 24h 挂机，必须有人能接管。

### 硬性边界（违反即停）

| # | 约束 |
|---|---|
| 1 | **不碰真实密钥。** 不把任何 `sk-...`、`SESSDATA`、`Cookie`、`token` 写进仓库、日志、截图、commit。只允许环境变量或 `secrets.toml`（已 gitignore）。 |
| 2 | **不连别人的房间。** 默认 `11235120` 是作者房间；复刻/测试时只连**你自己账号**的直播间。连之前先核对主播名。发现房间不是你的，停下问人。 |
| 3 | **不承诺无人挂机。** 不写「24h 自动直播」「无人值守」之类的保证；验收时必须有人值守。 |
| 4 | **不伪造真人。** 人设必须承认是 AI；不得改成「真人主播」话术；画面常驻 AI 标识。 |
| 5 | **不改源码/越界写。** 部署任务只读代码；除非任务明确要求修 bug，否则不要改 `bot/`、`avatar/`、`scripts/` 的逻辑。 |
| 6 | **不删用户数据。** `bot/data/`、`avatar/state.json`、`secrets.toml` 只读或按文档覆盖；不要 `Remove-Item -Recurse` 整个目录。 |
| 7 | **不装来源不明的软件。** 依赖只从 `bot/requirements.txt` 装；OBS/VB-Cable 由用户自行安装。 |
| 8 | **不跳过失败分支。** 某步失败就按 `on_fail` 处理；处理不了就停下来报告，不要「先继续后面再说」。 |

---

## 1. 阅读顺序（先读，再动手）

| 顺序 | 文件 | 读什么 |
|---|---|---|
| 1 | `README.md` | 项目是什么、5 分钟流程、目录 |
| 2 | `AGENTS.md`（本文件） | 任务、硬约束、SOP、验收 |
| 3 | `sop/deploy.yaml` | 机器可读步骤；和本文件一一对应 |
| 4 | `config/live.json` + `config/config.example.toml` | 房间/音色/节奏；密钥字段名 |
| 5 | `docs/00-这是什么.md`、`docs/01-架构与数据流.md` | 全局图、state.json、线程 |
| 6 | `docs/02-部署SOP.md` | 更细的部署解释（和本文件配合看） |
| 7 | 按需：`docs/03`（弹幕）、`docs/04`（TTS）、`docs/05`（形象）、`docs/07`（OBS） | 排障与原理 |
| 8 | `docs/08-验收清单.md` | 最终逐项勾选 |

> 不要先读 `docs/09-排障.md` 再部署；排障是在失败时查的。先按 SOP 走，失败再查。

---

## 2. 部署 SOP

> 所有命令都在**仓库根目录**执行。路径全部相对仓库根，不要写死盘符或机器上的绝对路径。
> PowerShell 若提示「禁止运行脚本」，在命令前加：
> `powershell -ExecutionPolicy Bypass -File .\scripts\xxx.ps1`

### S0 · 确认工作区

**目的**：确认你在正确的仓库、没有未提交的密钥、没有旧进程。

```powershell
Get-Location
Test-Path .\bot\chat_daemon.py
Test-Path .\config\live.json
git status --short
```

**预期**：

- 当前目录是 `dafeiyu-live-kit`（或它的克隆目录）；
- 两个 `Test-Path` 都是 `True`；
- `git status` 不显示 `secrets.toml`（它应该被忽略）。

**失败分支**：

- 不在仓库根 → `Set-Location` 到含 `README.md`、`bot/` 的目录；
- `git status` 出现 `secrets.toml` → **停下来**，说明 `.gitignore` 失效或文件被强制加入；不要 commit，报告给人。

---

### S1 · 装环境

**目的**：建 `.venv`、装依赖、生成 `secrets.toml` 模板。

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

**预期**（关键行）：

```
[OK] Python 3.x ( ...python.exe )
[OK] .venv 已存在            # 或 [..] 建 .venv
[OK] 依赖装完
[OK] 已生成 secrets.toml（下一步填密钥）
```

**失败分支**：

| 输出 | 处理 |
|---|---|
| `没找到 Python` | 装 Python 3.11+，勾选 Add Python to PATH，重开终端 |
| `Python 3.x 太旧` | 升级到 3.11+（低版本没有 `tomllib`） |
| `依赖安装失败` | 检查网络/代理；手动跑 `.venv\Scripts\python.exe -m pip install -r bot\requirements.txt`，把完整报错记下来。国内网络慢加 `-IndexUrl https://pypi.tuna.tsinghua.edu.cn/simple` |
| 中文路径 / 杀软导致 venv 建不起来 | `install.ps1` 会自动回退到 `--without-pip + ensurepip`；仍失败就把仓库移到纯英文路径（如 `C:\dafeiyu-live-kit`）再跑 |
| 脚本被策略拦 | 用上面的 `-ExecutionPolicy Bypass -File` 形式 |
| `secrets.toml 已存在，不覆盖` | 正常；不要删，直接编辑它 |

---

### S1.5 · 导入大肥鱼模型（必须，手动一次）

**目的**：Live2D 形象用的是 **DeepSeek-chan（大肥鱼）**。模型作者的使用须知明确
**禁止重新分发完整模型文件**，所以模型不在仓库里，必须从作者发布页获取后本地导入。

**来源**：B 站 **BV1KmxY66EZ3**（作者神宫凉子；工房 0.1 / 群公告网盘）。
原画/拆分：神宫凉子；Live2D 建模：霓虹猫_NeonNeko。

**前提**：已经下载并完整解压模型包；文件夹里能看到 `大肥鱼.model3.json`；
或者本机已经装了大肥鱼桌宠插件（`%USERPROFILE%\大肥鱼插件\model\DeepSeek`）。

```powershell
# 从解压目录导入
powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "解压后的模型文件夹"

# 或从已装的桌宠插件导入
powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "$env:USERPROFILE\大肥鱼插件\model\DeepSeek"
```

**预期**：

```
[..] 从 ... 复制模型到 ...\avatar\model\DaFeiYu
[OK] ...\avatar\model\DaFeiYu\大肥鱼.web.model3.json
[OK] ...\avatar\model\DaFeiYu\web\普通.exp3.json
[OK] 模型已导入
```

同时 `avatar/model/DaFeiYu/` 里应有 `大肥鱼.moc3`、`大肥鱼.4096\texture_00..04.png`、
`Animation\IDLE.motion3.json`、`Exp3\*.exp3.json`。

**失败分支**：

| 现象 | 处理 |
|---|---|
| 没找到模型文件夹 | 先按上方来源下载；不要从别的仓库/网盘转存模型，也不要把模型提交到本仓库 |
| 脚本说没有 `大肥鱼.model3.json` | 选错目录了（选到解压包的上级或子目录），重选 |
| 生成 web model3 失败 | 用 `.venv\Scripts\python.exe tools\make_web_model.py` 手动跑，看 traceback |
| 模型能导入但页面 404 | 检查 `config/live.json` 的 `avatar.model` 是否为 `/avatar/model/DaFeiYu/大肥鱼.web.model3.json` |
| 磁盘/权限 | 确认仓库目录可写，模型总共约 63MB |

> 模型文件已在 `.gitignore` 中；`git status` 不应出现模型文件。公开内容请保留署名。

---

### S2 · 填密钥

**目的**：让 DeepSeek 和豆包（或 MiniMax）可用。

```powershell
notepad secrets.toml
```

填这几项（**只填自己的**）：

```toml
[deepseek]
api_key = "sk-你的DeepSeekKey"

[doubao]
api_key = "你的豆包语音Key"
resource_id = "seed-icl-2.0"          # 复刻音色；系统音色改成 seed-tts-2.0
model = "seed-tts-2.0-standard"
voice_id = "S_你自己的音色"            # 没有复刻音色就先换系统音色

# 可选：B 站登录态（不填就匿名，昵称会被打码）
[bilibili]
sessdata = ""
bili_jct = ""
buvid3 = ""
dedeuserid = ""
```

或者用环境变量（优先级更高）：

```powershell
$env:DEEPSEEK_API_KEY = "sk-..."
$env:DOUBAO_API_KEY   = "..."
```

**预期**：文件保存后，**不要把内容贴到聊天/日志/commit**。

**失败分支**：

- 不知道去哪申请 → 停下来问人，不要用别人的 key；
- 豆包没有复刻音色 → 用系统音色（`voice_id=zh_male_jieshuoxiaoming_uranus_bigtts`，`resource_id=seed-tts-2.0`），或切 `voice = "minimax"`；
- B 站登录态不知道从哪来 → 先匿名跑通，昵称打码不影响功能；
- 任何情况下都**不要**为了「先跑起来」去搜一个公开 key。

---

### S3 · 体检

**目的**：在启动前发现缺文件、缺依赖、配置错、端口占用。

```powershell
.\.venv\Scripts\python.exe scripts\check_env.py
```

**预期**：

- 每行以 `[OK]` / `[SKIP]` / `[WARN]` / `[FAIL]` 开头；
- 汇总行有 `OK n / SKIP n / WARN n / FAIL 0`；
- **FAIL 必须为 0**；SKIP 允许（通常是没配的密钥/登录态）。

**失败分支**：

| FAIL 项 | 处理 |
|---|---|
| 代码/配置文件完整性 | 仓库不完整；重新 clone，不要手动拼 |
| Python 依赖 | 回 S1，装 `bot/requirements.txt` |
| `config/live.json` 字段 | 按报错修 JSON（room 正整数、avatar.model 以 `/avatar/model/` 开头） |
| 形象页面文件 | 缺 `avatar/index.html` 或 `serve.py`；重新拉仓库 |
| 仓库目录可写 | 换有写权限的位置，或修目录权限 |

退出码：有 FAIL → `1`，否则 `0`。脚本只读，不会改文件。

---

### S4 · 无密钥冒烟（不花一分钱）

**目的**：在没有任何可用密钥的情况下，验证「装好了、导入链没断、弹幕能连、不崩」。

```powershell
# 4.1 导入链 + 参数
.\.venv\Scripts\python.exe bot\chat_daemon.py --help

# 4.2 离线单测
.\.venv\Scripts\python.exe -m pytest tests -q

# 4.3 只连弹幕、不出声（没 key 也能跑）
.\.venv\Scripts\python.exe bot\chat_daemon.py --voice off
```

**预期**：

- `--help` 正常列出 `--room/--voice/--voice-id/--persona/--audio-device/--volume/--interval/--welcome-interval/--no-kill-previous`；
- 测试通过（退出码 0）；
- `--voice off` 出现：

  ```
  [弹幕] 匿名连接（昵称会被 B 站打码）        # 或「用登录态连接」
  [弹幕] 已连上房间 11235120
  [chat] 房间 11235120  语音=off  人设=...
  ```

  没有 DeepSeek key 时还会出现：

  ```
  [chat] DeepSeek 不可用：...
  [chat] 用兜底大脑继续：欢迎语固定模板，普通弹幕只记录不回复
  ```

  这**不是失败**，是无密钥模式的预期。按 `Ctrl+C` 退出。

**失败分支**：

| 现象 | 处理 |
|---|---|
| `--help` 报 `ModuleNotFoundError` | 没用 `.venv`，或依赖没装；回 S1 |
| `pytest` 报没有 pytest | `.venv\Scripts\python.exe -m pip install -r bot\requirements.txt` |
| 一直「第 N 次连接没成功」 | 网络/防火墙/代理；`Test-NetConnection api.live.bilibili.com -Port 443`，先解决网络 |
| 连上但昵称是 `bili...` | 匿名，正常；要看真名按 S2 配登录态 |
| 进程直接 traceback | 记录完整栈，查 `docs/09-排障.md`；不要改代码绕过 |

> 无密钥冒烟的边界：能连房间、能打印昵称、能触发欢迎事件（固定模板）；普通弹幕**只记录不回复**，因为没大脑；TTS 完全不加载。这是设计行为。

---

### S5 · 启动桌宠形象（默认）

**目的**：确认桌宠插件在跑、接口能连；直播形象由它渲染，不用网页播放器。

```powershell
# 启动/连接桌宠（没有黑窗口；已开则直接复用）
.\scripts\run_avatar.ps1
```

**预期**：

- 打印 `[形象] 渲染方式：大肥鱼桌宠插件（Cubism 5）` 和 `[OK] 接口：...api.json`；
- 桌面上出现大肥鱼；任务栏有 `FishPet.exe`；
- `C:\Users\<你>\大肥鱼插件\api.json` 存在。

**失败分支**：

| 现象 | 处理 |
|---|---|
| 没找到 `FishPet.exe` | 先按插件自己的 `AGENTS.md` 安装/编译；模型放插件 `model\`（来源 BV1KmxY66EZ3） |
| 没找到 `api.json` | 桌宠没启动成功；手动运行 `大肥鱼插件\bin\FishPet.exe`，再重试 |
| 接口连不上 | 检查 `api.json` 的 url/token；重启桌宠 |
| `avatar.renderer` 是 `web` | 默认应为 `plugin`；改 `config/live.json` 的 `avatar.renderer` 为 `"plugin"` |
| 想用旧网页播放器 | 仅适合 Cubism 4 模型；大肥鱼是 Cubism 5，会把脸部图层叠在一起，**不要用** |

> 模型文件不随仓库分发，也不在 `avatar/model/` 里给插件用——插件用自己的 `model\` 目录。

---

### S6 · 验证形象驱动（不接 bot）

**目的**：确认「bot → `/say` → 出声/口型/气泡」这条链路通。插件接口测试不需要密钥。

```powershell
$api = Get-Content "$env:USERPROFILE\大肥鱼插件\api.json" -Raw -Encoding UTF8 | ConvertFrom-Json
$h = @{ Authorization = "Bearer $($api.token)" }
$body = @{ text = '〔歪头〕形象联动测试。' } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$($api.url)/say" -Headers $h -ContentType 'application/json' -Body $body
```

**预期**：桌宠开始说话（气泡 + 口型/歪头）；大约几秒后结束。

**失败分支**：

| 现象 | 处理 |
|---|---|
| 401/403 | `api.json` 的 token 过期/不对；重启桌宠刷新 |
| 200 但没反应 | 桌宠被全屏程序隐藏；关掉全屏/游戏再试 |
| 想验证 TTS + 形象 | 跑 S8，发一条弹幕，听声音 + 看嘴 |
| 旧网页播放器 | 只在 `avatar.renderer="web"` 时用 `avatar/demo_say.py`，大肥鱼模型不要走这条路 |

---

### S7 · 验证 TTS（有密钥才做）

**目的**：把 TTS 从整条链路里单独拎出来验证，避免和弹幕/形象混在一起排障。

```powershell
# 7.1 先干跑：只打印请求体，不联网、不需要 key
.\.venv\Scripts\python.exe tools\make_doubao_demo.py --text "关注肥鱼喵，关注肥鱼谢谢喵" --out tmp\tts_check.mp3 --dry-run

# 7.2 真合成（需要 DOUBAO_API_KEY 或 secrets.toml）
.\.venv\Scripts\python.exe tools\make_doubao_demo.py --text "关注肥鱼喵，关注肥鱼谢谢喵" --out tmp\tts_check.mp3
```

**预期**：

- 7.1 打印 `DRY-RUN out=...` 和请求体 JSON（`speaker`/`model`/`audio_params` 都在）；
- 7.2 打印 `HTTP=200`、`BYTES=<正整数>`、`OUT=...`；
- 用播放器打开 `tmp\tts_check.mp3` 能听到人声。

**失败分支**：

| 现象 | 处理 |
|---|---|
| `没有 DOUBAO_API_KEY` | 回 S2；确认环境变量在**当前窗口**生效（新开窗口要重设） |
| `HTTP=401/403` | key 错/过期/没开通 Seed-TTS；资源 ID 与音色不匹配 |
| `BYTES=0` | `speaker` 不是你的音色；`resource_id` 选错（复刻 `seed-icl-2.0` / 系统 `seed-tts-2.0`） |
| 播放没声 | 不是 TTS 问题，查播放设备/OBS（`docs/09` 第 3 节） |

> 没有豆包 key 也可以跳过 S7，用 MiniMax（改 `config/live.json` 的 `voice` 为 `minimax`）或只做 S4/S6。不要卡在这里。

---

### S8 · 起完整聊天链路

**目的**：弹幕 → DeepSeek → TTS → 形象，全链路。

```powershell
# 窗口 B（关掉 S4 的测试进程）
.\scripts\run_chat.ps1
```

或显式指定：

```powershell
.\scripts\run_chat.ps1 -ChatArgs "--room","11235120","--voice","doubao"
```

**预期**（按顺序出现）：

```
[聊天] 启动 bot\chat_daemon.py（房间里只留一个进程）
[弹幕] 用登录态连接（能拿到真实昵称）        # 或「匿名连接」
[弹幕] 已连上房间 11235120
[chat] 房间 11235120  语音=doubao  人设=config/persona.md
[chat] Ctrl+C 退出
[心跳] 待回=0 欢迎队列=0 已回=0
```

然后用**你自己的账号**在直播间发一条弹幕：

```
[收到] 你的昵称: 测试
[弹幕] 回 @你的昵称：...（情绪）
```

同时：有声音、嘴在动、气泡出现。

**失败分支**：

| 现象 | 处理 |
|---|---|
| 启动两只进程 / 两条回复 | 默认会先杀旧进程；看日志 `[chat] 先结束了上一个...`。仍有问题见 `docs/09` 第 9 节 |
| `[弹幕] DeepSeek 调用失败` | 401/402/网络；单独测 DeepSeek key；确认 `secrets.toml`/env 生效 |
| `[弹幕] 回 ...` 但没有声音 | 看 `[voice] TTS 就绪`；设备名、key、资源 ID；回 S7 |
| 有声音但没字幕/嘴不动 | 回 S6 验证页面；确认 `avatar/state.json` 在更新 |
| 房间号连错 | **立即停止**，核对主播名，改回自己的房间；不要继续播 |

---

### S9 · OBS 与推流

**目的**：把形象和声音送进直播间，并挂上 AI 标识。

1. 先确认 S8 里桌宠在说话、嘴在动；
2. OBS → 来源 → **窗口采集**（或游戏采集）→ 选 `FishPet.exe`：
   - 勾选「允许透明」；如果黑底，换游戏采集 / 换采集方式；
   - 位置和大小在 OBS 里调，不要改桌宠窗口的缩放；
3. 音频：OBS 加「应用程序音频采集」，进程选 `FishPet.exe`（插件自己播放 TTS）；
4. 最上层加文字源：`AI 虚拟主播 · 内容由 AI 生成`；
5. B 站先点「开始直播」拿 rtmp + 直播码，OBS 服务选「自定义」；
6. 码率 4500 kbps 起、音频 ≥256 kbps、关键帧 2 秒。

**预期**：

- OBS 预览里桌宠背景透明、叠在游戏/桌面上；
- 混音器里有 FishPet 的电平；
- 试录 30 秒回放：音画同步、AI 标识全程可见。

**失败分支**：

| 现象 | 处理 |
|---|---|
| 背景黑 | 窗口采集不支持透明 → 换游戏采集并勾「允许透明」；或换 VTube Studio/Spout |
| OBS 没 TTS 电平 | 应用程序音频没选 `FishPet.exe`；或插件声音被系统静音 |
| 观众听不到 | 混音器静音/音轨没勾/推流音频没启用 |
| 推流失败 | 直播码过期；B 站没点开始直播；服务没选「自定义」 |
| 被警告挂机 | 画面长时间不动/无互动；立刻恢复真人值守与互动 |

详见 `docs/07-OBS与推流.md`。

---

### S10 · 收播与收尾

1. 聊天进程 `Ctrl+C`（保存 `bot/data/danmaku_memory.json`，闭嘴）；
2. OBS 停止推流；
3. 桌宠可以留着，也可以退出；下次 `run_avatar.ps1` 会再拉起；
4. 检查没有残留 python 进程：

   ```powershell
   Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*chat_daemon.py*" } |
     Select-Object ProcessId, CommandLine
   ```

5. 确认 `git status` 没有 `secrets.toml`、没有 `tmp/` 产物被误加。

---

## 3. 如何验证每一项（证据要求）

| 验证项 | 命令/操作 | 通过证据 |
|---|---|---|
| 弹幕连接 | `chat_daemon.py --voice off` | 日志 `[弹幕] 已连上房间 11235120` |
| 昵称真实 | 配登录态后看日志 | 不是 `bili` 开头；启动行是「用登录态连接」 |
| 欢迎语 | 让另一个账号进直播间 | 日志 `[进房] 昵称` + `[弹幕] 欢迎...`；结尾「关注肥鱼喵，关注肥鱼谢谢喵」 |
| 欢迎兜底 | 临时把 `DEEPSEEK_API_KEY` 改错/删掉重启 | 日志「欢迎语生成失败（用固定模板兜底）」，但仍有声音 |
| TTS | `tools/make_doubao_demo.py` | `HTTP=200`、`BYTES>0`、播放有声 |
| 形象/口型 | `run_avatar.ps1` + S6 的 `/say` | 桌宠出声、嘴动、气泡；插件接口 200 |
| DeepSeek | 发一条弹幕 | 日志 `[弹幕] 回 @...：...`，1~3 秒内 |
| OBS 声音 | 混音器 | FishPet 有电平、不削顶 |
| OBS 画面 | 预览 | 透明桌宠、位置合适、AI 标识常驻 |
| 合规 | 人工 | 画面/标题/简介三处 AI 标识；有人在值守 |

> 「看到了」不算证据。把关键日志行、命令退出码、截图路径记到交付说明里。

---

## 4. 只用 `--voice off` 做无密钥冒烟（重点）

### 能验证什么

- Python/依赖/导入链；
- 弹幕 WebSocket 连接、进房事件、昵称（是否真名取决于登录态）；
- 冷却/队列/心跳日志；
- 欢迎语兜底模板（没有 DeepSeek key 时）。

### 不能验证什么

- 不会出声（`--voice off` 不加载 `sounddevice`，没声卡也能跑）；
- 普通弹幕不会回复（兜底大脑只记录）；
- 形象不会动（没 TTS 就没 `state.json` 写入；要测形象用 S6 的 `demo_say.py`）。

### 判定

```powershell
.\.venv\Scripts\python.exe bot\chat_daemon.py --voice off
```

- 出现 `[弹幕] 已连上房间 11235120` → 通过；
- 只有 `[弹幕] 第 N 次连接没成功` → 网络/房间问题，**不算通过**；
- 进程 traceback → 失败，记录栈。

---

## 5. 改配置（房间 / 音色 / 人设）

> 改之前先备份/记下原值；改完必须重跑 S3 + S8 的相关验证。**不要连别人房间。**

### 5.1 改房间号

```powershell
notepad config\live.json
# 把 "room": 11235120 改成你自己的房间号
```

或临时用参数：

```powershell
.\scripts\run_chat.ps1 -ChatArgs "--room","你的房间号"
```

**验证**：

- 启动日志的房间号是你填的；
- 核对主播名（B 站直播间页面/控制台「校验房间」）；
- 发一条弹幕能收到。

**失败**：房间号错 → 连到别人直播间，立即停止；不要用别人的房间测试。

### 5.2 改音色

```json
{
  "voice": "doubao",
  "voice_id": "S_你的复刻音色",
  "resource_id": "seed-icl-2.0",
  "model": "seed-tts-2.0-standard"
}
```

- 系统 2.0 音色：`resource_id = "seed-tts-2.0"`，`voice_id` 形如 `zh_male_jieshuoxiaoming_uranus_bigtts`；
- 复刻音色：`resource_id = "seed-icl-2.0"`，音色必须与 key 同账号；
- 改完先跑 S7 的单条合成，再跑 S8。

### 5.3 改人设

```powershell
notepad config\persona.md
```

- 改完下一句生效（每次调用重读），不用重启；
- 保留输出契约：JSON `{"line","emotion"}`、六种情绪、承认 AI；
- 也可以用 `--persona <路径>` 或环境变量 `LIVE_PERSONA_FILE` 指向别的人设。

### 5.4 改节奏/音量

| 字段 | 默认 | 说明 |
|---|---|---|
| `interval` | 25.0 | 普通弹幕最小回复间隔（秒） |
| `welcome_interval` | 8.0 | 欢迎语最小间隔（秒） |
| `volume` | 2.96 | TTS 增益（1.0=原始）；超过 4 容易失真 |
| `audio_device` | `""` | 留空=系统默认；OBS 直播填 `CABLE Input (VB-Audio Virtual Cable)` |

---

## 6. 验收清单（全部勾上才算完成）

> 对应 `sop/verify.yaml` 和 `docs/08-验收清单.md`。

### 环境

- [ ] `scripts/install.ps1` 成功；`.venv` 存在
- [ ] `scripts/check_env.py` 退出码 0，FAIL=0
- [ ] `bot/chat_daemon.py --help` 正常
- [ ] `python -m pytest tests -q` 通过（纯离线）
- [ ] `secrets.toml` 在 `.gitignore` 里；`git status` 看不到它

### 无密钥

- [ ] `chat_daemon.py --voice off` 出现「已连上房间」
- [ ] 无 DeepSeek key 时出现「兜底大脑」两行，不崩
- [ ] 能打印昵称（匿名打码可接受）

### 形象

- [ ] 桌宠插件在跑：`%USERPROFILE%\大肥鱼插件\api.json` 存在，`/call/get_state` 200
- [ ] `run_avatar.ps1` 能连上桌宠；桌面能看到 DeepSeek-chan（大肥鱼）
- [ ] S6 的 `/say` 能让桌宠出声/嘴动/气泡（或 S8 发弹幕验证）
- [ ] OBS 采集 FishPet 窗口，勾选允许透明；位置/大小调好

### TTS/聊天

- [ ] `tools/make_doubao_demo.py --dry-run` 正常
- [ ] 真合成 `HTTP=200` + `BYTES>0`（有 key）
- [ ] `run_chat.ps1` 日志「已连上房间」
- [ ] 发弹幕 1~3 秒内 `[弹幕] 回 @...`
- [ ] 有声音、嘴动、气泡
- [ ] 进房触发欢迎语，结尾是「关注肥鱼喵，关注肥鱼谢谢喵」
- [ ] 模型失败时有固定模板兜底

### 合规

- [ ] 画面常驻「AI 虚拟主播」标识
- [ ] 标题/简介也标注 AI
- [ ] 真人值守，能随时按停
- [ ] 没有「无人值守 24h」承诺
- [ ] 没有真实密钥进入 git/日志/截图
- [ ] 房间号是自己的（不是 11235120 时已核对主播名）

---

## 7. 失败时的总原则

1. **先停，不要继续叠步骤。** 一个变量一个变量改。
2. **按链路定位**：网络 → 弹幕 → DeepSeek → TTS → 播放设备 → state.json → 页面 → OBS。
3. **留下证据**：完整命令、退出码、前 50 行日志、`config/live.json`（不含 key）、`state.json`、浏览器 Console。
4. **不要为了通过验收而**：伪造日志、跳过 FAIL、把 key 写进文件、连别人房间、承诺无人值守。
5. 处理不了就**停下来报告**，说明卡在哪一步、已经试过什么。

### 常见失败速查

| 现象 | 先看 |
|---|---|
| 弹幕连不上 | 网络/房间号/代理；`docs/09` 第 1 节 |
| 昵称打码 | 登录态；`docs/03` 第 2 节 |
| 没声音 | `--voice off` 是否误开；key/设备/OBS；`docs/09` 第 3 节 |
| 形象加载失败 | 是否走 HTTP、端口、模型文件；`docs/09` 第 4 节 |
| 嘴不动 | `?bridge=1`、`state.json` 更新时间；`docs/09` 第 5 节 |
| 端口占用 | `netstat -ano | findstr :8791`；换 `LIVE2D_PORT` |
| 密钥报错 | 401/403、资源 ID 与音色不匹配；`docs/09` 第 8 节 |
| 两个声音 | 多个 `chat_daemon.py`；`docs/09` 第 9 节 |

---

## 8. 交付时报告什么

部署完成后，用这段模板向任务发起者汇报：

```
环境：Windows 版本 / Python 版本 / .venv 已建
体检：check_env 退出码 __，OK __ / SKIP __ / WARN __ / FAIL __
无密钥冒烟：--voice off 是否连上房间 __；兜底大脑是否出现 __
形象：页面 __；demo_say 是否嘴动+气泡 __
TTS：dry-run __；真合成 HTTP __ / BYTES __（没有 key 就写 SKIP）
聊天：房间号 __；发弹幕是否回复 __；欢迎语是否触发 __
OBS：浏览器源 __；音频路由 __；AI 标识 __
合规：标题/简介/画面三处标识 __；有人值守 __
未解决/风险：__
```

**不要**在报告里贴密钥、Cookie、完整直播码。
