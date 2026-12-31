"""First-Pass-Right v3.0. Serial, gated, resumable H3 orchestration."""
import argparse
from collections import deque
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

import cv2
import numpy as np

from compile_prompts import validate, OUTFITS, ROTATIONS
from preflight_router import read_frames, windows

HERE = Path(__file__).resolve().parent
BIN = Path(r"C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin")
TELA, FF, FP = [BIN / x for x in ("tela.exe", "ffmpeg.exe", "ffprobe.exe")]
MODELS = r"C:\project\ComfyUI-aki-v3.2\ComfyUI\models"
SPILL = r"C:\tela_spill"
PY = r"C:\project\minimax-h3-tela-swap\.venv\Scripts\python.exe"
TRANSPOSE = {"none": "", "cw90": ",transpose=1", "ccw90": ",transpose=2"}
ENCODE = ["-c:v", "libx264", "-crf", "0", "-pix_fmt", "yuv420p"]
FFMPEG = [FF, "-y", "-v", "error"]
FIX_PROMPT = ("The adult subject matches <Picture 1>. Preserve the visible expression, gaze, "
              "eyelid position, natural lip movement and scene lighting of the canvas.")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def stamp(path):
    st = path.stat()
    return [str(path), st.st_size, st.st_mtime_ns]


def check_count(path, expected):
    count = subprocess.check_output([FP, "-v", "error", "-select_streams", "v:0", "-count_frames",
                                     "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path], text=True)
    if int(count.strip()) != expected:
        raise RuntimeError(f"{path}: expected {expected} frames, decoded {count.strip()}")


def render_args(mode, fix=False):
    return [TELA, "render", "--models", MODELS, "--checkpoint", "minimax-h3-ref2va-nvfp4.safetensors",
            "--lora", "pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:branch",
            "--knots", "1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0",
            "--spark", "on", "--quant", "dit=nvfp4a8", "--quant", "attn=fp8",
            "--vram-budget", "10gb" if fix else "14500mb", "--ram-budget", "8gb" if fix else "18gb",
            "--spill-dir", SPILL, "--preload-codecs", "off", "--seed", "42",
            "--size", "1312x736" if mode == "none" else "736x1312"]


def diagnose(m, hidden):
    flow, zoom, af, src = (m[k] for k in ("flow", "zoom", "af", "s_src"))
    if (flow is not None and flow < .25) or (zoom is not None and zoom > .35):
        return "motion"
    if not hidden:
        if af is None or src is None or m["vf"] < 4 or not all(math.isfinite(v) for v in (af, src)):
            return "insufficient_faces"
        if (af < .30 and src > .50) or (flow is not None and flow >= .40 and af < .34 and src > af + .10):
            return "identity"
    elif m["vf"] >= 4:
        return "unexpected_faces"
    if flow is None or zoom is None or not all(math.isfinite(v) for v in (flow, zoom)):
        return "insufficient_motion"
    return None


def escalation(reason, mp, prev, seg, refmod):
    if reason == "motion":
        return min(.42, max(.38, mp + .04)), None if seg.get("mid_cuts") else prev, False
    if reason == "identity":
        return (mp if refmod else .26), prev, refmod
    return None


def seam_ex7(guide, render, joins):
    def differences(path):
        buf = deque(maxlen=7)
        values = []
        for i, fr in read_frames(path):
            im = cv2.resize(fr, (160, 90), interpolation=cv2.INTER_AREA)
            if i >= 7:
                values.append(cv2.absdiff(im, buf[0]).mean())
            buf.append(im)
        return np.array(values)
    if not joins:
        return []
    ex = differences(render) - differences(guide)
    return [dict(frame=j, ex7_peak=round(float(ex[max(0, j-7):j+8].max()), 3)) for j in joins]


def fix_ranges(records, segments, cuts, limit):
    candidates = []
    for seg in segments:
        if seg["zero_face"]:
            continue
        end = seg["end_f"]
        starts = set(range(seg["start_f"], end - 72, 36))
        if end - seg["start_f"] >= 73:
            starts.add(end - 73)
        for st in sorted(starts):
            if any(st < f < st + 73 for f in cuts):
                continue
            vals = [r["s_target"] for r in records[st:st+73] if r["s_target"] is not None and not r.get("ambiguous")]
            if len(vals) >= 12 and np.mean(vals) < .38:
                candidates.append((float(np.mean(vals)), st))
    picked = []
    for _, st in sorted(candidates):
        if len(picked) >= limit:
            break
        if all(abs(st - other) >= 79 for other in picked):
            picked.append(st)
    return sorted(picked)


def make_mask(path, rows, w, h):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 24, (w, h))
    if not writer.isOpened():
        raise RuntimeError(f"Cannot write {path}")
    try:
        for row in rows:
            m = np.zeros((h, w), np.uint8)
            if row["bbox"] and not row.get("ambiguous"):
                x, y, r, b = map(int, row["bbox"])
                cv2.ellipse(m, ((x+r)//2, (y+b)//2), (max(1, (r-x)//2), max(1, (b-y)//2)), 0, 0, 360, 255, -1)
                m = cv2.GaussianBlur(m, (25, 25), 0)
                for box in row.get("exclude", []):
                    x, y, r, b = map(int, box)
                    cv2.rectangle(m, (x-10, y-10), (r+10, b+10), 0, -1)
            writer.write(cv2.cvtColor(m, cv2.COLOR_GRAY2BGR))
    finally:
        writer.release()


def feather_filter(st, end, total):
    # FFmpeg blend uses a 1-based N. Both internal edges receive six cosine samples.
    left = "N" if st else "7"
    right = "74-N" if end < total else "7"
    weight = f"(0.5-0.5*cos(PI*min(7,min({left},{right}))/7))"
    return f"blend=all_expr='A+(B-A)*{weight}':shortest=1"


class Pipeline:
    def __init__(self, args):
        self.a = args
        self.dry = args.dry_run
        self.out = args.out_dir.resolve()
        self.manifest = read_json(args.manifest)
        self.target = Path(self.manifest["target_ref"]).resolve()
        self.face = (args.face_ref or self.target).resolve()
        self.outfit = (args.outfit_ref or Path("outfit.png")).resolve()
        self.prompts = (args.prompts_dir or args.manifest.parent / "prompts").resolve()
        self.report = self.out / "pipeline_report.json"
        self.state = {"version": "3.0", "probes": {}, "clips": {}, "completed": {}}
        if not self.dry:
            self.out.mkdir(parents=True, exist_ok=True)
            if self.report.exists():
                self.state = read_json(self.report)
                self.state.pop("last_error", None)
            for f in (self.face, self.target, self.outfit):
                if not f.is_file():
                    raise FileNotFoundError(f)
        self.overlap = self.manifest.get("overlap", 5)
        if self.overlap < 0 or not self.manifest["clips"]:
            raise ValueError("Invalid overlap or empty manifest")
        self.config = digest([args.probe_mode, args.probe_all_clips, args.use_refmod,
                              [stamp(p) for p in [self.target, self.face, self.outfit, TELA, *sorted(HERE.glob("*.py"))]]
                              if not self.dry else []])

    def save(self):
        if not self.dry:
            tmp = self.report.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.report)

    def run(self, cmd, output, count=None, extra=None):
        cmd = list(map(str, cmd))
        if self.dry:
            print(subprocess.list2cmdline(cmd))
            return
        products = [output] + ([extra] if extra else [])
        key = str(output.relative_to(self.out))
        completed = self.state["completed"]
        cached = completed.get(key)
        # Include upstream file versions. A rebuilt latent invalidates downstream decodes.
        deps = []
        for arg in cmd:
            if arg.startswith(str(self.out) + os.sep):
                path = Path(arg[:2] + arg[2:].split(":")[0])
                if path not in products and str(path.relative_to(self.out)) in completed and path.is_file():
                    deps.append(stamp(path))
        signature = digest([cmd, deps])
        if cached and cached["command"] == signature and all(p.exists() for p in products):
            if cached["files"] == [stamp(p) for p in products]:
                return
        output.parent.mkdir(parents=True, exist_ok=True)
        print(f"RUN {key}", flush=True)
        log = output.with_suffix(output.suffix + ".log")
        with log.open("w", encoding="utf-8") as stream:
            subprocess.run(cmd, check=True, stdout=stream, stderr=subprocess.STDOUT,
                           env=dict(os.environ, TELA_OVERWRITE="1", PYTHONUTF8="1"))
        if any(not p.is_file() or not p.stat().st_size for p in products):
            raise RuntimeError(f"Missing output for {key}, inspect {log}")
        if count is not None:
            check_count(output, count)
        completed[key] = dict(command=signature, files=[stamp(p) for p in products])
        self.save()

    def slice(self, src, dst, start, end, mode="none", pad=0):
        vf = f"trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS"
        if mode != "none" or src == self.source:
            vf += ",scale=1312:736:flags=lanczos,setsar=1" + TRANSPOSE[mode]
        af = f"atrim=start={start/24:.8f}:end={end/24:.8f},asetpts=PTS-STARTPTS"
        if pad:
            vf += f",tpad=stop_mode=clone:stop={pad}"
            af += f",apad=pad_dur={pad/24:.8f}"
        self.run([*FFMPEG, "-i", src, "-vf", vf, "-af", af, *ENCODE, "-c:a", "aac", dst], dst, end-start+pad)

    def decode(self, latents, dst, count):
        self.run([TELA, "decode", latents[0], *[f"{p}:overlap=5" for p in latents[1:]],
                  "--models", MODELS, "--quant", "vae-video-dec=int8", "--vram-budget", "14500mb",
                  "--ram-budget", "20gb", "--spill-dir", SPILL, "--video-codec", "libx264",
                  "--crf", "0", "--pix-fmt", "yuv420p", "-o", dst], dst, count)

    def af(self, guide, video, out):
        self.run([PY, HERE / "audit_clip_gpu.py", "--target-ref", self.target, "--source-video", guide,
                  "--video", video, "--out-json", out, *(["--multi-face"] if self.multi else [])], out)
        return read_json(out) if not self.dry else None

    def audit(self, guide, video, folder, final=False):
        af = self.af(guide, video, folder / "af.json")
        for kind in (["motion_framing", "mar_gpu"] if final else ["motion_framing"]):
            out = folder / f"{kind}.json"
            self.run([PY, HERE / f"audit_{kind}.py", "--guide", guide, "--render", video, "--out-json", out], out)
        if self.dry:
            return None
        mo = read_json(folder / "motion_framing.json")
        summary = mo["summary"]
        metrics = dict(af=af["stats"]["s_target_mean"], s_src=af["stats"]["s_source_mean"],
                       vf=af["valid_faces"], flow=summary["flow_cos_median"], zoom=summary["zoom_err_max"])
        if final:
            metrics.update(motion=summary, motion_verdict=mo["verdict"], mar=read_json(folder / "mar_gpu.json"),
                           seams=seam_ex7(guide, video, [s["start_f"] for s in self.segs[1:]]))
        return metrics

    def bake(self):
        mod = self.out / f"character_{self.config[:12]}.safetensors"
        self.run([TELA, "refmod", "--models", MODELS, "--concept", "character",
                  "--ref", f"{self.face}:0.92mp", "-o", mod], mod)
        return mod

    def attempt(self, folder, seg, guide, prompt, n, mp, prev, use_mod, probe):
        lat = folder / "latent.safetensors"
        preview = folder / "check.mp4"
        face = f"{self.face}:0.92mp" + (":prompt" if seg["zero_face"] else "")
        outfit = ":0.65mp:prompt" if seg["outfit_mode"] == "prompt_065mp" else ":0.45mp"
        cmd = [*render_args(self.mode), "--ref", face, "--ref", str(self.outfit) + outfit,
               "--ref", f"{guide}:{mp:.2f}mp", "--audio", "forced", "--frames", n,
               "--prompt", "@" + str(prompt), "--window-frames", 0 if n <= 107 else 107]
        if n > 107:
            cmd += ["--window-overlap", 22, "--window-blend", "warmup:4:5"]
        if prev:
            cmd += ["--extend", f"{prev}:5:no-audio"]
        if use_mod:
            cmd += ["--refmod", use_mod]
        if probe and self.a.probe_mode == "step2":
            self.run([*cmd, "--stop-after-step", 2, "--stop-preview", preview, "-o", lat], preview, n, lat)
        elif probe:
            self.run([*cmd, "-o", preview], preview, n)
        else:
            self.run([*cmd, "--decode=off", "-o", lat], lat)
            self.decode([lat], preview, n)
        return lat, self.audit(guide, preview, folder)

    def guarded(self, seg, prev=None, probe=False, window=0, recipe=None):
        root = self.work / (f"probe_{seg['seg']}_w{window+1}" if probe else seg["seg"])
        start, end = seg["start_f"], seg["end_f"]
        prompt = self.prompts / f"{self.cid}_{seg['seg']}.txt"
        if probe:
            start = seg["windows"][window]["start_f"]
            end = min(end, start + 73)
            if not self.dry:
                root.mkdir(parents=True, exist_ok=True)
                text = prompt.read_text(encoding="utf-8").split("||")[window].strip()
                (root / "window.txt").write_bytes(text.encode("utf-8"))
            prompt = root / "window.txt"
        # H3 grid is 5 + 17k. Pad only the tail, strip padding at assembly.
        n = max(73, 5 + 17 * math.ceil((end-start-5) / 17))
        guide = root / "guide.mp4"
        self.slice(self.source, guide, start, end, self.mode, n-(end-start))
        mp = float(seg["guide_mp"])
        mod = False
        can_mod = self.a.use_refmod and not self.multi and not seg["zero_face"]
        if recipe and recipe.get("seg") == seg["seg"]:
            mp, mod = recipe["guide_mp"], recipe["refmod"] and can_mod
        history = []
        if self.dry and can_mod:
            print("Conditional on identity leak: bake with tela refmod and retry once with --refmod")
        for i in range(2):
            module = None
            if mod:
                try:
                    module = self.bake()
                except (subprocess.CalledProcessError, RuntimeError) as exc:
                    self.state["refmod_error"] = str(exc)
                    print("RefMod unavailable, using 0.26mp", file=sys.stderr)
                    mp, mod, can_mod = .26, False, False
                    if history and history[-1]["guide_mp"] == mp:
                        break
            lat, metrics = self.attempt(root / f"try{i+1}", seg, guide, prompt, n, mp, prev, module, probe)
            reason = None if self.dry else diagnose(metrics, seg["zero_face"])
            if probe and metrics and not seg["zero_face"] and metrics["af"] is not None and metrics["af"] < .30:
                reason = reason or "low_identity"
            history.append(dict(guide_mp=mp, refmod=mod, extend=bool(prev), metrics=metrics, reason=reason))
            if reason is None or i:
                break
            change = escalation(reason, mp, prev, seg, can_mod and not mod)
            if change is None or change == (mp, prev, mod):
                break
            mp, prev, mod = change
        return dict(seg=seg["seg"], window=window+1 if probe else None, passed=reason is None,
                    reason=reason, attempts=history, guide_mp=mp, refmod=mod, latent=None if probe and self.a.probe_mode == "full73" else str(lat),
                    extend=bool(prev), frames=n)

    def assemble(self, groups):
        inputs, filters, labels = [], [], []
        for i, group in enumerate(groups):
            dst = self.work / f"group{i}.mp4"
            length = sum(row["frames"] for row in group) - 5*(len(group)-1)
            self.decode([row["latent"] for row in group], dst, length)
            inputs.extend(["-i", dst])
            a = self.overlap if i else 0
            filters.append(f"[{i}:v]trim=start_frame={a},setpts=PTS-STARTPTS[v{i}]")
            labels.append(f"[v{i}]")
        filters.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0,trim=end_frame={self.frames}[base]")
        base = self.work / "upright.mp4"
        self.run([*FFMPEG, *inputs, "-filter_complex", ";".join(filters), "-map", "[base]",
                  "-an", *ENCODE, base], base, self.frames)
        return base

    def repair(self, base, guide):
        if not self.a.max_fixes or all(s["zero_face"] for s in self.segs):
            return base, []
        af = self.af(guide, base, self.work / "before.json")
        if self.dry:
            print("Conditional Pass 2: --facefix for eligible 73f regions, gain >= 0.05, 6f cosine")
            return base, []
        cuts = [c["frame"] for c in self.clip.get("cuts", [])]
        ranges = fix_ranges(af["frames"], self.segs, cuts, self.a.max_fixes)
        logs = []
        for st in ranges:
            folder = self.work / f"fix_{st}"
            end = st + 73
            canvas, mask, fix, src, blend = [folder / f"{k}.mp4" for k in ("canvas", "mask", "fix", "src", "blend")]
            self.slice(base, canvas, st, end)
            self.slice(guide, src, st, end)
            rows = af["frames"][st:end]
            make_mask(mask, rows, af["width"], af["height"])
            self.run([*render_args(self.mode, True), "--window-frames", 0, "--canvas", canvas,
                      "--mask", f"{mask}:grow=0", "--facefix", "--denoise", .65, "--frames", 73,
                      "--audio", src, "--ref", f"{self.face}:0.92mp", "--prompt", FIX_PROMPT, "-o", fix], fix, 73)
            # Measure the actual feathered patch on matching frames, before splicing.
            self.run([*FFMPEG, "-i", canvas, "-i", fix, "-filter_complex", feather_filter(st, end, self.frames),
                      "-an", *ENCODE, blend], blend, 73)
            after = self.af(src, blend, folder / "after.json")
            deltas = [b["s_target"] - a["s_target"] for a, b in zip(rows, after["frames"])
                      if a["s_target"] is not None and b["s_target"] is not None
                      and not a.get("ambiguous") and not b.get("ambiguous")]
            gain = float(np.mean(deltas)) if len(deltas) >= 12 else None
            accept = gain is not None and gain >= .05
            logs.append(dict(start_f=st, gain=gain, accepted=accept))
            if accept:
                result = folder / "patched.mp4"
                graph, labels = [], []
                if st:
                    graph.append(f"[0:v]trim=end_frame={st},setpts=PTS-STARTPTS[left]")
                    labels.append("[left]")
                labels.append("[1:v]")
                if end < self.frames:
                    graph.append(f"[0:v]trim=start_frame={end},setpts=PTS-STARTPTS[right]")
                    labels.append("[right]")
                graph.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0[out]")
                self.run([*FFMPEG, "-i", base, "-i", blend, "-filter_complex", ";".join(graph),
                          "-map", "[out]", "-an", *ENCODE, result], result, self.frames)
                base = result
        return base, logs

    def render(self, record, probe):
        groups = []
        for seg in self.segs:
            prev = None
            if groups and len(groups[-1]) < 4 and seg["join_prev"] == "extend5":
                prev = groups[-1][-1]["latent"]
            row = self.guarded(seg, prev=prev, recipe=probe if probe.get("cid") == self.cid else None)
            record["segments"][seg["seg"]] = row
            self.save()
            if not row["passed"]:
                record["status"] = "aborted_at_" + seg["seg"]
                self.save()
                return False
            if not row["extend"]:
                groups.append([])
            groups[-1].append(row)
        base = self.assemble(groups)
        guide = self.work / "guide_full.mp4"
        self.slice(self.source, guide, 0, self.frames, self.mode)
        upright, record["facefix"] = self.repair(base, guide)
        metrics = self.audit(guide, upright, self.work / "final", final=True)
        record["audit"] = metrics
        dst = self.work / f"{self.cid}_native.mp4"
        inverse = {"cw90": "transpose=2", "ccw90": "transpose=1", "none": "null"}[self.mode]
        self.run([*FFMPEG, "-i", upright, "-i", self.source, "-map", "0:v:0", "-map", "1:a:0?",
                  "-vf", inverse, "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
                  "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", dst], dst, self.frames)
        record["output"] = str(dst)
        issue = metrics and (metrics["motion_verdict"] == "FAIL" or
                             diagnose(metrics, all(s["zero_face"] for s in self.segs)))
        record["status"] = "review" if issue else "complete"
        self.save()
        return not issue

    def prepare(self, clip):
        cid, mode = clip["cid"], clip["rotate_mode"]
        if not re.fullmatch(r"[\w-]+", cid) or mode not in ROTATIONS:
            raise ValueError(f"Invalid cid or orientation: {cid}, {mode}")
        source = Path(clip["path"]).resolve()
        data = [self.config, clip, self.overlap]
        if not self.dry:
            data.append(stamp(source))
            if abs(clip["fps"] - 24) > .01:
                raise ValueError("Use a normalized 24 fps guide")
        segments = []
        last = 0
        for i, original in enumerate(clip["segments"]):
            seg = original.copy()
            sn = f"s{i+1}"
            a, b = seg["start_f"], seg["end_f"]
            if (seg["seg"] != sn or a != (last-self.overlap if i else 0) or b <= last or
                    seg.get("rotate_mode", mode) != mode or not 0 < float(seg["guide_mp"]) <= 1 or
                    seg["join_prev"] not in (("hard", "extend5") if i else ("none",)) or
                    (seg["join_prev"] == "extend5" and self.overlap != 5)):
                raise ValueError(f"{cid}/{sn}: invalid segment geometry, guide or join")
            last = b
            spans = list(windows(a, b))
            if [(w["start_f"], w["end_f"]) for w in seg["windows"]] != spans:
                raise ValueError(f"{cid}/{sn}: unexpected window layout")
            prompt = self.prompts / f"{cid}_{sn}.txt"
            metadata = self.prompts / f"{cid}_{sn}_meta.json"
            if not self.dry or self.a.prompts_dir or metadata.exists() or prompt.exists():
                meta = read_json(metadata)
                if ((meta["cid"], meta["seg"], meta["rotate_mode"], meta["windows"]) != (cid, sn, mode, len(spans))
                        or meta["outfit_mode"] not in OUTFITS
                        or (meta["zero_face"] and meta["outfit_mode"] != "prompt_065mp")
                        or (meta["outfit_mode"] == "prompt_065mp" and not meta["require_kw"])):
                    raise ValueError(f"{cid}/{sn}: prompt metadata mismatch")
                errors = validate(prompt, meta)
                if errors:
                    raise ValueError("\n".join(errors))
                data += [meta, prompt.read_text(encoding="utf-8")]
                for k in ("zero_face", "wide_shot", "outfit_mode", "has_male_face"):
                    seg[k] = meta[k]
            segments.append(seg)
        if not segments or last != clip["frames"]:
            raise ValueError(f"{cid}: incomplete segment coverage")
        return dict(clip=clip, cid=cid, source=source, mode=mode, frames=last, segs=segments,
                    multi=any(s.get("has_male_face") or s.get("multi_face_samples") for s in segments),
                    work=self.out / f"{cid}_{digest(data)[:12]}")

    def select(self, job):
        self.clip, self.cid, self.source = job["clip"], job["cid"], job["source"]
        self.mode, self.frames, self.segs = job["mode"], job["frames"], job["segs"]
        self.multi, self.work = job["multi"], job["work"]

    def choose(self, jobs):
        choices = []
        for job in jobs:
            for s in job["segs"][:1] if self.a.probe_all_clips else job["segs"]:
                for i, w in enumerate(s["windows"]):
                    if w["end_f"] - w["start_f"] < 73:
                        continue
                    bucket = job["clip"]["risk_bucket"]
                    score = w.get("valid_samples", 0) / max(w.get("samples", 1), 1)
                    if bucket == "high_motion_or_cut":
                        score += w.get("motion_mad_p90", 0) / 10 + 3 * any(
                            w["start_f"] < f < w["start_f"] + 73 for f in s.get("mid_cuts", []))
                    if bucket == "live_expr_closed_eyes":
                        score += w.get("closed_eye_ratio") or 0
                    if not s["zero_face"] and w.get("zero_face"):
                        score -= 10
                    choices.append((score, job, s, i))
        if not choices:
            raise ValueError("No complete 73-frame probe window")
        return max(choices, key=lambda x: x[0])[1:]

    def execute(self):
        buckets = {}
        seen = set()
        for clip in self.manifest["clips"]:
            cid = clip["cid"]
            if cid.casefold() in seen:
                raise ValueError(f"Duplicate cid {cid}")
            seen.add(cid.casefold())
            if clip["risk_bucket"] == "high_risk_skip":
                self.state["clips"][cid] = {"status": "high_risk_skip"}
                print("SKIP", cid)
                continue
            key = cid if self.a.probe_all_clips else clip["risk_bucket"]
            buckets.setdefault(key, []).append(self.prepare(clip))
        failed = False
        gates = self.state["probes"]
        # Finish every bucket probe before launching any chain.
        for key, jobs in buckets.items():
            job, seg, window = self.choose(jobs)
            self.select(job)
            signature = digest([j["work"] for j in jobs])
            if self.a.mode != "render":
                print("PROBE", key, self.cid, seg["seg"], window + 1)
                gates[key] = dict(passed=False, reason="incomplete", signature=signature)
                self.save()
                gates[key] = dict(self.guarded(seg, probe=True, window=window), cid=self.cid, signature=signature)
                self.save()
            gate = gates.get(key, {})
            if self.dry and self.a.mode == "render":
                print("CONDITIONAL on passing probe:", key)
                gate = {"passed": True, "signature": signature}
            if gate.get("signature") != signature or not gate.get("passed"):
                print("BLOCKED", key, "missing, changed or failed probe", gate.get("reason"))
                for j in jobs:
                    self.state["clips"][j["cid"]] = dict(status="blocked_probe", bucket=key)
                failed = True
            else:
                for j in jobs:
                    j["gate"] = gate
        if self.a.mode != "probe":
            for jobs in buckets.values():
                for job in jobs:
                    if "gate" not in job:
                        continue
                    self.select(job)
                    record = dict(status="running", work=str(self.work), segments={})
                    self.state["clips"][self.cid] = record
                    print("RENDER", self.cid)
                    if not self.render(record, job["gate"]):
                        failed = True
        self.save()
        return 2 if failed else 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--out-dir", "--out", required=True, type=Path)
    p.add_argument("--prompts-dir", "--prompts", type=Path)
    p.add_argument("--face-ref", type=Path)
    p.add_argument("--outfit-ref", type=Path)
    p.add_argument("--mode", choices=("probe", "render", "all"), default="all")
    p.add_argument("--probe-mode", choices=("step2", "full73"), default="step2")
    p.add_argument("--probe-all-clips", action="store_true")
    p.add_argument("--use-refmod", action="store_true")
    p.add_argument("--max-fixes", type=int, default=2)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    if args.max_fixes < 0 or (not args.dry_run and not args.outfit_ref):
        p.error("Require nonnegative --max-fixes and --outfit-ref for execution")
    pipeline = None
    try:
        pipeline = Pipeline(args)
        return pipeline.execute()
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        if pipeline is not None:
            pipeline.state["last_error"] = str(exc)
            pipeline.save()
        print(f"STOP: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
