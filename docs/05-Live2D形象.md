# 05 · Live2D 形象

> 对应代码：`avatar/index.html`、`avatar/serve.py`、`avatar/demo_say.py`、`bot/avatar_bridge.py`
> 对应模型：`avatar/model/WhaleMaid_v04/whale-maid-facial-v02.model3.json`

![形象实拍](images/live2d-demo.png)

## 1. 它解决什么问题

TTS 只负责「有声音」。直播画面里还需要一个**在呼吸、会张嘴、有表情**的虚拟形象，并且 OBS 能直接把它当透明图层叠在游戏画面上。

这套页面做三件事：

1. 在浏览器里用 pixi.js + Cubism 4 渲染 Live2D 模型；
2. 每 45ms 读一次 `avatar/state.json`，把响度变成 `ParamMouthOpenY`，把情绪变成表情；
3. 在嘴边画一个跟随模型运动的字幕气泡。

**它不依赖系统声音、不依赖面捕、不依赖 VTube Studio。** 声音的包络是 bot 自己算的。

## 2. 为什么必须起本地服务器

模型（`.moc3`、贴图、动作、物理）是页面用 `fetch` 读的。浏览器直接打开 `file://.../index.html` 会被跨域策略拦掉，表现就是「模型加载失败 / 白屏」。

所以：

```powershell
.\scripts\run_avatar.ps1
# 等价于：python avatar/serve.py
# 打开：http://127.0.0.1:8791/avatar/index.html?bridge=1
```

`serve.py` 的根目录是**仓库根**，端口默认 **8791**（可用环境变量 `LIVE2D_PORT` 覆盖）。这样页面里的模型路径 `/avatar/model/...` 和状态文件 `/avatar/state.json` 都能同源访问。

> 不要双击 `index.html`。也不要双击 `avatar/start.cmd` 以外的旧快捷方式——如果它把工作目录设错，模型路径会 404。

## 3. 页面参数

| 参数 | 作用 |
|---|---|
| `?bridge=1` | **启用 bot 驱动**：轮询 `state.json`。OBS 和自测都必须带 |
| `?obs=1` | 隐藏按钮、提示、快捷键栏，只留模型；给 OBS 用 |
| `?say=台词` | 只预览气泡（配合 `&mouth=0.6` 看「正在说话」的样子） |
| `?bubble=off/left/right` | 关气泡 / 固定左侧 / 固定右侧 |
| `?exp=0..5` | 按模型表情顺序固定表情（0 委屈 … 5 害羞） |
| `?mouth=0..1` | 固定嘴开合，方便截图核对 |
| `?model=/avatar/model/...` | 临时换模型 |
| `?motion=0..3` | 指定待机动作 |
| `?auto=0` | 关闭自动表情 |
| `?gain=1.6` | 口型增益（页面侧，默认 1.0） |
| `?debug=1` | 左上角调试面板 |

正式直播用：

```
http://127.0.0.1:8791/avatar/index.html?obs=1&bridge=1
```

## 4. 口型是怎么同步的

不是「猜时间轴」，是**按真实播放的音频块算包络**：

```
TTS 每收到一块 PCM
  → 算 RMS（0~1）
  → 乘增益 3.2，限制到 1.0
  → avatar.level(level)
  → 写 state.json
  → 页面每 45ms 读到，设置 ParamMouthOpenY
  → 一句话播完，silence() 清零，嘴闭上
```

好处：**OBS 静音、耳机没插、甚至音频设备切走，嘴照样动**，因为驱动信号来自播放数据本身，不是声卡回采。

调参：

| 想要 | 改哪 |
|---|---|
| 嘴张得更大 / 更小 | `bot/voice.py` 的 `gain = 3.2`（2.5 含蓄，4.5 夸张） |
| 嘴更跟手 / 更迟钝 | `avatar/index.html` 里 `updateAudio` 的 `rate = 30 / 12` |
| 表情换得太勤 | `avatar/index.html` 的 `autoExpression`（默认 6~14 秒） |

> 这个模型的嘴是**整体开合**，没有 A/I/U/E/O 音素口型。所以是「张嘴大小跟音量走」，不是逐字对型。这是模型资产限制，不是代码问题。

## 5. 六种表情

v04 模型自带 6 个 `.exp3`，页面通过 `ParamExpression` 整数选择器切换（即时切换，不加平滑）：

| 顺序 | 表情 | `ParamExpression` |
|---|---|---|
| 1 | 委屈 | 4 |
| 2 | 生气 | 2 |
| 3 | 惊讶 | 3 |
| 4 | 普通 | 0 |
| 5 | 开心闭眼笑 | 1 |
| 6 | 害羞 | 5 |

- 页面**从 `model3.json` 读表情列表**，不写死；换模型不用改代码。
- 说话时只让 `ParamMouthOpenY` / `ParamMouthForm` 让位给口型，其余部件照常。
- 「惊讶」自带张嘴（`ParamMouthOpenY=0.6`），所以代码在说话时避开它，不说话时才可能自动切到惊讶。
- `emotion` 不是这六个之一时，`avatar_bridge.py` 会丢弃（保持当前表情），不会报错。

### 表情从哪来

`bot/chat.py` 要求 DeepSeek 输出：

```json
{"line": "血不多了，稳一手。", "emotion": "委屈"}
```

`emotion` 直接进 `voice.say(text, emotion=...)` → `avatar.emotion()` → `state.json`。默认 1.05 温度、`response_format=json_object`。

## 6. 字幕气泡

- 文字来源：`state.json` 的 `text`（`avatar_bridge.speech()` 写入）和 `seq`（第几句）。
- 显示时机：**有台词且正在出声**才显示；TTS 还没开口会先等着，不会提前冒。
- 跟随：读模型口部 mesh（`ArtMeshMouthClose`）的顶点重心，每帧 `model.toGlobal()` 投影到屏幕坐标。待机晃头、拖动、滚轮缩放都跟着嘴。
- 收起：一句话播完 `silence()` 清空 `text`，气泡淡出。
- 长度：TTS 一条 ≤40 字，气泡最多 120 字兜底；超长在句末标点收口。
- 关掉：OBS URL 加 `&bubble=off`；固定一侧：`&bubble=left/right`。
- 调样式：`avatar/index.html` 里 `#bubble` 的字号、配色、圆角、最大宽度。

不接 bot 也能看效果：

```powershell
python avatar/demo_say.py "这波吾赌它不敢过来。"
# 页面 URL 要带 ?bridge=1
```

或页面上按 `T`（试字幕）。

## 7. 键盘与鼠标

| 键 | 作用 |
|---|---|
| `1`~`6` | 六种表情（按模型自带顺序） |
| `0` / `Esc` | 恢复默认表情 |
| `A` | 自动表情开关 |
| `L` | 口型开关 |
| `T` | 试字幕（样例句 + 口型） |
| `I` | 换一个待机动作 |
| `H` | 隐藏/显示按钮栏 |
| `R` | 复位缩放和位置 |

鼠标拖动移动模型，滚轮缩放。**只影响构图，不影响 OBS 采集。**

## 8. 放进 OBS

1. 先确认浏览器能打开 `http://127.0.0.1:8791/avatar/index.html?bridge=1` 并看到模型。
2. OBS → 来源 → **浏览器**。
3. URL 填 `http://127.0.0.1:8791/avatar/index.html?obs=1&bridge=1`。
4. 宽 **720** / 高 **900**（或等比放大，如 1080×1350），帧率 30。
5. 勾「关闭源时关闭页面」。
6. 背景默认透明；如果发黑，确认用的是「浏览器源」而不是「媒体源」。

> 想要更大更清晰：**改浏览器源的宽高**，不要只拉 OBS 里的边框，否则会糊。

## 9. 启动顺序

```
① 形象服务（run_avatar.ps1 / start.cmd）   ← 黑窗口别关
② 浏览器或 OBS 打开页面                     ← 先确认模型正常
③ 聊天进程（run_chat.ps1 / chat_daemon.py） ← 开始有口型/表情
```

顺序不是绝对的：bot 先起、页面后开也能工作（页面会读到最新 `state.json`）。但**页面先开**更容易定位问题——先看到模型，再验证 bot 有没有写状态。

## 10. 已知限制

1. 口型是整体开合，不是音素口型。
2. 待机动作自带头/眼曲线，与自动眨眼叠加时偶尔轻微竞争，正常现象。
3. 贴图 4096、moc3 约 2MB，首次加载 2~4 秒；之后走浏览器缓存。
4. 页面只负责展示与驱动；面捕请用 VTube Studio（模型的 `.vtube.json` 映射是另一套）。
5. 只用「捕获系统声音」时不知道在说什么，所以不会凭空出字幕。
6. 改完 `index.html` 必须 `Ctrl+Shift+R` 强刷；OBS 里右键源 →「刷新页面」。

## 11. 授权

- 模型 **WhaleMaid_v04（鲸鱼女仆）** 版权归「牛至的大肥鱼」，仅授权学习交流与个人直播使用，**不得单独再分发或商用**，详见 [NOTICE.md](../NOTICE.md)。
- Cubism 4 Core（`avatar/vendor/live2dcubismcore.min.js`）受 Live2D 专有许可约束，商用前请自行确认 Live2D 的许可条款。
- 换自己的模型：把模型目录放到 `avatar/model/你的模型/`，改 `config/live.json` 的 `avatar.model` 和页面 `?model=`；表情数量/顺序按模型 `model3.json` 自动适配。
