# 耳机弹窗预览视频工作流

给定背景素材，可选再给一层透明动画，自动在 EffectCraft 中合成、套用圆角卡片模板，渲染出符合交付要求的 MP4。

> AE 版在 `workflow/ae/`，用法相同，见 [ae/README.md](ae/README.md)。

## 环境

- EffectCraft 0.26（`D:/EffectCarft/effectcraft-cli.exe`）
- FFmpeg / FFprobe（`C:/msys64/mingw64/bin/`）
- Python 3

路径都在 `workflow/config.json` 里，换机器改这里即可。

## 用法

只需背景：

```powershell
python workflow\build.py --bg "D:\素材\背景.mp4"
```

背景 + 透明动画：

```powershell
python workflow\build.py --bg "D:\素材\背景.mp4" --anim "D:\素材\动画帧"
python workflow\build.py --bg "D:\素材\背景.png" --anim "D:\素材\角色动画.mov"
```

也可以把背景素材直接拖到 `workflow\run.cmd` 上。

### 直接渲染现成工程

如果已经有一个排好层的 EffectCraft 工程（例如从微信收到的 `ej.ecproj`），可以直接渲染：

```powershell
python workflow\build.py --project "ej.ecproj" --relink "工程素材目录"
```

- `--relink` 会在**工作副本**上自动重链缺失素材，不会改动原工程
- 不指定 `--comp` 时使用工程的当前激活合成
- 工程素材齐全时可省略 `--relink`

### 参数

| 参数 | 说明 |
| --- | --- |
| `--bg` / `--media` | 背景视频、单张图片，或图片序列文件夹 |
| `--anim` | 可选。动画层：PNG 序列文件夹、带透明通道的视频或图片 |
| `--project` | 直接渲染现成的 `.ecproj`（与 `--bg` 二选一） |
| `--relink` | 工程模式可选。素材目录，自动重链缺失素材 |
| `--comp` | 工程模式可选。要渲染的合成名，默认当前激活合成 |
| `--input-fps` | 序列帧的原始帧率，默认 30 |
| `--fit` | 背景适配：`cover`（默认，铺满裁切）或 `contain` |
| `--anim-fit` | 动画适配：`contain`（默认，完整显示）或 `cover` |
| `--name` | 输出文件名，默认取背景素材名 |
| `--out-dir` | 输出目录，默认项目下的 `output/` |
| `--keep` | 保留中间工作目录和 `.ecproj`，方便手动检查 |

## 输出

每次运行会同时产出三样东西：

```
output/
├─ <名称>_2880x1792.mp4      成品视频
├─ <名称>.ecproj             可直接用 EffectCraft 打开修改的工程
└─ <名称>_素材/               工程用到的素材（序列帧在 seq_<id>/ 下）
```

视频规格：

- MP4 / H.264，2880 × 1792，30 fps，7.033 秒（211 帧，不少于 7 秒）
- 体积自动控制在 4 MB 以内（超限自动降码率重渲）
- 左栏：圆角卡片内为「背景 + 动画」，卡片外透明（MP4 中以黑色承载）
- 右栏：纯白圆角遮罩

`.ecproj` 已经指向同目录下的 `<名称>_素材/`，不再依赖原始素材位置；整个 `output/<名称>_素材` 和 `.ecproj` 一起移动即可继续编辑（移动后如提示缺失，用 EffectCraft 的 Relink 指到素材文件夹即可）。

## 图层结构

有动画时，工作流会在工程里新建一个 `popup_content` 合成：

```
popup_content (1440×1792)
├─ 动画层（PNG 序列 / 带 alpha 的视频）
└─ 背景层（cover 铺满卡片区域）
```

然后用这个合成替换模板里原本的背景图层，**圆角遮罩、光扫效果和右栏白色遮罩全部沿用模板**。

动画层要求：

- 推荐 PNG 序列（保留 alpha），或 ProRes 4444 / WebM 等带透明通道的格式
- 普通 H.264 MP4 没有 alpha，叠加后会整块盖住背景，脚本会给出警告

## 画质

- 工作流会把所有图层切到 **Bicubic（双三次）采样**。EffectCraft 从 AE 导入工程时默认是 Bilinear，放大素材会明显发糊。
- 对 `Image Sequence` 动画层自动加 **Unsharp Mask**（Amount 40 / Radius 1.0），补偿放大带来的软化；已有同效果不会重复添加。
- 可用 `--no-sharpen` 关闭锐化；在 `config.json` 里调整 `sharpen_anim` / `sharpen_amount` / `sharpen_radius`。
- 清晰度上限由源素材决定：示例里的充电动画只有 **540×960**，工程里被放大到约 2.3 倍，因此不可能像原生 4K 一样锐利。如果能提供 1080×1920 或更高的序列帧，效果会明显更好。

## 流程

1. 背景规范化：视频截取/循环到 7.033 秒；静帧生成 7.033 秒；序列帧循环补齐到 211 帧
2. 动画规范化：序列帧循环补齐到 211 帧（保留 alpha）；视频短于 7.033 秒时在 EffectCraft 里循环
3. 首次运行把 `templates/popup_template.aep` 导入为 `templates/base.ecproj` 并缓存
4. 复制工程 → 替换背景素材槽 → 导入动画 → 新建内容合成并替换模板背景图层
5. 结构校验：背景矩形必须完全覆盖卡片，否则直接报错
6. 渲染 H.264，按体积自动调整码率
7. 用 ffprobe 校验尺寸、时长、体积

## 注意

- 渲染 211 帧约 50 秒（纯 CPU）
- 改了 AE 模板后，删除 `templates/base.ecproj`，下次运行会重新导入
- 模板里右栏的白色卡片来自「同一合成 + 色相/饱和度亮度 100」，不要手动改成别的白色图层
- 需要手动微调时加 `--keep`，用 EffectCraft 打开输出目录里的 `.ecproj`
