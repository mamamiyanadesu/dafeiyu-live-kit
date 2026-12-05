# 大肥鱼（DeepSeek-chan）· Live2D 网页播放器（旧方案）

> ⚠️ **只适合 Cubism 4 模型。** 大肥鱼是 Cubism 5，这个网页播放器（pixi + Cubism 4）能加载，
> 但脸部图层会叠在一起，**不要用它直播大肥鱼**。默认直播形象请用 **大肥鱼桌宠插件**
> （`config/live.json` 的 `avatar.renderer = "plugin"`，见仓库根 `docs/05-Live2D形象.md`）。
> 下面的说明只在 `renderer="web"` 且换回 Cubism 4 模型时使用。

把 **DeepSeek-chan（大肥鱼）** 这个 Live2D 模型接上**声音驱动口型 + 六种表情 + 待机动作 + 嘴边字幕气泡**，
在浏览器里跑，OBS 可以直接把它当浏览器源。整个目录不依赖机器人进程，也不需要任何密钥。

> 模型文件**不随仓库分发**（作者使用须知禁止重新分发完整模型文件）。
> 第一次使用先看下面的「导入模型」；确认本地已有 `avatar/model/DaFeiYu/大肥鱼.web.model3.json` 再启动。

```
avatar/
├── index.html            # 播放器页面（pixi + cubism4）
├── serve.py              # 本地静态服务器（根=仓库根，端口 8791）
├── start.cmd             # 一键启动：起服务并打开浏览器
├── demo_say.py           # 命令行写 state.json，演示「气泡 + 口型」
├── state.json            # 机器人/演示脚本写给页面读的状态
├── model/DaFeiYu/        # 模型（本地导入，gitignore）：moc3 + 5 张 4096 贴图 + 动作 + 表情 + 物理
│   └── 大肥鱼.web.model3.json   # import_model.ps1 生成的网页版 model3（不修改原文件）
├── vendor/               # pixi.min.js / cubism4.min.js / live2dcubismcore.min.js
└── preview.png           # 实际渲染预览（带嘴边字幕）
```

## 导入模型（第一次必做）

模型来源：B 站 **BV1KmxY66EZ3**（作者 **神宫凉子**；原画/拆分：神宫凉子，Live2D 建模：霓虹猫_NeonNeko）。
从工房 0.1 / 群公告网盘下载并解压后，在仓库根执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "解压后的模型文件夹"
```

例如你的桌宠插件里已经有模型：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "$env:USERPROFILE\大肥鱼插件\model\DeepSeek"
```

脚本会：

1. 把模型复制到 `avatar/model/DaFeiYu/`；
2. 生成网页播放器用的 `大肥鱼.web.model3.json`（原 `大肥鱼.model3.json` 不动）；
3. 生成 `web/普通.exp3.json`（空表情，用于「普通/恢复」）；
4. 打印署名和条款摘要。

`avatar/model/DaFeiYu/` 已在 `.gitignore` 里，**不会提交模型文件**。公开使用请保留署名。

## 启动

在仓库根目录执行任意一种：

```bat
start.cmd
```

```powershell
python avatar/serve.py
```

然后浏览器打开：

```
http://127.0.0.1:8791/avatar/index.html
```

> ⚠️ **不要直接双击 `index.html`**。模型（moc3 / 贴图 / 动作）是页面用 `fetch` 读的，
> `file://` 会被浏览器跨域策略拦掉，只会看到「模型加载失败」。
>
> 首次加载约 3~6 秒（5 张 4096 贴图、moc3 约 16MB），之后走浏览器缓存。
>
> 改了页面文件后用 `Ctrl+Shift+R` 强刷；OBS 里右键浏览器源 →「刷新页面」。
>
> 端口被占用时换一个：PowerShell 用 `$env:LIVE2D_PORT = "8792"; python avatar/serve.py`，
> cmd 用 `set LIVE2D_PORT=8792 && python avatar/serve.py`；网页地址相应改成
> `http://127.0.0.1:8792/avatar/index.html`。
>
> 用 `start.cmd` 时，如果仓库根有 `.venv\Scripts\python.exe` 就优先用它，否则用系统的 `python`。

## 画面操作

| 操作 | 作用 |
|---|---|
| 鼠标拖动 | 移动模型 |
| 滚轮 | 缩放 |
| `1` ~ `6` | 切表情：委屈 / 生气 / 惊讶 / 普通 / 开心闭眼笑 / 害羞 |
| `0` 或 `Esc` | 恢复默认表情 |
| `A` | 自动表情开关（接上 AI 后会自动关掉，避免盖掉 bot 的表情） |
| `L` | 口型开关 |
| `T` | 试字幕：放一句样例，看气泡 + 口型 |
| `I` | 换一个待机动作 |
| `H` | 隐藏 / 显示底部按钮栏 |
| `R` | 复位缩放和位置 |

模型位置、缩放只影响画面构图，不影响 OBS 采集到的比例。

## 接进 OBS

1. OBS → 来源 → **浏览器**；
2. URL 填：
   ```
   http://127.0.0.1:8791/avatar/index.html?obs=1&bridge=1
   ```
3. 建议宽高 **720 × 900**（或等比放大），背景默认透明；`?obs=1` 会隐藏所有按钮和提示；
4. 音频走「应用程序音频采集」或 VB-Cable，画面常驻 AI 标识（合规要求），真人可随时接管。

## 让机器人驱动：`?bridge=1`

页面 URL 带上 `?bridge=1` 后，每 45ms 读一次同目录的 `state.json`
（即 `http://127.0.0.1:8791/avatar/state.json`），字段：

```json
{
  "level": 0.0,       // 0~1 的口型开合（机器人按 TTS 音量包络写）
  "emotion": "",      // 表情名：委屈/生气/惊讶/普通/开心闭眼笑/害羞，空=不改
  "motion": "",       // 动作组：Idle，空=不改
  "text": "",         // 嘴边气泡的台词，空=收起
  "seq": 0,           // 第几句；变了才算新的一句
  "ts": 0             // Unix 秒；超过 6 秒没更新认为是机器人挂了，会收气泡
}
```

- 机器人侧用 `bot/avatar_bridge.py` 写这个文件（默认写到 `<仓库根>/avatar/state.json`）；
- 状态文件由 `serve.py` 以 `Cache-Control: no-store` 返回，读到的永远是新的；
- `state.json` 的 `text` 字段决定气泡内容，**没有文字来源就不会凭空出字幕**；
- 接上 AI 后自动表情关闭，表情只跟 `state.json` 的 `emotion` 走。

## 不接机器人，手动演示

先启动服务，然后：

```powershell
python avatar/demo_say.py "这波吾赌它不敢过来。"
python avatar/demo_say.py --emotion 开心闭眼笑 --hold 6 "谢谢大肥鱼的船！"
```

浏览器打开带 `?bridge=1` 的页面，就会看到模型张嘴 + 嘴边气泡，脚本结束自动收起。
它每 33ms 写一次 `<仓库根>/avatar/state.json`，**正式直播时不要和机器人同时跑**（两边写同一个文件）。

只想看气泡、不放音频：URL 加 `?say=随便一句台词`；想看「正在说话」的样子再加 `&mouth=0.6`。

## URL 参数

| 参数 | 作用 |
|---|---|
| `?obs=1` | 隐藏所有按钮 / 提示（OBS 用） |
| `?bridge=1` | 轮询 `state.json`，由机器人驱动口型/表情/字幕 |
| `?say=台词` | 预览嘴边气泡（不接机器人） |
| `?mouth=0..1` | 固定口型开合（方便截图核对） |
| `?emotion=名字` / `?exp=0..5` | 固定表情（名字或序号） |
| `?motion=0` | 指定待机动作 |
| `?model=/路径/model3.json` | 换别的模型（优先级高于 config/live.json） |
| `?bubble=off/left/right` | 关掉气泡 / 固定放左边 / 固定放右边 |
| `?auto=0` | 关闭自动表情 |
| `?gain=1.6` | 口型增益（默认 1.0） |
| `?debug=1` | 左上角调试面板 |

页面默认模型来自 `config/live.json` 的 `avatar.model`；改配置不用改 HTML。
`?model=` 的优先级最高，方便临时换模型。

## 把页面当组件用

页面暴露了 `window.Whale`，也支持 `postMessage`：

```js
window.Whale.say("这句会显示在嘴边", 1);
window.Whale.clearSay();
window.Whale.setEmotion("害羞");
window.Whale.setLevel(0.6);

iframe.contentWindow.postMessage({ type: "emotion", name: "害羞" }, "*");
iframe.contentWindow.postMessage({ type: "level", value: 0.6 }, "*");
iframe.contentWindow.postMessage({ type: "say", text: "这波稳了。" }, "*");
```

## 表情

页面从 `大肥鱼.web.model3.json` 的 `FileReferences.Expressions` 读六种表情，
与 `bot/persona.py` 的 `EMOTIONS` 一一对应：

| 顺序 | 表情 | 文件 |
|---|---|---|
| 1 | 委屈 | `Exp3/流泪.exp3.json` |
| 2 | 生气 | `Exp3/黑脸.exp3.json` |
| 3 | 惊讶 | `Exp3/圈圈眼.exp3.json` |
| 4 | 普通 | `web/普通.exp3.json`（空表情，恢复用） |
| 5 | 开心闭眼笑 | `Exp3/＞＜.exp3.json` |
| 6 | 害羞 | `Exp3/脸红.exp3.json` |

大肥鱼的表情是 `key1/key2/...` 参数开关（不是 v04 的 `ParamExpression` 选择器）。
页面检测到这种模型后会走「每帧清零情绪键 → 应用当前表情 → 口型覆盖嘴部」的逻辑。
`key8~key13`（眼镜、钢盆、兔牙、冷汗等）没有映射到情绪，保留给以后做配饰。

## 已知限制

1. **口型是整体开合**：模型没有 A/I/U/E/O 音素口型，嘴的大小跟音量走，不是逐字对型。
2. **待机动作只挂了 IDLE**：原模型还有狗尾草/竖手指/脱捕等动作，当前播放器只用一个 Idle；需要再加可改 `大肥鱼.web.model3.json` 的 `Motions`。
3. **字幕气泡需要文字来源**：机器人写 `state.json`，或 `?say=` / `demo_say.py` / `window.Whale.say()`。
   只开「捕获系统声音」时页面不知道在说什么，不会凭空出字幕。
4. 页面只负责「展示 + 驱动」；摄像头面捕请用 VTube Studio（模型目录里的 `.vtube.json` 已配好映射）。
5. 浏览器要求安全上下文才能「捕获系统声音」；`127.0.0.1` 属于安全上下文，正常可用。

## 授权

- 代码：MIT（见仓库根 `LICENSE`）。
- 形象：**DeepSeek-chan（大肥鱼）**，原画/拆分 **神宫凉子**，Live2D 建模 **霓虹猫_NeonNeko**，
  来源 B 站 **BV1KmxY66EZ3**。作者允许个人直播/视频/二创（需署名），**禁止重新分发完整模型文件**。
  详见仓库根 [NOTICE.md](../NOTICE.md)。
- Live2D Cubism Core（`vendor/live2dcubismcore.min.js`）来自 Live2D 官方，受 Live2D 专有许可约束。
