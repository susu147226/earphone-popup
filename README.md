# 耳机弹窗项目

华为主题「音频产品回连弹窗」换肤项目：整理官方规范，提供 EffectCraft 与 After Effects 两套自动化工作流，输入背景素材即可输出 2880×1792、7.033 秒、4 MB 以内的交付 MP4，并同时产出可编辑工程。

本文分两部分：

- **一、手动使用**：自己准备素材、运行命令、检查成品
- **二、交给 AI agent 使用**：如何把任务完整地交给一个 agent，以及它必须遵守的边界和验收步骤

## 项目结构

| 路径 | 内容 |
| --- | --- |
| `workflow/` | EffectCraft 工作流：`build.py`、`run.cmd`、`config.json` |
| `workflow/ae/` | After Effects 工作流：`build_ae.py`、`ae_build.jsx`、`config.json` |
| `templates/` | 脱敏后的 AE 模板（已入库），也可替换为自己的模板 |
| `specs/` | 华为耳机弹窗规范整理（速览、原文汇总、交付规格） |
| `analysis/` | 示例视频分析 |
| `samples/` | 本地示例素材，含客户内容（不入库） |
| `input/` | 待处理素材 |
| `output/` | 成品 MP4、工程与收集素材（不入库） |

> 示例素材和生成物可能包含内网地址或客户项目信息，因此不入库；模板已做脱敏后提交。

---

## 这个工作流能做什么

两种模式：

| 模式 | 输入 | 适用场景 |
| --- | --- | --- |
| 背景 + 动画 | `--bg`，可选 `--anim` | 只有背景图/视频/序列，需要自动搭层 |
| 现成工程 | `--project`，可选 `--relink` | 已经有排好层的工程，只需要重链、收素材、渲染 |

每次运行都会输出：

```
output/
├─ <名称>_<尺寸>.mp4          成品视频（harmony 2880x1792 / huawei4 1344x1408）
├─ <名称>.ecproj             可继续编辑的工程（AE 版为 .aep）
└─ <名称>_素材/               工程用到的素材（序列帧在 seq_<id>/ 下）
```

---

## 环境与首次配置

### 依赖

- **EffectCraft 0.26**：默认 `D:\EffectCarft\effectcraft-cli.exe`（注意安装目录拼写是 `EffectCarft`）
- **FFmpeg / FFprobe**：默认 `C:\msys64\mingw64\bin\`
- **Python 3**

AE 版另需 After Effects 与 `aerender.exe`，见 `workflow/ae/README.md`。

### 配置文件

EffectCraft 版的路径和默认参数在 `workflow/config.json`：

| 字段 | 说明 |
| --- | --- |
| `effectcraft_cli` | `effectcraft-cli.exe` 的完整路径 |
| `ffmpeg` / `ffprobe` | FFmpeg 工具路径 |
| `template_aep` | 模板路径，默认 `templates/popup_template.aep` |
| `inner_comp` | 模板里放背景的内层合成名 |
| `outer_comp` | 模板里的输出合成名 |
| `footage_item_id` | 模板里背景素材槽的条目 id（默认 2） |
| `card` | 圆角卡片区域：宽高和中心点，单位是 1440×1792 画布坐标 |
| `sharpen_anim` / `sharpen_amount` / `sharpen_radius` | 动画序列层的锐化开关和参数 |
| `default_spec` | 默认输出规格：`harmony`（鸿蒙）或 `huawei4`（华为 4.0） |
| `specs.harmony` | 鸿蒙规格：2880×1792、7.033 秒、≤4 MB、左内容 + 右白遮罩 |
| `specs.huawei4` | 华为 4.0 规格：1344×1408、6.9 秒、≤2 MB、只有左侧内容 |
| `specs.*.duration_min` / `duration_max` | 时长校验范围 |
| `specs.*.post_filter` | 渲染后的裁切/缩放滤镜（华为 4.0 用） |

> 换模板时，`inner_comp`、`outer_comp`、`footage_item_id`、`card` 可能需要一起调整；如果只是换背景/动画，不用改这些。

### 检查环境

```powershell
python workflow\build.py --help
& "D:\EffectCarft\effectcraft-cli.exe" --version
ffmpeg -version
```

### 模板缓存

首次运行会把 `templates/popup_template.aep` 导入成 `templates/base.ecproj` 并缓存。之后每次运行都复制这份缓存。

**改了 AE 模板后，先删除 `templates/base.ecproj`**，下次运行会重新导入。

---

## 输出规格（`--spec`）

| 规格 | 尺寸 | 时长 | 体积 | 画面 |
| --- | --- | --- | --- | --- |
| `harmony`（默认） | 2880×1792 | 7.033 秒 / 211 帧 | ≤ 4 MB | 左侧内容 + 右侧白色遮罩 |
| `huawei4` | 1344×1408 | 6.9 秒 / 207 帧 | ≤ 2 MB | 只有左侧内容，无右侧遮罩 |

```powershell
python workflow\build.py --bg "背景.mp4" --spec huawei4 --name 华为弹窗
```

华为 4.0 的做法：先按鸿蒙模板渲染 2880×1792 母版，再裁出左栏 1440×1792、缩放到 1344 宽、取上部 1344×1408，最后转码到 2 MB 以内。圆角、背景、动画层、产品图标等设计与鸿蒙版一致。

华为 4.0 **不要求弹窗铺满画布**，可以保留原设计的上下留白；但内部实际弹窗高度至少 **448 px**，与鸿蒙系列一致。

> 华为 4.0 的裁切参数在 `workflow/config.json` 的 `specs.huawei4.post_filter` 里，如果实际交付要求不同的取景范围，可以直接调整这条 FFmpeg 滤镜。

---

## 素材要求

### 背景（`--bg`）

支持三种形式：

| 形式 | 说明 |
| --- | --- |
| 视频 | `.mp4` / `.mov` / `.webm` / `.mkv` 等；短于 7.033 秒会自动循环，长于 7.033 秒会截断 |
| 单张图片 | `.png` / `.jpg` / `.webp` 等；会生成 7.033 秒的静止背景 |
| 图片序列 | 一个文件夹，里面是编号连续的图片；会循环补齐到 211 帧 |

建议背景分辨率不低于 1440×1668，否则放大后会发软。

### 动画（`--anim`，可选）

| 形式 | 说明 |
| --- | --- |
| PNG 序列文件夹 | **推荐**，保留透明通道；循环补齐到 211 帧 |
| 带透明通道的视频 | ProRes 4444、WebM VP9 等；短于 7.033 秒时在 EffectCraft 里循环 |
| 单张图片 | 作为静止叠加层 |

动画层是叠加在背景上的透明层，**必须带 alpha**。普通 H.264 MP4 没有透明通道，叠加后会整块盖住背景，脚本会给出警告。

### 路径建议

- 路径可以带中文和空格，命令里用双引号包住即可
- 不要把素材放在 `output/` 里；工作流会清理自己的工作目录
- 序列帧文件名保持同一前缀和连续编号，例如 `frame_0001.png`、`frame_0002.png`

---

## 一、手动使用

以下命令都在项目根目录（`earphone-popup`）执行。

### 场景 1：只给背景

```powershell
python workflow\build.py --bg "D:\素材\背景.mp4"
```

输出默认叫 `output\背景_2880x1792.mp4`。

也可以给单张图：

```powershell
python workflow\build.py --bg "D:\素材\背景.png" --name 雪山弹窗
```

也可以把背景素材直接拖到 `workflow\run.cmd` 上（纯背景模式）。

华为 4.0 规格：

```powershell
python workflow\build.py --bg "D:\素材\背景.mp4" --spec huawei4 --name 华为4弹窗
```

### 场景 2：背景 + 透明动画

```powershell
python workflow\build.py --bg "D:\素材\背景.mp4" --anim "D:\素材\动画帧"
```

或动画是带 alpha 的视频：

```powershell
python workflow\build.py --bg "D:\素材\背景.png" --anim "D:\素材\角色动画.mov" --name 角色弹窗
```

序列帧的原始帧率不是 30 时，用 `--input-fps` 指定：

```powershell
python workflow\build.py --bg "D:\素材\背景.mp4" --anim "D:\素材\24帧动画" --input-fps 24
```

动画默认按 `contain` 完整显示；想铺满裁切用：

```powershell
python workflow\build.py --bg "D:\素材\背景.mp4" --anim "D:\素材\动画" --anim-fit cover
```

### 场景 3：直接渲染现成工程

例如从微信收到的 `ej.ecproj`：

```powershell
python workflow\build.py --project "D:\素材\ej.ecproj" --relink "D:\素材\ej素材目录"
```

- 工作流会先复制一份工程，再在副本上重链、收素材、渲染，**不会修改原工程**
- `--relink` 指向素材所在目录，脚本会按文件名递归查找并重链
- 不指定 `--comp` 时使用工程当前的激活合成；也可以显式指定：

```powershell
python workflow\build.py --project "D:\素材\ej.ecproj" --relink "D:\素材\ej素材目录" --comp "耳机弹窗"
```

### 参数速查

| 参数 | 说明 |
| --- | --- |
| `--bg` / `--media` | 背景视频、单张图片，或图片序列文件夹 |
| `--anim` | 可选。动画层：PNG 序列文件夹、带透明通道的视频或图片 |
| `--project` | 直接渲染现成的 `.ecproj`（与 `--bg` 二选一） |
| `--relink` | 工程模式可选。素材目录，自动重链缺失素材 |
| `--comp` | 工程模式可选。要渲染的合成名，默认当前激活合成 |
| `--input-fps` | 序列帧的原始帧率，默认 30 |
| `--spec` | 输出规格：`harmony`（默认）或 `huawei4` |
| `--fit` | 背景适配：`cover`（默认，铺满裁切）或 `contain`（完整显示，可能露黑边） |
| `--anim-fit` | 动画适配：`contain`（默认，完整显示）或 `cover`（铺满裁切） |
| `--name` | 输出文件名，默认取背景/工程名 |
| `--out-dir` | 输出目录，默认项目下的 `output/` |
| `--keep` | 保留中间工作目录（含规范化后的素材），方便排查 |
| `--no-sharpen` | 关闭动画序列层的自动锐化 |
| `--config` | 使用另一份配置文件 |

### 运行过程

正常运行时大致会看到：

1. 探测素材尺寸/时长，必要时转码、循环、补齐帧
2. 首次运行导入模板，生成 `templates/base.ecproj`
3. 复制工程，替换背景槽，导入动画，在内层合成中生成独立的「背景」「动画」图层
4. 设置 Bicubic 采样，给动画序列层加 Unsharp Mask
5. 收集素材到 `output/<名称>_素材/`，另存 `output/<名称>.ecproj`
6. 渲染 211 帧（约 50 秒，纯 CPU），按体积自动调整码率
7. 用 ffprobe 校验尺寸、帧数、时长、体积

### 验收成品

```powershell
ffprobe -v error -select_streams v:0 -show_entries stream=width,height,nb_frames:format=duration,size -of default=noprint_wrappers=1 "output\背景_2880x1792.mp4"
```

华为 4.0 把文件名换成 `output\背景_1344x1408.mp4`。

应满足：

| 项目 | `harmony` | `huawei4` |
| --- | --- | --- |
| 尺寸 | 2880×1792 | 1344×1408 |
| 帧数 | 211 | 207 |
| 时长 | ≥ 7 秒（实际 7.033） | 5–7 秒（实际 6.9） |
| 体积 | ≤ 4 MB | ≤ 2 MB |
| 内部弹窗高度 | ≥ 448 px | ≥ 448 px（不要求铺满） |
| 右栏 | 纯白圆角遮罩 | 无，只有左侧内容 |
| 左栏 | 圆角卡片内为背景/动画，卡片外透明 | 同左 |

再抽几帧看画面：

```powershell
ffmpeg -y -ss 1 -i "output\背景_2880x1792.mp4" -frames:v 1 check_1s.png
ffmpeg -y -ss 3 -i "output\背景_2880x1792.mp4" -frames:v 1 check_3s.png
ffmpeg -y -ss 6.5 -i "output\背景_2880x1792.mp4" -frames:v 1 check_6s.png
```

重点看：顶部有没有裁切线、动画透明叠加是否正常、右栏遮罩是否纯白、圆角是否完整。

### 继续编辑

`output/<名称>.ecproj` 已经指向同目录的 `<名称>_素材/`，可以直接用 EffectCraft 打开修改。

- 移动工程时，把 `.ecproj` 和 `_素材` 文件夹一起移动
- 移动后如果提示缺失素材，用 EffectCraft 的 Relink 指到 `_素材`
- 需要保留规范化后的中间素材排查问题时，加 `--keep`，工作目录在 `output/.work_<名称>_<时间戳>/`

### 常见问题

| 现象/报错 | 原因与处理 |
| --- | --- |
| `EffectCraft CLI 不存在` | 改 `config.json` 里的 `effectcraft_cli` |
| `模板不存在` | 确认 `templates/popup_template.aep` 存在 |
| `工程有缺失素材: xxx` | 加 `--relink "素材目录"`，或确认素材文件名没变 |
| `素材未覆盖卡片` | 背景分辨率太小/比例不对；用 `--fit cover` 或换更大的背景 |
| `渲染结果超过 4 MB` | 降低 `config.json` 的 `bitrate_kbps`，或接受更低的码率 |
| 动画发糊 | 源动画分辨率太低；工作流已用 Bicubic + 轻度锐化，根本改善需要更高分辨率的序列帧 |
| 渲染很慢 | 211 帧 2880×1792 纯 CPU 渲染约 50 秒，属正常 |
| 修改模板后没生效 | 删除 `templates/base.ecproj`，重新运行 |

---

## 二、交给 AI agent 使用

### 适合交给 agent 的情况

- 素材路径、输出名已经明确，只需要按固定流程跑
- 需要批量处理多个背景/动画
- 需要 agent 自己检查成品并回报问题

### 交给 agent 前，准备好这些信息

| 信息 | 示例 |
| --- | --- |
| 项目根目录 | `D:\desktop\dsh workspace\earphone-popup` |
| 模式 | 背景+动画，或现成工程 |
| 背景路径 | `D:\素材\bg.mp4` 或帧目录 |
| 动画路径（可选） | `D:\素材\anim` |
| 工程路径（工程模式） | `D:\素材\ej.ecproj` |
| 素材目录（工程模式） | `D:\素材\ej素材` |
| 合成名（可选） | `耳机弹窗` |
| 输出名 | `雪山弹窗` |
| 特殊要求 | 例如「不要锐化」「必须用 cover」 |

### 可直接复制的任务说明

```text
任务：用 earphone-popup 工作流生成耳机弹窗预览视频。

项目目录：D:\desktop\dsh workspace\earphone-popup

模式：背景 + 动画
- 背景：D:\素材\bg.mp4
- 动画：D:\素材\anim（PNG 序列，带 alpha；没有就留空）
- 规格：harmony（鸿蒙）或 huawei4（华为 4.0）
- 输出名：雪山弹窗

要求：
1. 先阅读根目录 README.md 和 workflow/config.json；不要修改配置，除非我明确要求。
2. 不要修改或删除原始素材、用户工程；工作流会在副本上操作。
3. 运行：
   python workflow\build.py --bg "D:\素材\bg.mp4" --anim "D:\素材\anim" --spec harmony --name "雪山弹窗"
4. 完成后必须校验：
   - harmony：2880×1792、211 帧、时长 ≥ 7 秒、体积 ≤ 4 MB
   - huawei4：1344×1408、207 帧、时长 5–7 秒、体积 ≤ 2 MB
   - 输出 .ecproj 和 _素材 文件夹存在，工程无缺失素材
5. 抽取约 1s / 3s / 6.5s 三帧检查：
   - 顶部没有裁切线
   - 左栏动画透明叠加正常
   - 右栏是纯白遮罩
   - 圆角完整
6. 不要提交、推送或上传任何素材/成品；仓库是公开的。
7. 汇报：成品绝对路径、ffprobe 结果、抽帧检查结论、遇到的警告。
```

工程模式把第 3 步换成：

```text
python workflow\build.py --project "D:\素材\ej.ecproj" --relink "D:\素材\ej素材" --comp "耳机弹窗" --spec huawei4 --name "耳机成品"
```

### Agent 的执行步骤

1. **读文档和配置**：确认 `workflow/config.json` 里的 EffectCraft、FFmpeg 路径有效
2. **检查输入**：素材/工程存在；工程模式确认 `--relink` 目录正确
3. **运行命令**：保存完整 stdout/stderr；失败时先读错误，不要盲目重试
4. **校验元数据**：ffprobe 检查尺寸、帧数、时长、体积
5. **抽帧检查**：至少 1s/3s/6.5s 三帧，重点看顶部边缘、动画透明度、右栏遮罩
6. **检查工程**：输出 `.ecproj` 和 `_素材` 是否齐全；用 EffectCraft CLI `info --json` 确认 `missing` 为空
7. **汇报**：给出成品绝对路径和以上检查结果，不要只说「完成了」

### Agent 的边界

- **不要修改** `templates/popup_template.aep`、`workflow/config.json`，除非用户明确要求
- **不要删除** 原始素材、用户工程、`output/<名称>_素材/` 之外的文件
- **不要** 把素材、成品、`.ecproj` 提交到公开仓库；仓库只放代码、规范、脱敏模板
- **不要** 在未确认的情况下切换 `--fit` / `--anim-fit` / 关闭锐化
- 渲染失败时先报告错误和日志，不要通过改分辨率、改时长来「绕过」校验

### Agent 验收清单

```text
[ ] output/<名称>_<尺寸>.mp4 存在（harmony 为 2880x1792，huawei4 为 1344x1408）
[ ] ffprobe 尺寸与所选规格一致
[ ] ffprobe 帧数/时长符合：harmony 211 帧、≥7 秒；huawei4 207 帧、5–7 秒
[ ] 体积符合：harmony ≤4 MB；huawei4 ≤2 MB
[ ] 1s / 3s / 6.5s 三帧画面正常
[ ] 顶部无裁切/露边
[ ] 内部弹窗高度 ≥ 448 px（华为 4.0 不要求铺满）
[ ] 左栏动画透明度正常
[ ] harmony 右栏纯白遮罩；huawei4 无右栏
[ ] output/<名称>.ecproj 存在
[ ] output/<名称>_素材/ 存在
[ ] 工程 info 里 missing 为空
```

---

## 附：工作流原理

### 图层结构

动画和背景是**内层合成里两个独立图层**，打开工程就能分别选中、调整位置和大小，不需要进入嵌套合成：

```
CA01.mp4 合成 1 (1440×1792)
├─ 形状图层 2        光扫（模板）
├─ 动画遮罩          形状图层 1 的副本，给动画层做圆角遮罩
├─ 动画              PNG 序列 / 带 alpha 的视频（可独立调整）
├─ 形状图层 1        卡片遮罩（模板）
└─ 背景              背景素材（可独立调整）
```

`背景` 以 cover 铺满卡片区域，`动画` 以 contain 完整显示；两者都沿用模板的圆角遮罩、光扫效果和右栏白色遮罩。

> 早期版本把两层包在 `popup_content` 嵌套合成里，导致只能在图层上整体移动。现已改为独立图层；如果打开的是旧工程，双击 `popup_content` 图层进入内部即可分别调整。

### 画质

- 所有图层切到 **Bicubic（双三次）采样**；EffectCraft 从 AE 导入工程时默认 Bilinear，放大素材会明显发糊
- 对 `Image Sequence` 动画层自动加 **Unsharp Mask**（Amount 40 / Radius 1.0），已有同效果不会重复添加
- 可用 `--no-sharpen` 关闭；参数在 `config.json` 的 `sharpen_*`
- 清晰度上限由源素材决定：源动画只有 540×960 时，放大到 2.3 倍不可能像原生 4K 一样锐利；提供 1080×1920 或更高的序列帧会明显更好

### 交付规格

**鸿蒙系列（`harmony`）**

- MP4 / H.264，2880×1792，30 fps，211 帧 / 7.033 秒，≤ 4 MB
- 左栏：圆角卡片内为「背景 + 动画」，卡片外透明（MP4 中以黑色承载）
- 右栏：纯白圆角遮罩
- 内部弹窗高度至少 448 px

**华为 4.0（`huawei4`）**

- MP4 / H.264，1344×1408，30 fps，207 帧 / 6.9 秒，≤ 2 MB
- 只有左侧内容，无右侧白色遮罩
- 时长 5–7 秒，其余设计与鸿蒙系列一致
- 弹窗不必铺满画布，内部弹窗高度至少 448 px

详见 `specs/10_预览视频交付规格.md` 和 `specs/11_华为4.0耳机弹窗交付规格.md`。

### AE 版

AE 版的入口是 `workflow/ae/build_ae.py`，用法与 EffectCraft 版基本一致，详见 `workflow/ae/README.md`。

### 注意

- 渲染 211 帧约 50 秒（纯 CPU）
- 模板里右栏的白色卡片来自「同一合成 + 色相/饱和度亮度 100」，不要手动改成别的白色图层
- 改了 AE 模板后，删除 `templates/base.ecproj`，下次运行会重新导入
