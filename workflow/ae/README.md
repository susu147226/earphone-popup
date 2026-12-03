# AE 版耳机弹窗工作流

这是 EffectCraft 版的 AE 对应版本：用 After Effects 的 ExtendScript 建层/重链/收素材，
`aerender` 渲染 PNG 序列，FFmpeg 编码成符合交付要求的 MP4。

> 本机没有安装 After Effects，**这套脚本尚未实机验证**。请先在装有 AE 的机器上跑一次，
> 如果输出模块模板名称对不上，按下面的说明改 `config.json`。

## 前置

- After Effects（建议 2020 及以上，需 ExtendScript 与 `aerender.exe`）
- Python 3
- FFmpeg / FFprobe（`config.json` 里配置路径）
- AE 的输出模块模板：默认用 `PNG Sequence`（中文版可能是 `PNG 序列`）
- AE 的渲染设置模板：默认用 `Best Settings`（中文版可能是 `最佳设置`）

## 配置

编辑 `workflow/ae/config.json`：

| 字段 | 说明 |
| --- | --- |
| `afterfx` | `AfterFX.exe` 完整路径；留空自动在 Program Files 里找 |
| `aerender` | `aerender.exe` 完整路径；留空自动找 |
| `ffmpeg` / `ffprobe` | FFmpeg 路径 |
| `template_aep` | 背景+动画模式使用的 AE 模板 |
| `inner_comp` | 模板里放背景的内层合成名 |
| `outer_comp` | 模板里的输出合成名 |
| `png_om_template` | AE 输出模块模板名（渲染 PNG 序列） |
| `rs_template` | AE 渲染设置模板名 |
| `card` | 圆角卡片区域（与 EffectCraft 版一致） |
| `sharpen_*` | 动画序列层的 Unsharp Mask 参数 |

**中文版 AE 的模板名通常是本地化的**，例如 `PNG 序列`、`最佳设置`。如果 `aerender`
报“output module template not found”，打开 AE 的渲染队列，查看 Output Module 下拉框里的
实际名称，填到 `png_om_template` / `rs_template` 即可。

## 用法

处理现成工程（对应 EffectCraft 的 `--project --relink`）：

```powershell
python workflow\ae\build_ae.py --project "D:\素材\耳机.aep" --relink "D:\素材\耳机" --comp "耳机弹窗"
```

给背景 + 透明动画自动建层：

```powershell
python workflow\ae\build_ae.py --bg "背景.mp4" --anim "动画帧目录"
python workflow\ae\build_ae.py --bg "背景.png" --anim "角色.mov"
```

### 输出规格

| 规格 | 尺寸 | 时长 | 体积 | 画面 |
| --- | --- | --- | --- | --- |
| `harmony`（默认） | 2880×1792 | 7.033 秒 / 211 帧 | ≤ 4 MB | 左侧内容 + 右侧白色遮罩 |
| `huawei4` | 1344×1408 | 6.9 秒 / 207 帧 | ≤ 2 MB | 只有左侧内容 |

华为 4.0 不要求弹窗铺满画布，内部弹窗高度至少 448 px，与鸿蒙版一致。

```powershell
python workflow\ae\build_ae.py --bg "背景.mp4" --spec huawei4 --name 华为弹窗
```

华为 4.0 同样是先渲染 2880×1792 母版 PNG 序列，再裁出左栏、缩放到 1344×1408 后转码。

## 输出

```
output/
├─ <名称>_<尺寸>.mp4          成品视频（harmony 2880x1792 / huawei4 1344x1408）
├─ <名称>.aep                可直接用 AE 打开修改的工程
└─ <名称>_素材/               收集后的素材（序列帧在 seq_<id>/ 下）
```

## 流程

1. Python 规范化素材：视频循环/截到目标时长（鸿蒙 7.033 秒 / 华为 4.0 6.9 秒），序列帧补齐到 211 / 207 帧（保留 alpha）
2. 生成 `job.jsx`，调用 `AfterFX.exe -r`：
   - 工程模式：按文件名递归重链缺失素材
   - 背景模式：导入背景/动画，建 `popup_content` 合成，替换模板背景层
   - 所有图层切 Bicubic；给 `Image Sequence` 层加 Unsharp Mask
   - 收集素材到输出目录，另存 `<名称>.aep`
3. `aerender.exe` 渲染 2880×1792 PNG 序列（鸿蒙 211 帧 / 华为 4.0 207 帧）；华为 4.0 再裁切缩放到 1344×1408
4. FFmpeg 编码 H.264，按 4MB 上限自动调整码率
5. ffprobe 校验尺寸、时长、体积

## 交给 AI agent 使用

AE 版的入口是 `workflow/ae/build_ae.py`。任务说明、执行步骤和验收清单与根目录 README 的
[「二、交给 AI agent 使用」](../../README.md#二交给-ai-agent-使用) 相同，把命令换成：

```powershell
python workflow\ae\build_ae.py --project "耳机.aep" --relink "素材目录" --comp "耳机弹窗"
python workflow\ae\build_ae.py --bg "背景.mp4" --anim "动画帧目录" --spec huawei4
```

交给 agent 时额外注明：

- 先确认 `workflow/ae/config.json` 里的 `afterfx`、`aerender` 路径有效
- 中文版 AE 的输出模块模板名通常是 `PNG 序列` / `最佳设置`，不是英文默认值；报模板找不到时改配置
- AE 首选项需勾选「允许脚本写入文件和访问网络」
- 运行前关闭 AE，避免脚本被现有实例接管
- 本机没有 AE 时无法完成 AE 版验证，失败时让 agent 回报 `output/<名称>_ae_error.log`

## 注意

- **先在 AE 首选项里勾选** `脚本和表达式 → 允许脚本写入文件和访问网络`（Preferences → Scripting & Expressions → Allow Scripts to Write Files and Access Network），否则收集素材和写状态文件会失败。
- **运行前先关闭 AE**。`AfterFX.exe -r` 会打开脚本中的工程，并替换当前打开的项目；如果 AE 已经在运行，可能把脚本交给现有实例执行。
- AE 构建脚本结束时会 `app.quit()`；如果 AE 没退出，Python 会在超时后结束进程。
- 渲染 PNG 序列会比较占磁盘（鸿蒙 211 帧 / 华为 4.0 207 帧，2880×1792），默认完成后删除工作目录；加 `--keep` 可保留。
- 工程模式可以不加 `--comp`，脚本会自动选最宽的合成作为输出；`--comp` 指定更稳妥。
- 素材若来自其他机器（例如 `F:\旧机器路径\...`），务必带 `--relink` 指向本地素材目录。
- 清晰度上限同样由源素材决定；动画序列层默认 Bicubic + 轻度锐化，可用 `--no-sharpen` 关闭。
