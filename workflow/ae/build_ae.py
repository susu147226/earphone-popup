# -*- coding: utf-8 -*-
"""AE 版耳机弹窗工作流。

在有 After Effects 的机器上运行：ExtendScript 负责重链/建层/收素材/存 .aep，
aerender 渲染 PNG 序列，ffmpeg 编码成 2880x1792、<=4MB 的交付 MP4。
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CONFIG_PATH = HERE / "config.json"
JSX_TEMPLATE = HERE / "ae_build.jsx"

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".mxf"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".tga", ".exr", ".bmp"}


def log(msg):
    print(msg, flush=True)


def run(cmd, input_text=None, timeout=None, env=None, check=True):
    log("$ " + " ".join(str(c) for c in cmd))
    p = subprocess.run(
        [str(c) for c in cmd], capture_output=True, text=True,
        encoding="utf-8", errors="replace", input=input_text,
        timeout=timeout, env=env,
    )
    if check and p.returncode != 0:
        sys.stderr.write(p.stdout or "")
        sys.stderr.write(p.stderr or "")
        raise RuntimeError(f"命令失败({p.returncode}): {cmd[0]}")
    return p


class AEWorkflow:
    def __init__(self, cfg, bg, anim, project, relink, comp, out_dir, name,
                 fit, anim_fit, input_fps, keep, no_sharpen, spec=None):
        self.cfg = cfg
        self.bg = Path(bg).resolve() if bg else None
        self.anim = Path(anim).resolve() if anim else None
        self.project = Path(project).resolve() if project else None
        self.relink = Path(relink).resolve() if relink else None
        self.comp = comp
        self.out_dir = Path(out_dir).resolve()
        self.name = name or (self.project.stem if self.project else
                             (self.bg.stem or self.bg.name))
        self.fit = fit
        self.anim_fit = anim_fit
        self.input_fps = input_fps
        self.keep = keep
        self.no_sharpen = no_sharpen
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
        self.afterfx = self.find_bin("afterfx", "AfterFX.exe")
        self.aerender = self.find_bin("aerender", "aerender.exe")

    def find_bin(self, key, exe):
        p = self.cfg.get(key)
        if p:
            return Path(p)
        roots = [Path("C:/Program Files/Adobe"),
                 Path("D:/Program Files/Adobe"),
                 Path("C:/Program Files (x86)/Adobe"),
                 Path("D:/Adobe")]
        found = []
        for root in roots:
            if root.exists():
                found += list(root.glob(f"Adobe After Effects */Support Files/{exe}"))
        return sorted(found, reverse=True)[0] if found else None

    # ---------- 素材 ----------

    def probe(self, path):
        p = run([self.ffprobe, "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=width,height,pix_fmt",
                 "-show_entries", "format=duration", "-of", "json", path])
        data = json.loads(p.stdout)
        st = data["streams"][0]
        return {"width": int(st["width"]), "height": int(st["height"]),
                "pix_fmt": st.get("pix_fmt", ""),
                "duration": float(data.get("format", {}).get("duration") or 0)}

    def normalize_video(self, src, workdir, name="media.mp4"):
        info = self.probe(src)
        dst = workdir / name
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

    def build_sequence(self, folder, workdir, subdir):
        files = sorted(
            [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXT],
            key=lambda p: [int(x) for x in re.findall(r"\d+", p.stem)] or [0],
        )
        if not files:
            raise RuntimeError(f"文件夹里没有图片序列: {folder}")
        total = int(round(self.duration * self.fps))
        ratio = self.input_fps / self.fps if self.input_fps else 1.0
        seq_dir = workdir / subdir
        seq_dir.mkdir(parents=True, exist_ok=True)
        ext = files[0].suffix.lower()
        for i in range(total):
            src = files[int(i * ratio) % len(files)]
            dst = seq_dir / f"f_{i + 1:05d}{ext}"
            try:
                os.link(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
        info = self.probe(files[0])
        return {"path": seq_dir / f"f_00001{ext}", "sequence": True,
                "width": info["width"], "height": info["height"],
                "duration": total / self.fps}

    def prepare_bg(self, workdir):
        if self.bg.is_dir():
            log(f"背景: 图片序列 {self.bg}")
            return self.build_sequence(self.bg, workdir, "bgseq")
        suffix = self.bg.suffix.lower()
        if suffix in VIDEO_EXT:
            log(f"背景: 视频 {self.bg.name}")
            return self.normalize_video(self.bg, workdir, "bg.mp4")
        if suffix in IMAGE_EXT:
            info = self.probe(self.bg)
            log(f"背景: 静帧 {self.bg.name}")
            return {"path": self.bg, "sequence": False, "width": info["width"],
                    "height": info["height"], "duration": self.duration}
        raise RuntimeError(f"不支持的背景类型: {self.bg}")

    def prepare_anim(self, workdir):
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
                    "width": info["width"], "height": info["height"],
                    "duration": info["duration"]}
        if suffix in IMAGE_EXT:
            info = self.probe(self.anim)
            log(f"动画: 静帧 {self.anim.name}")
            return {"path": self.anim, "sequence": False,
                    "width": info["width"], "height": info["height"],
                    "duration": self.duration}
        raise RuntimeError(f"不支持的动画类型: {self.anim}")

    def prepare_media(self, path, workdir, prefix):
        if path.is_dir():
            log(f"{prefix}: 图片序列 {path}")
            return self.build_sequence(path, workdir, f"{prefix}seq")
        suffix = path.suffix.lower()
        if suffix in VIDEO_EXT:
            log(f"{prefix}: 视频 {path.name}")
            return self.normalize_video(path, workdir, f"{prefix}.mp4")
        if suffix in IMAGE_EXT:
            info = self.probe(path)
            log(f"{prefix}: 静帧 {path.name}")
            return {"path": path, "sequence": False, "width": info["width"],
                    "height": info["height"], "duration": self.duration}
        raise RuntimeError(f"不支持的素材类型: {path}")

    # ---------- AE ----------

    def make_job(self, workdir, media, anim):
        safe = re.sub(r"[^\w\-]+", "_", self.name, flags=re.UNICODE).strip("_") or "output"
        out_aep = self.out_dir / f"{safe}.aep"
        assets = self.out_dir / f"{safe}_素材"
        if self.project:
            work_aep = workdir / "work.aep"
            shutil.copyfile(self.project, work_aep)
            mode = "project"
            comp = self.comp or ""
        else:
            template = ROOT / self.cfg["template_aep"]
            if not template.exists():
                raise RuntimeError(f"模板不存在: {template}")
            work_aep = workdir / "work.aep"
            shutil.copyfile(template, work_aep)
            mode = "build"
            comp = self.comp or self.cfg["outer_comp"]
        job = {
            "mode": mode,
            "projectIn": str(work_aep),
            "outAep": str(out_aep),
            "assetsDir": str(assets),
            "workDir": str(workdir),
            "logPath": str(workdir / "ae_log.txt"),
            "statusPath": str(workdir / "status.json"),
            "comp": comp,
            "innerComp": self.cfg["inner_comp"],
            "matteLayer": (self.cfg.get("card") or {}).get("matte_layer", ""),
            "bgMedia": str(media["path"]) if media else "",
            "bgSequence": bool(media and media["sequence"]),
            "animMedia": str(anim["path"]) if anim else "",
            "animSequence": bool(anim and anim["sequence"]),
            "card": {
                "w": float(self.cfg["card"]["width"]),
                "h": float(self.cfg["card"]["height"]),
                "cx": float(self.cfg["card"]["center_x"]),
                "cy": float(self.cfg["card"]["center_y"]),
            },
            "fit": self.fit,
            "animFit": self.anim_fit,
            "duration": self.duration,
            "fps": self.fps,
            "sharpen": bool(self.cfg.get("sharpen_anim", True)) and not self.no_sharpen,
            "sharpenAmount": float(self.cfg.get("sharpen_amount", 40)),
            "sharpenRadius": float(self.cfg.get("sharpen_radius", 1.0)),
            "relink": str(self.relink) if self.relink else "",
        }
        return job, out_aep, safe

    def run_ae(self, job, workdir):
        if not self.afterfx or not self.afterfx.exists():
            raise RuntimeError("找不到 AfterFX.exe，请在 workflow/ae/config.json 里填写 afterfx")
        jsx = workdir / "job.jsx"
        template = JSX_TEMPLATE.read_text(encoding="utf-8")
        jsx.write_text(template.replace("__JOB__", json.dumps(job, ensure_ascii=False)),
                       encoding="utf-8-sig")
        log(f"调用 AE 构建: {self.afterfx.name}")
        proc = subprocess.Popen([str(self.afterfx), "-r", str(jsx)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        status = Path(job["statusPath"])
        deadline = time.time() + 1800
        while time.time() < deadline:
            if status.exists():
                break
            if proc.poll() is not None:
                break
            time.sleep(1)
        if proc.poll() is None:
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.terminate()
                raise RuntimeError("AE 构建超时，已终止")
        log_path = Path(job["logPath"])
        if not status.exists():
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-3000:] if log_path.exists() else ""
            raise RuntimeError(f"AE 没有写出状态文件。日志：\n{tail}")
        if proc.poll() is None:
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                proc.terminate()
        data = json.loads(status.read_text(encoding="utf-8"))
        if not data.get("ok"):
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-3000:] if log_path.exists() else ""
            raise RuntimeError(f"AE 构建失败: {data.get('error')}\n{tail}")
        if not Path(job["outAep"]).exists():
            raise RuntimeError("AE 构建结束但没有生成 .aep 文件")
        log(f"AE 构建完成，合成: {data.get('comp') or job['comp']}")
        return data.get("comp") or job["comp"]

    def render_frames(self, out_aep, comp, workdir):
        if not self.aerender or not self.aerender.exists():
            raise RuntimeError("找不到 aerender.exe，请在 workflow/ae/config.json 里填写 aerender")
        frames = workdir / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        pattern = str(frames / "frame_[####].png")
        total = int(round(self.duration * self.fps))
        cmd = [self.aerender, "-project", out_aep, "-comp", comp,
               "-output", pattern, "-OMtemplate", self.cfg["png_om_template"]]
        rs = self.cfg.get("rs_template")
        if rs:
            cmd += ["-RStemplate", rs]
        cmd += ["-s", "0", "-e", str(total - 1)]
        log(f"aerender 渲染 {total} 帧")
        run(cmd, timeout=3600)
        files = sorted(frames.glob("frame_*.png"))
        if not files:
            raise RuntimeError("aerender 没有输出 PNG 帧，请检查输出模块模板名称")
        return frames, files

    def encode(self, frames, files, workdir):
        m = re.search(r"(\d+)", files[0].stem)
        if not m:
            raise RuntimeError("无法识别帧编号")
        start = int(m.group(1))
        width = len(m.group(1))
        pattern = frames / f"frame_%0{width}d.png"
        out = workdir / "render.mp4"
        max_bytes = int(self.max_mb * 1024 * 1024)
        kbps = self.bitrate
        devnull = "NUL" if os.name == "nt" else "/dev/null"
        for attempt in range(1, 7):
            log(f"编码第 {attempt} 次，码率 {kbps} kbps")
            common = [self.ffmpeg, "-y", "-v", "error", "-framerate", str(self.fps),
                      "-start_number", str(start), "-i", pattern,
                      "-frames:v", str(len(files))]
            if self.post_filter:
                common += ["-vf", self.post_filter]
            common += ["-c:v", "libx264", "-preset", "medium", "-pix_fmt", "yuv420p",
                       "-b:v", f"{kbps}k", "-an"]
            if self.post_filter:
                passlog = workdir / "ffpass"
                run(common + ["-pass", "1", "-passlogfile", passlog,
                              "-f", "null", devnull])
                run(common + ["-pass", "2", "-passlogfile", passlog, out])
            else:
                run(common + [out])
            size = out.stat().st_size if out.exists() else 0
            log(f"  输出 {size / 1024 / 1024:.2f} MB")
            if 0 < size <= max_bytes:
                return out
            kbps = int(kbps * 0.85)
        raise RuntimeError(f"编码结果超过 {self.max_mb} MB")

    def validate(self, path):
        info = self.probe(path)
        problems = []
        if info["width"] != self.width or info["height"] != self.height:
            problems.append(f"尺寸 {info['width']}x{info['height']}")
        if info["duration"] < self.duration_min - 0.02:
            problems.append(f"时长 {info['duration']:.3f}s 少于 {self.duration_min}s")
        if self.duration_max is not None and info["duration"] > self.duration_max + 0.03:
            problems.append(f"时长 {info['duration']:.3f}s 超过 {self.duration_max}s")
        size_mb = path.stat().st_size / 1024 / 1024
        if size_mb > self.max_mb:
            problems.append(f"体积 {size_mb:.2f}MB")
        if problems:
            raise RuntimeError("；".join(problems))
        log(f"校验通过: {info['width']}x{info['height']} "
            f"{info['duration']:.3f}s {size_mb:.2f}MB")

    def execute(self):
        if not self.project and not self.bg:
            raise RuntimeError("请指定 --bg 或 --project")
        if self.project and not self.project.exists():
            raise RuntimeError(f"工程不存在: {self.project}")
        if self.bg and not self.bg.exists():
            raise RuntimeError(f"背景不存在: {self.bg}")
        if self.anim and not self.anim.exists():
            raise RuntimeError(f"动画不存在: {self.anim}")
        stamp = time.strftime("%Y%m%d_%H%M%S")
        safe = re.sub(r"[^\w\-]+", "_", self.name, flags=re.UNICODE).strip("_") or "output"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        workdir = self.out_dir / f".work_ae_{safe}_{stamp}"
        workdir.mkdir(parents=True, exist_ok=True)
        try:
            media = anim = None
            if not self.project:
                media = self.prepare_bg(workdir)
                if self.anim:
                    anim = self.prepare_anim(workdir)
            job, out_aep, safe = self.make_job(workdir, media, anim)
            comp = self.run_ae(job, workdir)
            frames, files = self.render_frames(out_aep, comp, workdir)
            rendered = self.encode(frames, files, workdir)
            final = self.out_dir / f"{safe}_{self.width}x{self.height}.mp4"
            shutil.copyfile(rendered, final)
            self.validate(final)
            log(f"完成: {final}")
            log(f"工程: {out_aep}")
            log(f"素材: {out_aep.parent / (safe + '_素材')}")
            return final
        except Exception:
            log_file = workdir / "ae_log.txt"
            if log_file.exists():
                shutil.copyfile(log_file, self.out_dir / f"{safe}_ae_error.log")
            raise
        finally:
            if self.keep:
                log(f"工作目录: {workdir}")
            else:
                shutil.rmtree(workdir, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description="AE 版耳机弹窗预览视频工作流")
    ap.add_argument("--bg", "--media", dest="bg",
                    help="背景视频 / 图片 / 图片序列文件夹")
    ap.add_argument("--anim", help="可选。动画层：帧序列文件夹、带透明通道的视频或图片")
    ap.add_argument("--project", help="直接处理现成的 .aep（与 --bg 二选一）")
    ap.add_argument("--relink", help="工程模式可选。素材目录，自动重链缺失素材")
    ap.add_argument("--comp", help="要渲染的合成名；工程模式留空则自动选最宽的合成")
    ap.add_argument("--out-dir", default=str(ROOT / "output"))
    ap.add_argument("--name", help="输出名")
    ap.add_argument("--fit", choices=["cover", "contain"], default="cover")
    ap.add_argument("--anim-fit", choices=["contain", "cover"], default="contain")
    ap.add_argument("--input-fps", type=float, default=30)
    ap.add_argument("--spec", default=None,
                    help="输出规格：harmony（鸿蒙，默认）或 huawei4（华为 4.0）")
    ap.add_argument("--no-sharpen", action="store_true")
    ap.add_argument("--keep", action="store_true", help="保留工作目录和 PNG 帧")
    ap.add_argument("--config", default=str(CONFIG_PATH))
    args = ap.parse_args()
    if bool(args.bg) == bool(args.project):
        ap.error("请且只指定 --bg 或 --project 其中一个")
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    wf = AEWorkflow(cfg, args.bg, args.anim, args.project, args.relink,
                    args.comp, args.out_dir, args.name, args.fit, args.anim_fit,
                    args.input_fps, args.keep, args.no_sharpen, args.spec)
    wf.execute()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"失败: {e}", file=sys.stderr)
        sys.exit(1)
