# 耳机弹窗项目

华为主题「音频产品回连弹窗」换肤项目。规范、示例分析、EffectCraft 自动化工作流均已就绪。

## 目录

| 路径 | 内容 |
| --- | --- |
| `workflow/` | 自动化工作流：输入背景素材 → 输出交付 MP4 |
| `workflow/README.md` | 工作流用法与参数说明 |
| `templates/` | 本地放置 AE 模板（不入库） |
| `samples/` | 本地示例素材，含客户内容（不入库） |
| `input/` | 待处理素材 |
| `output/` | 成品 MP4、.ecproj/.aep 与素材（不入库） |
| `specs/规范速览.md` | 9 篇官方规范提炼的速查表 |
| `specs/10_预览视频交付规格.md` | 预览视频的硬性要求 |
| `specs/00_耳机弹窗规范-汇总.md` | 9 篇规范原文汇总（含配图） |
| `analysis/示例视频分析.md` | 示例视频的技术参数与结构分析 |

> 模板、示例素材和生成物可能包含内网地址或客户项目信息，因此仓库只提交代码、规范与文档；本地放好 `templates/popup_template.aep` 即可运行。

## 快速使用

```powershell
python workflow\build.py --bg "背景视频或序列帧目录"
python workflow\build.py --bg "背景.mp4" --anim "透明动画帧目录"
```

成品输出到 `output/<名称>_2880x1792.mp4`，同时生成可编辑的 `<名称>.ecproj` 和自带素材的 `<名称>_素材/`，自动控制在 4 MB、30 fps、7.033 秒（211 帧，不少于 7 秒）。背景与动画是两层：动画层需要带透明通道（PNG 序列、ProRes 4444 等）。

已有排好层的工程可直接渲染（自动重链缺失素材）：

```powershell
python workflow\build.py --project "ej.ecproj" --relink "工程素材目录"
```

### AE 版

`workflow/ae/` 是 After Effects 对应版本（ExtendScript + aerender），用法与上面一致，入口是 `workflow/ae/build_ae.py`。本机未安装 AE，脚本需要在装有 AE 的机器上实机验证；输出模块模板名可能因 AE 语言版本不同而需要改配置，详见 [workflow/ae/README.md](workflow/ae/README.md)。

## 已确认的硬性参数

- 交付画布：**2880 × 1792**，左栏内容 + 右栏白色遮罩
- 内部弹窗高度 **≥ 448 px**；左栏卡片外透明
- MP4 / H.264，≤ 4 MB，≤ 30 fps，7.033 秒（211 帧，不少于 7 秒）
- 产品图标由 Theme Studio Pro 内置，视频里不做

## 模板结构

- 内层合成 `CA01.mp4 合成 1`（1440×1792）：背景素材 + 圆角卡片遮罩 + 光扫效果
- 外层合成 `合成 1`（2880×1792）：左右各一份内层合成
- 右栏通过「色相/饱和度 → 亮度 100」变成纯白遮罩
