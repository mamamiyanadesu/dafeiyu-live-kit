# 05 · Live2D 形象

> 默认代码：`bot/pet_bridge.py`、`bot/voice.py`、`scripts/run_avatar.ps1`
> 默认渲染器：**大肥鱼桌宠插件（Cubism 5 Native）**
> 旧网页方案：`avatar/index.html`、`avatar/serve.py`、`avatar/demo_say.py`、`bot/avatar_bridge.py`（只适合 Cubism 4）

![形象实拍](images/live2d-demo.png)

## 0. 先选渲染方式（重要）

大肥鱼模型是 **Cubism 5**。仓库原来的网页播放器（pixi + Cubism 4）**能加载，但脸部图层会叠在一起**
（看起来像好几张脸叠着），不能用于直播。默认改用用户现在在用的 **大肥鱼桌宠插件**：

```
bot/voice.py  ── 每句 TTS 落成 logs/tts/*.wav ──▶  桌宠插件 /say  ──▶  出声 + 口型 + 表情 + 气泡
                                                    │
                                                    └── 透明窗口 ──▶ OBS 窗口/游戏采集
```

- 优点：Cubism 5 Native 渲染，和桌面上看到的一致；口型按 wav 音量；支持〔表情/动作〕。
- 要求：本机装好 `大肥鱼插件`（`bin\FishPet.exe` + `api.json`），模型放在插件自己的 `model\`。
- `config/live.json` 默认 `"avatar": {"renderer": "plugin"}`。
- **网页播放器**只在 `renderer="web"` 且模型是 Cubism 4 时使用；大肥鱼不要走网页。

## 0.1 模型从哪来、为什么不带在仓库里

形象是 **DeepSeek-chan（大肥鱼）**：

- 原画及拆分：**神宫凉子**
- Live2D 建模：**霓虹猫_NeonNeko**
- 来源：B 站 **BV1KmxY66EZ3**（作者免费配布；工房 0.1 / 群公告网盘）

作者的使用须知明确：**禁止擅自重新分发完整模型文件**，也禁止二次销售/冒充作者。因此本仓库
只带播放器和导入脚本，**不带模型本体**；模型文件已在 `.gitignore` 中排除。

> 允许个人直播、录播、视频、二创，以及平台打赏/会员/创作激励等正常收益；公开内容请署名。

## 1. 导入模型（第一次必做）

先从作者发布页下载并**完整解压**，确认文件夹里有 `大肥鱼.model3.json`，然后：

```powershell
# 从解压目录
powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "解压后的模型文件夹"

# 或从已装的大肥鱼桌宠插件
powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "$env:USERPROFILE\大肥鱼插件\model\DeepSeek"
```

脚本会：

1. 复制模型到 `avatar/model/DaFeiYu/`；
2. 生成 `大肥鱼.web.model3.json`（网页播放器用；原 `大肥鱼.model3.json` 不改）；
3. 生成 `web/普通.exp3.json`（空表情，供「普通/恢复」用）；
4. 打印署名和条款摘要。

`avatar/model/DaFeiYu/` 里完整的结构见 [avatar/model/DaFeiYu/README.md](../avatar/model/DaFeiYu/README.md)。

## 2. 为什么必须起本地服务器

模型（`.moc3`、5 张 4096 贴图、动作、物理）是页面用 `fetch` 读的。浏览器直接打开
`file://.../index.html` 会被跨域策略拦掉，表现就是「模型加载失败 / 白屏」。

```powershell
.\scripts\run_avatar.ps1
# 等价于：python avatar/serve.py
# 打开：http://127.0.0.1:8791/avatar/index.html?bridge=1
```

`serve.py` 的根目录是**仓库根**，端口默认 **8791**（可用环境变量 `LIVE2D_PORT` 覆盖）。
页面里的模型路径 `/avatar/model/...` 和状态文件 `/avatar/state.json` 都能同源访问。

> 不要双击 `index.html`。首次加载约 3~6 秒（5 张贴图 + 16MB moc3），之后走浏览器缓存。

## 3. 页面参数

| 参数 | 作用 |
|---|---|
| `?bridge=1` | **启用 bot 驱动**：轮询 `state.json`。OBS 和自测都必须带 |
| `?obs=1` | 隐藏按钮、提示、快捷键栏，只留模型；给 OBS 用 |
| `?say=台词` | 只预览气泡（配合 `&mouth=0.6` 看「正在说话」的样子） |
| `?bubble=off/left/right` | 关气泡 / 固定左侧 / 固定右侧 |
| `?emotion=名字` | 按名字固定表情（委屈/生气/惊讶/普通/开心闭眼笑/害羞） |
| `?exp=0..5` | 按模型表情顺序固定表情（0 委屈 … 5 害羞） |
| `?mouth=0..1` | 固定嘴开合，方便截图核对 |
| `?model=/avatar/model/...` | 临时换模型（优先级高于 `config/live.json`） |
| `?motion=0` | 指定待机动作 |
| `?auto=0` | 关闭自动表情 |
| `?gain=1.6` | 口型增益（页面侧，默认 1.0） |
| `?debug=1` | 左上角调试面板 |

正式直播用：

```
http://127.0.0.1:8791/avatar/index.html?obs=1&bridge=1
```

页面默认模型来自 `config/live.json` 的 `avatar.model`；改配置不用改 HTML。接上 AI
（`?bridge=1`）后自动表情会自动关闭，避免 8~16 秒后把 bot 刚切的表情随机盖掉。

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

好处：**OBS 静音、耳机没插、甚至音频设备切走，嘴照样动**，因为驱动信号来自播放数据本身，
不是声卡回采。

调参：

| 想要 | 改哪 |
|---|---|
| 嘴张得更大 / 更小 | `bot/voice.py` 的 `gain = 3.2`（2.5 含蓄，4.5 夸张） |
| 嘴更跟手 / 更迟钝 | `avatar/index.html` 里 `updateAudio` 的 `rate = 30 / 12` |
| 表情换得太勤 | `avatar/index.html` 的 `autoExpression`（默认 8~16 秒，接 AI 后关闭） |

> 这个模型的嘴是**整体开合**，没有 A/I/U/E/O 音素口型。所以是「张嘴大小跟音量走」，
> 不是逐字对型。这是模型资产限制，不是代码问题。

## 5. 六种表情（大肥鱼的 key 参数）

大肥鱼的表情不是 v04 的 `ParamExpression` 整数选择器，而是 `Exp3/*.exp3.json` 里的
**`key1`/`key2`/… 参数开关**。`tools/make_web_model.py` 会把它们挂到网页 model3 上：

| 顺序 | 表情 | 文件 | 参数 |
|---|---|---|---|
| 1 | 委屈 | `Exp3/流泪.exp3.json` | `key2=1` |
| 2 | 生气 | `Exp3/黑脸.exp3.json` | `key1=1` |
| 3 | 惊讶 | `Exp3/圈圈眼.exp3.json` | `key3=1`，`key4/5/6=0` |
| 4 | 普通 | `web/普通.exp3.json` | 空（恢复默认） |
| 5 | 开心闭眼笑 | `Exp3/＞＜.exp3.json` | `key5=1` |
| 6 | 害羞 | `Exp3/脸红.exp3.json` | `key7=1` |

页面检测到 `key*` 参数后会走专门的分支：

```
每帧先把 key1/key2/key3/key4/key5/key7 归零
  → 应用当前表情的参数
  → 最后让口型覆盖 ParamMouthOpenY / ParamMouthForm
```

这样切表情不会残留上一层（比如「生气」的黑脸不会带到「害羞」）。
`key8~key13`（眼镜、钢盆、兔牙、冷汗等）没有映射到情绪，保留给以后做配饰。

- 页面**从 web model3 的 `Expressions` 读表情列表**，名字/顺序仍与 `bot/persona.py` 的 `EMOTIONS` 一致；
- `emotion` 不是这六个之一时，`avatar_bridge.py` 会丢弃（保持当前表情），不会报错；
- 想加「爱心眼」「屑屑眼」等，在 `tools/make_web_model.py` 的 `EMOTION_FILES` 里加一行，
  再改 `avatar/index.html` 的 `KEY_EXPR_IDS` 即可（注意每个 key 对应哪个参数）。

## 6. 字幕气泡

- 文字来源：`state.json` 的 `text`（`avatar_bridge.speech()` 写入）和 `seq`（第几句）。
- 显示时机：**有台词且正在出声**才显示；TTS 还没开口会先等着，不会提前冒。
- 跟随：读模型口部 mesh（`Mouth`/`口`/`嘴` 的 drawable）的顶点重心，每帧 `model.toGlobal()`
  投影到屏幕坐标。待机晃头、拖动、滚轮缩放都跟着嘴；模型没有嘴部 mesh 时退化为按包围盒估算。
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
① 导入模型（只做一次：scripts\import_model.ps1）
② 形象服务（run_avatar.ps1 / start.cmd）   ← 黑窗口别关
③ 浏览器或 OBS 打开页面                     ← 先确认模型正常
④ 聊天进程（run_chat.ps1 / chat_daemon.py） ← 开始有口型/表情
```

顺序不是绝对的：bot 先起、页面后开也能工作（页面会读到最新 `state.json`）。但**页面先开**
更容易定位问题——先看到模型，再验证 bot 有没有写状态。

## 10. 已知限制

1. 口型是整体开合，不是音素口型。
2. 待机动作只挂了 `Animation/IDLE.motion3.json`；原模型还有狗尾草/竖手指/脱捕等动作，
   需要时在 `大肥鱼.web.model3.json` 的 `Motions` 里加。
3. 贴图 5×4096、moc3 约 16MB，首次加载 3~6 秒；之后走浏览器缓存。
4. 页面只负责展示与驱动；面捕请用 VTube Studio（模型的 `.vtube.json` 映射是另一套）。
5. 只用「捕获系统声音」时不知道在说什么，所以不会凭空出字幕。
6. 改完 `index.html` 必须 `Ctrl+Shift+R` 强刷；OBS 里右键源 →「刷新页面」。

## 11. 授权

- 模型 **DeepSeek-chan（大肥鱼）**：原画/拆分 **神宫凉子**，Live2D 建模 **霓虹猫_NeonNeko**，
  来源 B 站 **BV1KmxY66EZ3**（神宫凉子免费配布）。
  作者允许个人直播/视频/二创（需署名），**禁止重新分发完整模型文件、禁止二次销售、禁止冒充作者**。
  详见 [NOTICE.md](../NOTICE.md)。
- 本仓库不包含模型文件；`avatar/model/DaFeiYu/` 只有导入说明。
- Cubism Core（`avatar/vendor/live2dcubismcore.min.js`）受 Live2D 专有许可约束，商用前请自行确认。
- 换自己的模型：把模型目录放到 `avatar/model/你的模型/`，改 `config/live.json` 的 `avatar.model`
  和页面 `?model=`；表情数量/顺序按模型 `model3.json` 自动适配（如果是 `key*` 型表情，需按上面
  的 key 逻辑补映射）。
