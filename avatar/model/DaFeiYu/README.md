# 大肥鱼（DeepSeek-chan）模型目录（模型文件不提交）

这个目录用来放 **DeepSeek-chan（大肥鱼）** 模型。模型文件**不随本仓库分发**，原因见
仓库根 [NOTICE.md](../../../NOTICE.md)。

## 从哪来

- 作者发布：B 站 **BV1KmxY66EZ3**（神宫凉子，免费配布；工房 0.1 / 群公告网盘）
- 原画及拆分：**神宫凉子**
- Live2D 建模：**霓虹猫_NeonNeko**

## 怎么放

1. 从作者发布页下载并完整解压（不要在压缩包里直接跑）；
2. 在仓库根执行：

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "解压后的模型文件夹"
   ```

   已经装了大肥鱼桌宠插件的，可以直接：

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "$env:USERPROFILE\大肥鱼插件\model\DeepSeek"
   ```

3. 脚本会复制模型并生成 `大肥鱼.web.model3.json`（网页播放器用），页面默认就指向它。

## 目录里应该有什么

```
DaFeiYu/
├── 大肥鱼.model3.json          # 原版（VTube Studio 用，不要改）
├── 大肥鱼.moc3
├── 大肥鱼.physics3.json
├── 大肥鱼.cdi3.json
├── 大肥鱼.4096/texture_00..04.png
├── Animation/IDLE.motion3.json
├── Exp3/*.exp3.json
├── 大肥鱼.web.model3.json      # import_model.ps1 生成
└── web/普通.exp3.json          # import_model.ps1 生成
```

## 不要做

- 不要把整个模型文件夹提交到公开仓库、网盘、素材站或别的平台；
- 不要二次销售模型或它的改版；
- 不要删除/隐藏作者信息，不要冒充作者；
- 公开直播/视频使用请署名：原画/拆分 神宫凉子，建模 霓虹猫_NeonNeko。
