# -*- coding: utf-8 -*-
"""耳机弹窗预览视频工作流。

输入背景（视频 / 图片 / 图片序列），可选再输入一层动画（帧序列或带透明通道的视频），
自动在 EffectCraft 中合成、套用圆角卡片模板，按所选规格渲染交付 MP4：
鸿蒙 2880x1792（左内容 + 右白遮罩）或华为 4.0 1344x1408（仅左侧内容）。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "workflow" / "config.json"

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".mxf"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".tga", ".exr", ".bmp"}

FIT_JSX = r"""var CFG = __CFG__;
function fail(msg) { throw new Error(msg); }
function findComp(name) {
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (it.typeName === "Composition" && it.name === name) return it;
  }
  return null;
}
function findItemById(id) {
  for (var i = 1; i <= app.project.numItems; i++) {
    var it = app.project.item(i);
    if (it.id === id) return it;
  }
  return null;
}
function loopLayer(layer) {
  try {
    layer.timeRemapEnabled = true;
    var tr = layer.property("ADBE Time Remapping");
    if (tr) tr.expression = "loopOut('cycle')";
  } catch (e) { writeLn("WARN 循环设置失败: " + e); }
}
function extendLayerTo(layer, duration) {
  layer.startTime = 0;
  layer.inPoint = 0;
  layer.outPoint = duration;
}
function fitLayer(layer, sw, sh, mode, cardW, cardH, cx, cy, requireCover) {
  if (!sw || !sh) fail("素材尺寸无效");
  var k = mode === "contain"
    ? Math.min(cardW / sw, cardH / sh)
    : Math.max(cardW / sw, cardH / sh);
  layer.transform.anchorPoint.setValue([sw / 2, sh / 2, 0]);
  layer.transform.scale.setValue([k * 100, k * 100, 100]);
  layer.transform.position.setValue([cx, cy, 0]);  var left = cx - sw * k / 2, top = cy - sh * k / 2;
  if (requireCover && (left > 0.5 || top > cy - cardH / 2 + 0.5 ||
      left + sw * k < cx + cardW / 2 - 0.5 ||
      top + sh * k < cy + cardH / 2 - 0.5)) {
    fail("素材未覆盖卡片: [" + left.toFixed(1) + "," + top.toFixed(1) + "] - [" +
         (left + sw * k).toFixed(1) + "," + (top + sh * k).toFixed(1) + "]");
  }
  return k;
}

var inner = findComp(CFG.innerComp);
if (!inner) fail("找不到内层合成: " + CFG.innerComp);
  var bgItem = findItemById(CFG.itemId);
if (!bgItem) fail("找不到背景素材条目 id=" + CFG.itemId);
try { bgItem.name = "背景素材"; } catch (e) {}
var bgLayer = null;
for (var j = 1; j <= inner.numLayers; j++) {
  var l = inner.layer(j);
  if (l.source && (l.source.id === bgItem.id || l.source.name === bgItem.name)) { bgLayer = l; break; }
}
if (!bgLayer) fail("内层合成里找不到背景图层");
try { bgLayer.name = "背景"; } catch (e) {}

if (CFG.animId) {
  var animItem = findItemById(CFG.animId);
  if (!animItem) fail("找不到动画素材条目 id=" + CFG.animId);

  bgLayer.replaceSource(bgItem, false);
  try { bgLayer.name = "背景"; } catch (e) {}
  fitLayer(bgLayer, bgItem.width, bgItem.height, "cover",
           CFG.cardW, CFG.cardH, CFG.cx, CFG.cy, true);
  extendLayerTo(bgLayer, inner.duration);
  if (bgItem.duration < inner.duration - 0.02) loopLayer(bgLayer);

  var matteLayer = null;
  for (var m = 1; m <= inner.numLayers; m++) {
    if (inner.layer(m).name === CFG.matteLayer) { matteLayer = inner.layer(m); break; }
  }
  if (!matteLayer) fail("找不到动画遮罩层: " + CFG.matteLayer);
  var matteCopy = matteLayer.duplicate();
  try { matteCopy.name = "动画遮罩"; } catch (e) {}

  var animLayer = inner.layers.add(animItem);
  animLayer.moveAfter(matteCopy);
  try { animLayer.trackMatteType = TrackMatteType.ALPHA; }
  catch (e) { animLayer.trackMatteType = 5013; }
  try { animLayer.name = "动画"; } catch (e) {}
  fitLayer(animLayer, animItem.width, animItem.height, CFG.animFit,
           CFG.cardW, CFG.cardH, CFG.cx, CFG.cy, false);
  if (CFG.animOffsetX || CFG.animOffsetY) {
    animLayer.transform.position.setValue(
      [CFG.cx + CFG.animOffsetX, CFG.cy + CFG.animOffsetY, 0]);
  }
  extendLayerTo(animLayer, inner.duration);
  if (animItem.duration < inner.duration - 0.02) loopLayer(animLayer);
  inner.frameRate = 30;
  writeLn("OK 独立图层: 背景 + 动画（各自可调）");
} else {
  fitLayer(bgLayer, bgItem.width, bgItem.height, CFG.fit,
           CFG.cardW, CFG.cardH, CFG.cx, CFG.cy, true);
  extendLayerTo(bgLayer, inner.duration);
  if (bgItem.duration < inner.duration - 0.02) loopLayer(bgLayer);
  writeLn("OK 单图层: " + bgItem.name + " " + bgItem.width + "x" + bgItem.height);
}
try {
  var outer = findComp(CFG.outerComp);
  if (outer) app.project.activeItem = outer;
} catch (e) {}
"""

SAMPLING_JSX = r"""
var CFG = __CFG__;
function hasFx(layer, name) {
  try {
    var fx = layer.property("ADBE Effect Parade");
    for (var k = 1; k <= fx.numProperties; k++) {
      if (fx.property(k).name === name) return true;
    }
  } catch (e) {}
  return false;
}
var n = 0, fxCount = 0;
for (var i = 1; i <= app.project.numItems; i++) {
  var it = app.project.item(i);
  if (it.typeName === "Composition") {
    for (var j = 1; j <= it.numLayers; j++) {
      var l = it.layer(j);
      try { l.samplingQuality = 4813; l.quality = 4612; n++; } catch (e) {}
      if (CFG.sharpen && l.source && l.source.typeName === "Image Sequence" &&
          !hasFx(l, "Unsharp Mask")) {
        try {
          var fx = l.property("ADBE Effect Parade");
          var e = fx.addProperty("Unsharp Mask");
          e.property("amount").setValue(CFG.amount);
          e.property("radius").setValue(CFG.radius);
          fxCount++;
        } catch (err) {}
      }
    }
  }
}
writeLn("sampling set=" + n + ", sharpen added=" + fxCount);
"""


def log(msg):
    print(msg, flush=True)


def run(cmd, check=True, capture=True, input_text=None):
    log("$ " + " ".join(str(c) for c in cmd))
    p = subprocess.run(
        [str(c) for c in cmd],
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
        input=input_text,
    )
    if check and p.returncode != 0:
        sys.stderr.write(p.stdout or "")
        sys.stderr.write(p.stderr or "")
        raise RuntimeError(f"命令失败({p.returncode}): {cmd[0]}")
    return p


class Workflow:
    def __init__(self, cfg, bg, out_dir, name, fit, keep, input_fps,
                 anim=None, anim_fit="contain", project=None, comp=None,
                 relink=None, no_sharpen=False, spec=None,
                 anim_offset_x=None, anim_offset_y=None, card_height=None):
        self.cfg = cfg
        self.bg = Path(bg).resolve() if bg else None
        self.anim = Path(anim).resolve() if anim else None
        self.project = Path(project).resolve() if project else None
        self.relink = Path(relink).resolve() if relink else None
        self.comp = comp
        self.no_sharpen = no_sharpen
        self.out_dir = Path(out_dir).resolve()
        base_name = self.project.stem if self.project else (self.bg.stem or self.bg.name)
        self.name = name or base_name
        self.fit = fit
        self.anim_fit = anim_fit
        self.anim_offset_x = float(
            anim_offset_x if anim_offset_x is not None
            else cfg.get("anim_offset_x", 0))
        self.anim_offset_y = float(
            anim_offset_y if anim_offset_y is not None
            else cfg.get("anim_offset_y", 0))
        self.card_height = float(
            card_height if card_height is not None
            else (cfg.get("card") or {}).get("height_override") or 0)
        self.keep = keep
        self.input_fps = input_fps
        self.cli = Path(cfg["effectcraft_cli"])
        self.ffmpeg = Path(cfg["ffmpeg"])
        self.ffprobe = Path(cfg["ffprobe"])
        specs = cfg.get("specs") or {}
        spec_name = spec or cfg.get("default_spec") or "harmony"
        if spec_name not in specs:
            raise RuntimeError(f"未知规格: {spec_name}（可选: {', '.join(specs)}）")
        sp = specs[spec_name]
        self.spec_name = spec_name
        self.spec_label = sp.get("label", spec_name)
        self.width = int(sp["width"])
        self.height = int(sp["height"])
        self.fps = int(sp.get("fps", 30))
        self.duration = float(sp["duration"])
        self.duration_min = float(sp.get("duration_min", self.duration - 0.02))
        self.duration_max = sp.get("duration_max")
        self.max_mb = float(sp["max_mb"])
        self.bitrate = int(sp["bitrate_kbps"])
        self.post_filter = sp.get("post_filter") or ""

    # ---------- 素材处理 ----------

    def probe(self, path):
        p = run([
            self.ffprobe, "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,pix_fmt,codec_name",
            "-show_entries", "format=duration", "-of", "json", path,
        ])
        data = json.loads(p.stdout)
        st = data["streams"][0]
        dur = float(data.get("format", {}).get("duration") or 0)
        return {"width": int(st["width"]), "height": int(st["height"]),
                "pix_fmt": st.get("pix_fmt", ""), "duration": dur}

    def normalize_video(self, src, workdir):
        info = self.probe(src)
        dst = workdir / "media.mp4"
        args = [self.ffmpeg, "-y", "-v", "error"]
        if info["duration"] < self.duration - 0.05:
            args += ["-stream_loop", "-1"]
        args += ["-i", src, "-t", f"{self.duration:.3f}", "-r", str(self.fps),
                 "-c:v", "libx264", "-preset", "medium", "-crf", "14",
                 "-pix_fmt", "yuv420p", "-an", dst]
        run(args)
        return {"path": dst, "sequence": False, "width": info["width"],
                "height": info["height"], "duration": self.duration}

    def normalize_image(self, src, workdir):
        info = self.probe(src)
        dst = workdir / "media.mp4"
        run([self.ffmpeg, "-y", "-v", "error", "-loop", "1", "-i", src,
             "-t", f"{self.duration:.3f}", "-r", str(self.fps),
             "-c:v", "libx264", "-preset", "medium", "-crf", "14",
             "-pix_fmt", "yuv420p", "-an", dst])
        return {"path": dst, "sequence": False, "width": info["width"],
                "height": info["height"], "duration": self.duration}

    def build_sequence(self, folder, workdir, subdir, loop_to_duration=True):
        files = sorted(
            [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXT],
            key=lambda p: [int(x) for x in re.findall(r"\d+", p.stem)] or [0],
        )
        if not files:
            raise RuntimeError(f"文件夹里没有图片序列: {folder}")
        seq_dir = workdir / subdir
        seq_dir.mkdir(parents=True, exist_ok=True)
        ext = files[0].suffix.lower()
        total = int(round(self.duration * self.fps)) if loop_to_duration else len(files)
        ratio = self.input_fps / self.fps if self.input_fps else 1.0
        for i in range(total):
            src = files[int(i * ratio) % len(files)]
            dst = seq_dir / f"f_{i + 1:05d}{ext}"
            try:
                os.link(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
        info = self.probe(files[0])
        return {"path": seq_dir / f"f_00001{ext}", "sequence": True,
                "import_path": seq_dir, "width": info["width"],
                "height": info["height"], "duration": total / self.fps,
                "pix_fmt": info.get("pix_fmt", "")}

    def prepare_bg(self, workdir):
        if self.bg.is_dir():
            log(f"背景: 图片序列 {self.bg}")
            return self.build_sequence(self.bg, workdir, "bgseq")
        suffix = self.bg.suffix.lower()
        if suffix in VIDEO_EXT:
            log(f"背景: 视频 {self.bg.name}")
            return self.normalize_video(self.bg, workdir)
        if suffix in IMAGE_EXT:
            log(f"背景: 静帧 {self.bg.name}")
            return self.normalize_image(self.bg, workdir)
        raise RuntimeError(f"不支持的背景类型: {self.bg}")

    def prepare_anim(self, workdir):
        if self.anim is None:
            return None
        if self.anim.is_dir():
            log(f"动画: 图片序列 {self.anim}")
            return self.build_sequence(self.anim, workdir, "animseq")
        suffix = self.anim.suffix.lower()
        if suffix in VIDEO_EXT:
            info = self.probe(self.anim)
            log(f"动画: 视频 {self.anim.name} ({info['pix_fmt']})")
            if "a" not in info["pix_fmt"]:
                log("  警告: 该视频没有透明通道，叠加后会遮住背景")
            return {"path": self.anim, "sequence": False,
                    "import_path": self.anim, "width": info["width"],
                    "height": info["height"], "duration": info["duration"],
                    "pix_fmt": info["pix_fmt"]}
        if suffix in IMAGE_EXT:
            info = self.probe(self.anim)
            log(f"动画: 静帧 {self.anim.name}")
            return {"path": self.anim, "sequence": False,
                    "import_path": self.anim, "width": info["width"],
                    "height": info["height"], "duration": self.duration,
                    "pix_fmt": info["pix_fmt"]}
        raise RuntimeError(f"不支持的动画类型: {self.anim}")

    # ---------- EffectCraft 工程 ----------

    def ensure_base_project(self):
        base = ROOT / "templates" / "base.ecproj"
        template = ROOT / self.cfg["template_aep"]
        if base.exists():
            return base
        if not template.exists():
            raise RuntimeError(f"模板不存在: {template}")
        log("首次运行: 导入 AE 模板 -> base.ecproj")
        params = json.dumps({"path": str(template), "allowLosses": True,
                             "applySettings": True}, ensure_ascii=False)
        run([self.cli, "--empty", "exec", "file.importAep",
             "--params", params, "--save-as", str(base)])
        return base

    def import_anim(self, proj, anim):
        params = json.dumps({
            "paths": [str(anim["import_path"])],
            "sequence": bool(anim["sequence"]),
        }, ensure_ascii=False)
        p = run([self.cli, "--project", proj, "exec", "file.import",
                 "--params", params, "--save"])
        result = json.loads(p.stdout).get("result") or {}
        items = result.get("items") or []
        if not items:
            raise RuntimeError("动画导入失败")
        log(f"  动画条目 id={items[0]}")
        return int(items[0])

    def write_fit_script(self, workdir, anim_id):
        cfg = {
            "innerComp": self.cfg["inner_comp"],
            "outerComp": self.cfg["outer_comp"],
            "itemId": int(self.cfg["footage_item_id"]),
            "animId": anim_id,
            "cardW": float(self.cfg["card"]["width"]),
            "cardH": float(self.cfg["card"]["height"]),
            "cx": float(self.cfg["card"]["center_x"]),
            "cy": float(self.cfg["card"]["center_y"]),
            "fit": self.fit,
            "animFit": self.anim_fit,
            "matteLayer": (self.cfg.get("card") or {}).get("matte_layer", ""),
            "animOffsetX": self.anim_offset_x,
            "animOffsetY": self.anim_offset_y,
        }
        path = workdir / "fit.jsx"
        path.write_text(FIT_JSX.replace("__CFG__", json.dumps(cfg, ensure_ascii=False)),
                        encoding="utf-8")
        return path

    def apply_card_height(self, proj):
        """把模板圆角卡片改成指定高度，保持顶部位置不变。"""
        if not self.card_height:
            return
        comp = self.cfg["inner_comp"]
        layers = self.cfg.get("card", {}).get("shape_layers") or []
        if not layers:
            raise RuntimeError("配置缺少 card.shape_layers，无法调整卡片高度")
        for name in layers:
            p = run([self.cli, "--project", proj, "get", comp, name,
                     "contents/group/contents/rect/size", "--json"])
            size = json.loads(p.stdout)["value"]
            p = run([self.cli, "--project", proj, "get", comp, name,
                     "transform/position", "--json"])
            pos = json.loads(p.stdout)["value"]
            top = float(pos[1]) - float(size[1]) / 2
            new_y = top + self.card_height / 2
            new_size = f"[{float(size[0])},{self.card_height}]"
            new_pos = f"[{float(pos[0])},{new_y},0]"
            run([self.cli, "--project", proj, "set", comp, name,
                 "contents/group/contents/rect/size", new_size, "--save"])
            run([self.cli, "--project", proj, "set", comp, name,
                 "transform/position", new_pos, "--save"])
        log(f"卡片高度: {self.card_height}（保持顶部位置）")

    def build_project(self, workdir, media, anim):
        base = self.ensure_base_project()
        proj = workdir / "project.ecproj"
        shutil.copyfile(base, proj)
        params = json.dumps({
            "item": int(self.cfg["footage_item_id"]),
            "path": str(media["path"]),
            "sequence": bool(media["sequence"]),
        }, ensure_ascii=False)
        run([self.cli, "--project", proj, "exec", "file.replaceFootage",
             "--params", params, "--save"])
        anim_id = self.import_anim(proj, anim) if anim else None
        jsx = self.write_fit_script(workdir, anim_id)
        run([self.cli, "--project", proj, "script", jsx, "--save"])
        self.apply_card_height(proj)
        return proj

    # ---------- 渲染 ----------

    def resolve_comp(self, proj):
        if self.comp:
            return self.comp
        p = run([self.cli, "--project", proj, "info", "--json"])
        data = json.loads(p.stdout)
        name = (data.get("activeComp") or {}).get("name")
        if not name:
            raise RuntimeError("无法确定要渲染的合成，请用 --comp 指定")
        log(f"合成: {name}")
        return name

    def render(self, proj, workdir, comp):
        if self.post_filter:
            return self.render_filtered(proj, workdir, comp)
        tmp = workdir / "render.mp4"
        max_bytes = int(self.max_mb * 1024 * 1024)
        kbps = self.bitrate
        for attempt in range(1, 5):
            if tmp.exists():
                tmp.unlink()
            log(f"渲染第 {attempt} 次，码率 {kbps} kbps")
            run([self.cli, "--project", proj, "render",
                 "--comp", comp, "--out", tmp,
                 "--format", "h264", "--start", "0", "--end", f"{self.duration:.3f}",
                 "--fps", str(self.fps), "--resolution", "full",
                 "--quality", "best", "--channels", "rgb",
                 "--bitrate", str(kbps), "--rate-control", "bitrate"])
            if not tmp.exists():
                raise RuntimeError("渲染未生成文件")
            size = tmp.stat().st_size
            log(f"  输出 {size / 1024 / 1024:.2f} MB")
            if size <= max_bytes:
                return tmp
            kbps = int(kbps * 0.85)
        raise RuntimeError(f"渲染结果超过 {self.max_mb} MB，请降低码率或分辨率")

    def render_filtered(self, proj, workdir, comp):
        """先渲染高码率母版，再裁切缩放并转码到目标规格。"""
        master = workdir / "master.mp4"
        log(f"渲染母版（{self.fps}fps，{self.duration:.3f}s，高码率）")
        run([self.cli, "--project", proj, "render",
             "--comp", comp, "--out", master,
             "--format", "h264", "--start", "0", "--end", f"{self.duration:.3f}",
             "--fps", str(self.fps), "--resolution", "full",
             "--quality", "best", "--channels", "rgb",
             "--bitrate", "8000", "--rate-control", "bitrate"])
        if not master.exists():
            raise RuntimeError("渲染未生成母版文件")
        return self.encode_filtered(master, workdir)

    def encode_filtered(self, master, workdir):
        max_bytes = int(self.max_mb * 1024 * 1024)
        kbps = self.bitrate
        devnull = "NUL" if os.name == "nt" else "/dev/null"
        for attempt in range(1, 7):
            out = workdir / f"render_spec_{attempt}.mp4"
            passlog = workdir / "ffpass"
            log(f"转码第 {attempt} 次，码率 {kbps} kbps")
            log(f"  滤镜: {self.post_filter}")
            common = [self.ffmpeg, "-y", "-v", "error", "-i", master,
                      "-vf", self.post_filter, "-c:v", "libx264",
                      "-preset", "medium", "-pix_fmt", "yuv420p",
                      "-b:v", f"{kbps}k", "-an"]
            run(common + ["-pass", "1", "-passlogfile", passlog,
                          "-f", "null", devnull])
            run(common + ["-pass", "2", "-passlogfile", passlog, out])
            size = out.stat().st_size if out.exists() else 0
            log(f"  输出 {size / 1024 / 1024:.2f} MB")
            if 0 < size <= max_bytes:
                return out
            kbps = int(kbps * 0.85)
        raise RuntimeError(f"转码结果超过 {self.max_mb} MB")

    def validate(self, path):
        info = self.probe(path)
        problems = []
        if info["width"] != self.width or info["height"] != self.height:
            problems.append(f"尺寸 {info['width']}x{info['height']} != {self.width}x{self.height}")
        if info["duration"] < self.duration_min - 0.02:
            problems.append(f"时长 {info['duration']:.3f}s 少于 {self.duration_min}s")
        if self.duration_max is not None and info["duration"] > self.duration_max + 0.03:
            problems.append(f"时长 {info['duration']:.3f}s 超过 {self.duration_max}s")
        size_mb = path.stat().st_size / 1024 / 1024
        if size_mb > self.max_mb:
            problems.append(f"体积 {size_mb:.2f} MB 超过 {self.max_mb} MB")
        if problems:
            raise RuntimeError("；".join(problems))
        log(f"校验通过: {info['width']}x{info['height']} "
            f"{info['duration']:.3f}s {size_mb:.2f}MB {info['pix_fmt']}")

    def list_footage(self, proj):
        code = ("for (var i = 1; i <= app.project.numItems; i++) {"
                " var it = app.project.item(i);"
                " if (it.file) { writeLn(JSON.stringify({id: it.id, type: it.typeName,"
                " name: it.name, path: it.file.fsName})); } }")
        p = run([self.cli, "--project", proj, "script", "--eval", code])
        out = []
        for line in (p.stdout or "").splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
        return out

    def collect_assets(self, proj, assets_dir):
        items = self.list_footage(proj)
        if not items:
            raise RuntimeError("工程里没有可收集的素材")
        assets_dir.mkdir(parents=True, exist_ok=True)
        steps = []
        for it in items:
            raw = it["path"]
            if raw.startswith("\\\\?\\"):
                raw = raw[4:]
            src = Path(raw)
            if not src.exists():
                raise RuntimeError(f"素材不存在: {src}")
            if it.get("type") == "Image Sequence":
                seq_dir = assets_dir / f"seq_{it['id']}"
                seq_dir.mkdir(parents=True, exist_ok=True)
                m = re.search(r"(\d+)(?!.*\d)", src.stem)
                if m:
                    pattern = re.compile(
                        "^" + re.escape(src.stem[:m.start()]) + r"\d+" +
                        re.escape(src.stem[m.end():]) + re.escape(src.suffix) + "$",
                        re.IGNORECASE)
                else:
                    pattern = None
                copied = 0
                for f in src.parent.iterdir():
                    if f.is_file() and ((pattern and pattern.match(f.name)) or f.name == src.name):
                        shutil.copyfile(f, seq_dir / f.name)
                        copied += 1
                if copied == 0:
                    raise RuntimeError(f"序列帧复制失败: {src}")
                steps.append({"item": it["id"], "path": str(seq_dir / src.name)})
            else:
                dst = assets_dir / src.name
                if dst.exists():
                    dst = assets_dir / f"{src.stem}_{it['id']}{src.suffix}"
                shutil.copyfile(src, dst)
                steps.append({"item": it["id"], "path": str(dst)})
        lines = "\n".join(json.dumps({"command": "footage.relink", "params": s},
                                      ensure_ascii=False) for s in steps)
        run([self.cli, "--project", proj, "run", "--commands", "-", "--save"],
            input_text=lines)
        log(f"已收集素材: {assets_dir} ({len(items)} 个素材)")

    def emit_project(self, proj, out_name):
        dest = self.out_dir / f"{out_name}.ecproj"
        shutil.copyfile(proj, dest)
        log(f"工程文件: {dest}")
        return dest

    def set_high_quality(self, proj, workdir):
        cfg = {
            "sharpen": bool(self.cfg.get("sharpen_anim", True)) and not self.no_sharpen,
            "amount": float(self.cfg.get("sharpen_amount", 40)),
            "radius": float(self.cfg.get("sharpen_radius", 1.0)),
        }
        jsx = workdir / "quality.jsx"
        jsx.write_text(SAMPLING_JSX.replace("__CFG__", json.dumps(cfg)),
                       encoding="utf-8")
        run([self.cli, "--project", proj, "script", jsx, "--save"])

    def check_missing(self, proj):
        p = run([self.cli, "--project", proj, "info", "--json"])
        data = json.loads(p.stdout)
        missing = [i.get("name") for i in data["project"]["items"] if i.get("missing")]
        if missing:
            hint = "，可用 --relink 指定素材目录" if not self.relink else ""
            raise RuntimeError(f"工程有缺失素材: {', '.join(missing)}{hint}")

    def execute_project(self):
        if not self.project.exists():
            raise RuntimeError(f"工程文件不存在: {self.project}")
        if not self.cli.exists():
            raise RuntimeError(f"EffectCraft CLI 不存在: {self.cli}")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        safe = re.sub(r"[^\w\-]+", "_", self.name, flags=re.UNICODE).strip("_") or "output"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        workdir = self.out_dir / f".work_{safe}_{stamp}"
        workdir.mkdir(parents=True, exist_ok=True)
        try:
            proj = self.project
            if self.relink:
                log(f"重链素材: {self.relink}")
                proj = workdir / "project.ecproj"
                shutil.copyfile(self.project, proj)
                params = json.dumps({"folder": str(self.relink),
                                     "dryRun": False, "wait": True},
                                    ensure_ascii=False)
                run([self.cli, "--project", proj, "exec", "file.relinkFootage",
                     "--params", params, "--save"])
            self.check_missing(proj)
            assets_dir = self.out_dir / f"{safe}_素材"
            self.collect_assets(proj, assets_dir)
            self.check_missing(proj)
            self.set_high_quality(proj, workdir)
            self.emit_project(proj, safe)
            comp = self.resolve_comp(proj)
            rendered = self.render(proj, workdir, comp)
            final = self.out_dir / f"{safe}_{self.width}x{self.height}.mp4"
            shutil.copyfile(rendered, final)
            self.validate(final)
            log(f"完成: {final}")
            return final
        finally:
            if self.keep:
                log(f"工作目录: {workdir}")
            else:
                shutil.rmtree(workdir, ignore_errors=True)

    def execute(self):
        if self.project is not None:
            return self.execute_project()
        if self.bg is None:
            raise RuntimeError("请用 --bg 指定背景素材")
        if not self.bg.exists():
            raise RuntimeError(f"背景素材不存在: {self.bg}")
        if self.anim is not None and not self.anim.exists():
            raise RuntimeError(f"动画素材不存在: {self.anim}")
        if not self.cli.exists():
            raise RuntimeError(f"EffectCraft CLI 不存在: {self.cli}")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        safe = re.sub(r"[^\w\-]+", "_", self.name, flags=re.UNICODE).strip("_") or "output"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        workdir = self.out_dir / f".work_{safe}_{stamp}"
        workdir.mkdir(parents=True, exist_ok=True)
        try:
            media = self.prepare_bg(workdir)
            anim = self.prepare_anim(workdir)
            proj = self.build_project(workdir, media, anim)
            assets_dir = self.out_dir / f"{safe}_素材"
            self.collect_assets(proj, assets_dir)
            self.set_high_quality(proj, workdir)
            self.emit_project(proj, safe)
            rendered = self.render(proj, workdir, self.cfg["outer_comp"])
            final = self.out_dir / f"{safe}_{self.width}x{self.height}.mp4"
            shutil.copyfile(rendered, final)
            self.validate(final)
            if self.keep:
                shutil.copyfile(proj, self.out_dir / f"{safe}.ecproj")
            log(f"完成: {final}")
            return final
        finally:
            if not self.keep:
                shutil.rmtree(workdir, ignore_errors=True)
            else:
                log(f"工作目录: {workdir}")


def main():
    ap = argparse.ArgumentParser(description="耳机弹窗预览视频工作流")
    ap.add_argument("--bg", "--media", dest="bg",
                    help="背景视频 / 图片 / 图片序列文件夹")
    ap.add_argument("--anim",
                    help="可选。动画层：帧序列文件夹、带透明通道的视频或图片")
    ap.add_argument("--project",
                    help="直接渲染现成的 .ecproj（与 --bg 二选一）")
    ap.add_argument("--relink",
                    help="工程模式可选。素材所在目录，自动重链缺失素材")
    ap.add_argument("--comp",
                    help="工程模式下要渲染的合成名，默认用当前激活合成")
    ap.add_argument("--out-dir", default=str(ROOT / "output"))
    ap.add_argument("--name", help="输出名（默认取背景素材名）")
    ap.add_argument("--fit", choices=["cover", "contain"], default="cover",
                    help="背景与卡片区域的适配方式，默认 cover")
    ap.add_argument("--anim-fit", choices=["contain", "cover"], default="contain",
                    help="动画层与卡片区域的适配方式，默认 contain")
    ap.add_argument("--anim-offset-x", type=float, default=None,
                    help="动画层水平偏移（1440×1792 卡片坐标，正数向右）")
    ap.add_argument("--anim-offset-y", type=float, default=None,
                    help="动画层垂直偏移（1440×1792 卡片坐标，正数向下）")
    ap.add_argument("--card-height", type=float, default=None,
                    help="圆角卡片高度（1440×1792 坐标，保持顶部位置）；不填用模板原值")
    ap.add_argument("--input-fps", type=float, default=30,
                    help="序列帧的原始帧率，默认 30")
    ap.add_argument("--spec", default=None,
                    help="输出规格：harmony（鸿蒙，默认）或 huawei4（华为 4.0）")
    ap.add_argument("--no-sharpen", action="store_true",
                    help="不自动给动画序列图层添加 Unsharp Mask 锐化")
    ap.add_argument("--keep", action="store_true",
                    help="保留中间工程和 .ecproj")
    ap.add_argument("--config", default=str(CONFIG_PATH))
    args = ap.parse_args()

    if bool(args.bg) == bool(args.project):
        ap.error("请且只指定 --bg 或 --project 其中一个")

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    wf = Workflow(cfg, args.bg, args.out_dir, args.name,
                  args.fit, args.keep, args.input_fps,
                  args.anim, args.anim_fit, args.project, args.comp,
                  args.relink, args.no_sharpen, args.spec,
                  args.anim_offset_x, args.anim_offset_y, args.card_height)
    wf.execute()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"失败: {e}", file=sys.stderr)
        sys.exit(1)
