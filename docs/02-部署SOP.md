# 02 · 部署 SOP

> 面向「第一次在这台机器上部署」的人或 Agent。每一步都写清：**目的、命令、预期、失败怎么办**。
> 命令都在**仓库根目录**执行，路径全部相对；不要写死盘符。
> 机器可读版本见 [`sop/deploy.yaml`](../sop/deploy.yaml)；Agent 入口见 [`AGENTS.md`](../AGENTS.md)。

## 0. 总览

```
克隆仓库
  → scripts/install.ps1          建 .venv、装依赖、生成 secrets.toml
  → 填密钥（secrets.toml 或环境变量）
  → scripts/check_env.py         体检：FAIL=0
  → 无密钥冒烟（--voice off / demo_say / pytest）
  → scripts/run_avatar.ps1       形象页（窗口 A）
  → scripts/run_chat.ps1         弹幕聊天（窗口 B）
  → OBS 浏览器源 + VB-Cable + AI 标识
  → 验收清单
```

时间预算（不含申请账号/等审核）：

| 步骤 | 预计 | 备注 |
|---|---|---|
| 克隆 + install.ps1 | 2~5 分钟 | 首次装依赖看网速 |
| 填密钥 | 5 分钟 | 申请账号另算 |
| 体检 + 无密钥冒烟 | 3 分钟 | 不需要联网服务 |
| 形象 + demo_say | 2 分钟 | 首次加载模型 2~4 秒 |
| TTS 单测 | 1 分钟 | 有 key 才做 |
| 完整聊天 | 5 分钟 | 需要能发弹幕的账号 |
| OBS | 10~20 分钟 | 虚拟声卡/场景搭建最花时间 |

## 1. 前置条件

| 必需 | 版本/说明 | 检查 |
|---|---|---|
| Windows | 10/11 | `winver` |
| Python | 3.11+（实测 3.14） | `python --version` |
| Git | 任意较新版本 | `git --version` |
| 浏览器 | Chrome / Edge | 形象页需要 |
| B 站账号 | 能进自己的直播间 | — |
| DeepSeek API Key | 弹幕回复用 | 没有也能跑无密钥冒烟 |
| 豆包语音 Key | 出声用；或 MiniMax | 没有可 `--voice off` |
| OBS | 30+ | 推流用 |
| VB-Cable | 可选，但强烈建议 | 音频路由用 |

> 不需要管理员权限。所有服务只监听 `127.0.0.1`，不对外开放端口。

## 2. 分步部署

### 2.1 克隆并确认目录

**目的**：拿到完整仓库，确认入口和资源都在。

```powershell
git clone <仓库地址> dafeiyu-live-kit
cd dafeiyu-live-kit
Test-Path .\bot\chat_daemon.py
Test-Path .\scripts\import_model.ps1
Test-Path .\samples\doubao\02-test.mp3
```

**预期**：三个 `Test-Path` 都是 `True`。

**失败**：

- 代码/音频缺失 → 克隆被中断；重新 clone；
- 目录里没有 `README.md` → 进错目录。

> Live2D 模型（大肥鱼）**不随仓库分发**（作者条款禁止重新分发完整模型文件），
> 所以这里只检查导入脚本；模型在 2.2.5 从作者发布页导入。

### 2.2 一键安装

**目的**：把运行环境收进仓库内的 `.venv`，不污染系统 Python；同时生成密钥模板。

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

`install.ps1` 做了五件事：

1. 找 Python，检查 ≥3.11（低版本没有 `tomllib`，读不了 `secrets.toml`）；
2. 建 `.venv`；
3. 用 `.venv` 自带的 pip 装依赖（默认不单独升级 pip，避免中文路径/杀毒环境卡住；要升级加 `-UpgradePip`）；
4. 装 `bot/requirements.txt`（openai / httpx / sounddevice / numpy / bilibili-api-python / aiohttp / pytest）；
5. 复制 `config/config.example.toml` → `secrets.toml`（已存在则不覆盖），最后跑一次体检。

**预期**：

```
[OK] Python 3.x
[OK] .venv 已存在        # 或 [..] 建 .venv
[OK] 依赖装完
[OK] 已生成 secrets.toml（下一步填密钥）
```

**失败**：

| 报错 | 原因 | 处理 |
|---|---|---|
| `没找到 Python` | PATH 没有 | 装 Python 3.11+，勾 Add to PATH，重开终端 |
| `Python 3.x 太旧` | <3.11 | 升级 |
| `依赖安装失败` | 网络/代理/镜像 | 设 `PIP_INDEX_URL` 或手动 pip；把完整报错留档 |
| `--CheckOnly` 模式 | 只打印计划 | 去掉 `-CheckOnly` 再跑 |
| 脚本被策略拦 | PowerShell 执行策略 | 用 `-ExecutionPolicy Bypass -File` |

> `install.ps1` 不会填密钥、不会联网提交任何东西。它最后会自动跑 `check_env.py`，缺密钥时是 `SKIP`，正常。

### 2.2.5 导入大肥鱼模型（必须一次）

**目的**：把 **DeepSeek-chan（大肥鱼）** 模型放进 `avatar/model/DaFeiYu/`。
模型来源：B 站 **BV1KmxY66EZ3**（神宫凉子；工房 0.1 / 群公告网盘）。
原画/拆分：神宫凉子；Live2D 建模：霓虹猫_NeonNeko。

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "解压后的模型文件夹"
# 或从已装的大肥鱼桌宠插件：
powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "$env:USERPROFILE\大肥鱼插件\model\DeepSeek"
```

脚本会复制模型、生成网页用的 `大肥鱼.web.model3.json` 和 `web/普通.exp3.json`。

**预期**：`avatar/model/DaFeiYu/大肥鱼.moc3`、`大肥鱼.4096/texture_00..04.png`、
`大肥鱼.web.model3.json` 存在。

**失败**：没下载模型 → 先按作者发布页获取；不要把模型文件提交到仓库（`.gitignore` 已排除）。

## 2.3 填密钥

**目的**：让 DeepSeek 与豆包（或 MiniMax）可用。**这是唯一需要手动填机密的步骤。**

```powershell
notepad secrets.toml
```

字段：

| 段 | 字段 | 用途 |
|---|---|---|
| `[deepseek]` | `api_key` | 弹幕回复；`base_url`/`model` 一般不用改 |
| `[doubao]` | `api_key` | 豆包 TTS |
| | `resource_id` | 复刻音色 `seed-icl-2.0`；系统音色 `seed-tts-2.0` |
| | `model` | `seed-tts-2.0-standard` |
| | `voice_id` | 你的音色；示例值只对作者账号有效 |
| `[minimax]` | `api_key` | 备用 TTS，可选 |
| `[bilibili]` | `sessdata` 等四个 | 可选；不填就匿名读弹幕（昵称打码） |

**优先级**：环境变量 > `secrets.toml` > `config/live.json` > 内置默认。

**安全**：

- `secrets.toml` 在 `.gitignore` 里；不要 `git add -f`；
- 不要用 `echo` / `Write-Host` 打印完整 key；
- 不要把 `secrets.toml` 截图发群；
- 填完可以只验证「有没有」：

  ```powershell
  if ($env:DEEPSEEK_API_KEY) { "env key set" } else { "env key absent" }
  ```

**失败**：

- 豆包没有复刻音色 → 用系统音色（`zh_male_jieshuoxiaoming_uranus_bigtts` + `seed-tts-2.0`），或切 MiniMax；
- 登录态不会拿 → 先匿名，功能不受影响，只是昵称打码；
- 任何情况下都不要用公开/别人的 key。

### 2.4 体检

**目的**：在启动前抓缺文件、缺依赖、配置错、端口占用。

```powershell
.\.venv\Scripts\python.exe scripts\check_env.py
```

它检查：

- Python 版本；
- 代码/配置/脚本是否齐全（含 `scripts/run_chat.ps1`）；
- `config/live.json` 字段（room 正整数、volume/interval 数字、avatar.model 前缀）；
- `config/persona.md` 非空；
- 依赖是否可导入；
- 三把密钥是否存在（只看有无，不打印值）；
- B 站登录态（文件/环境变量/secrets）；
- 模型文件、`avatar/state.json`；
- 仓库目录可写；
- 8791 端口是否空闲。

**预期**：`FAIL 0`，退出码 0。`SKIP` 是「可选/未配置」，不是错误。

**失败**：按 `[FAIL]` 行的提示修；不要用「删掉检查项」的方式绕过。

### 2.5 无密钥冒烟

**目的**：在没有任何付费 key 的情况下，确认代码没写坏、弹幕能连。

```powershell
# 导入链 + 参数
.\.venv\Scripts\python.exe bot\chat_daemon.py --help

# 纯离线单测
.\.venv\Scripts\python.exe -m pytest tests -q

# 只连弹幕、不出声（没 key 也能启动）
.\.venv\Scripts\python.exe bot\chat_daemon.py --voice off
```

**预期**：

- `--help` 列出全部参数；
- 测试通过；
- `--voice off` 日志出现 `[弹幕] 已连上房间 11235120`；
- 没有 DeepSeek key 时出现「兜底大脑」两行，不崩。

**失败**：网络/房间号/依赖；查 `docs/09` 第 1 节。

### 2.6 起形象页

**目的**：先让页面独立跑起来，排除模型/服务/浏览器问题。

```powershell
# 窗口 A，别关
.\scripts\run_avatar.ps1
```

浏览器：

```
http://127.0.0.1:8791/avatar/index.html?bridge=1
```

**预期**：看到大肥鱼（DeepSeek-chan）；待机有呼吸/摆动；背景透明。

**失败**：

- 「模型加载失败」→ 不要双击 `index.html`，必须走 `serve.py`；确认已按 2.2.5 导入模型；
- 端口占用 → `netstat -ano | findstr :8791`，结束旧 python 或换 `LIVE2D_PORT`；
- 模型 404 → 检查 `avatar/model/DaFeiYu/` 与 `avatar/vendor/`；缺模型回 2.2.5。

### 2.7 验证形象驱动

**目的**：确认「写 state.json → 嘴动 + 气泡」，不接 bot、不需要 key。

```powershell
# 窗口 B
.\.venv\Scripts\python.exe avatar\demo_say.py "这波吾赌它不敢过来。"
```

**预期**：模型嘴动、嘴边气泡出现、几秒后收起；`avatar/state.json` 的 `seq`/`level` 在变。

**注意**：正式直播时不要和 bot 同时跑，两边写同一个 `state.json`。

### 2.8 验证 TTS（有 key）

**目的**：把 TTS 单独拎出来，避免和弹幕/形象混在一起排障。

```powershell
# 干跑：只打印请求体，不需要 key
.\.venv\Scripts\python.exe tools\make_doubao_demo.py --text "关注肥鱼喵，关注肥鱼谢谢喵" --out tmp\tts_check.mp3 --dry-run

# 真合成
.\.venv\Scripts\python.exe tools\make_doubao_demo.py --text "关注肥鱼喵，关注肥鱼谢谢喵" --out tmp\tts_check.mp3
```

**预期**：`HTTP=200`、`BYTES>0`、播放有声。

**失败**：401/403 → key/资源 ID；`BYTES=0` → 音色不属于该账号。详见 `docs/04` 第 8 节。

### 2.9 起完整聊天

**目的**：全链路跑通。

```powershell
# 窗口 B（先关掉 2.5 的测试进程）
.\scripts\run_chat.ps1
```

**预期**：

```
[弹幕] 已连上房间 11235120
[chat] 房间 11235120  语音=doubao  人设=config/persona.md
[心跳] 待回=0 欢迎队列=0 已回=0
```

发一条弹幕，1~3 秒内出现 `[弹幕] 回 @...`，同时有声音/嘴动/气泡。

**失败**：按链路「弹幕 → DeepSeek → TTS → 设备 → state.json → 页面」逐段查 `docs/09`。

### 2.10 OBS 与推流

1. 浏览器源 URL：`http://127.0.0.1:8791/avatar/index.html?obs=1&bridge=1`；
2. 720×900、30fps、透明、勾「关闭源时关闭页面」；
3. 音频：bot 输出 `CABLE Input`，OBS 采集 `CABLE Output`；
4. 最上层文字源：`AI 虚拟主播 · 内容由 AI 生成`；
5. B 站先点「开始直播」拿 rtmp + 直播码，OBS 自定义服务；
6. 码率 4500 kbps 起、音频 ≥256 kbps、关键帧 2 秒。

详细版见 `docs/07-OBS与推流.md`。

## 3. 配置项一览

`config/live.json`：

| 字段 | 默认 | 作用 |
|---|---|---|
| `room` | `11235120` | B 站直播间号 |
| `voice` | `"doubao"` | `doubao` / `doubao_v1` / `minimax` / `off` |
| `voice_id` | `"S_xIJN9WRi2"` | 音色（示例，需同账号） |
| `resource_id` | `"seed-icl-2.0"` | 复刻音色资源 ID |
| `model` | `"seed-tts-2.0-standard"` | TTS 模型 |
| `audio_device` | `""` | 空=系统默认；直播填 `CABLE Input (...)` |
| `volume` | `2.96` | TTS 增益 |
| `interval` | `25.0` | 普通弹幕最小回复间隔（秒） |
| `welcome_interval` | `8.0` | 欢迎语最小间隔（秒） |
| `avatar.model` | `/avatar/model/DaFeiYu/大肥鱼.web.model3.json` | 页面默认模型 |

启动参数会覆盖配置；`--help` 看全部。

## 4. 回滚与清理

- 只想重装依赖：删 `.venv` 后重跑 `install.ps1`（**不要删 `secrets.toml`**）。
- 想重置观众记忆：删 `bot/data/danmaku_memory.json`。
- 想重置音量热更新：删 `bot/data/tts_volume.json`。
- 想换端口：`$env:LIVE2D_PORT = "8792"`，页面/OBS 地址同步改。
- 卸载：停进程，删整个仓库目录即可；没有注册表/系统服务残留。

## 5. 部署完成的判定

- `check_env.py` 退出码 0、FAIL=0；
- 无密钥冒烟能连上房间；
- 形象页 + `demo_say.py` 正常；
- 有 key 时 TTS 单测 `BYTES>0`；
- 完整聊天能回弹幕、欢迎语正确；
- OBS 有画面/有电平/AI 标识常驻。

逐项勾选见 [`docs/08-验收清单.md`](08-验收清单.md)。
