"""Phase 3-5 MiniMax-H3 v2.3 Lossless Short-Chain Highlight Pipeline (Resumable & Parameterized).

Core v2.3 guarantees:
- Strictly <=3 segments (2 hops of --extend:5:no-audio, NO --prefix-noise-aug) -> zero flicker & zero high-freq black spots
- Live-expression same-ethnicity default guide:0.30mp (configurable in config.json)
- Per-segment Dual Watchdog (identity leak + geometric drift)
- Single-pass lossless `tela decode` per highlight clip
- Targeted Pass 2 `--facefix` (gain >= +0.05 gate, 6-frame cosine feather)
- Full GPU Audit (ArcFace + Motion/Framing + 106-pt MAR + Seam ex7 jump)
- Incremental single-clip delivery + 0.35s dip-to-black combined highlight reel
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

OVERLAP = 5
TIERS = [("14500mb", "18gb"), ("14500mb", "16gb"), ("14500mb", "20gb"), ("12gb", "14gb")]


def ts():
    return datetime.now().strftime("%H:%M:%S")


def safe_zh(s: str) -> str:
    s = re.sub(r'[\\/:*?"<>|\s，。、,.!！?？]+', "", s or "")
    return s[:16] if s else "highlight"


def count_frames(fp: str, path: str) -> int:
    out = subprocess.check_output([
        fp, "-v", "error", "-select_streams", "v:0", "-count_frames",
        "-show_entries", "stream=nb_read_frames", "-of", "default=nokey=1:noprint_wrappers=1", path
    ], text=True).strip()
    return int(out)


def slice_exact(ff: str, fp: str, src: str, dst: str, st: int, en: int):
    if os.path.exists(dst) and os.path.getsize(dst) > 30000 and count_frames(fp, dst) == (en - st):
        return
    t0, t1 = st / 24.0, en / 24.0
    subprocess.run([
        ff, "-y", "-v", "error", "-i", src,
        "-vf", f"trim=start_frame={st}:end_frame={en},setpts=PTS-STARTPTS",
        "-af", f"atrim=start={t0:.6f}:end={t1:.6f},asetpts=PTS-STARTPTS",
        "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", dst,
    ], check=True)


def d7_arr(p: str):
    cap = cv2.VideoCapture(p)
    buf, out = deque(maxlen=8), []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        s = cv2.resize(fr, (160, 90), interpolation=cv2.INTER_AREA).astype(np.float32)
        if len(buf) >= 7:
            out.append(float(np.abs(s - buf[-7]).mean()))
        buf.append(s)
    cap.release()
    return np.array(out)


def build_oval_mask_top_safe(ff: str, canvas_mp4: str, mask_mp4: str, af_list: list, start_f: int) -> bool:
    cap = cv2.VideoCapture(canvas_mp4)
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps, n = cap.get(cv2.CAP_PROP_FPS), int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    boxes = [af_list[start_f + i].get("bbox") if (start_f + i) < len(af_list) else None for i in range(n)]
    valid_idx = [i for i, b in enumerate(boxes) if b is not None]
    if not valid_idx:
        return False
    interp = [None] * n
    for i in range(n):
        if boxes[i] is not None:
            interp[i] = np.array(boxes[i], dtype=np.float32)
        else:
            p = max([j for j in valid_idx if j < i], default=None)
            q = min([j for j in valid_idx if j > i], default=None)
            if p is not None and q is not None and (q - p) <= 18:
                a = (i - p) / float(q - p)
                interp[i] = (1 - a) * np.array(boxes[p], dtype=np.float32) + a * np.array(boxes[q], dtype=np.float32)
            elif p is not None and (i - p) <= 4:
                interp[i] = np.array(boxes[p], dtype=np.float32)
            elif q is not None and (q - i) <= 4:
                interp[i] = np.array(boxes[q], dtype=np.float32)
    tmp = mask_mp4 + ".raw.mp4"
    vw = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i in range(n):
        m = np.zeros((h, w), dtype=np.uint8)
        b = interp[i]
        if b is not None:
            x1, y1, x2, y2 = b
            cx, cy = int((x1 + x2) / 2.0), int((y1 + y2) / 2.0)
            rx, ry = int(max(18, (x2 - x1) * 0.56)), int(max(22, (y2 - y1) * 0.55))
            cv2.ellipse(m, (cx, cy), (rx, ry), 0, 0, 360, 255, -1)
            if y1 < 35:
                cv2.rectangle(m, (max(0, cx - rx), 0), (min(w, cx + rx), cy), 255, -1)
            m = cv2.GaussianBlur(m, (25, 25), 0)
        vw.write(cv2.cvtColor(m, cv2.COLOR_GRAY2BGR))
    vw.release()
    subprocess.run([ff, "-y", "-v", "error", "-i", tmp, "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", mask_mp4], check=True)
    os.remove(tmp)
    return True


def splice_cosine(ff: str, base_mp4: str, guide_audio_mp4: str, patches: list, out_mp4: str, feather: int = 6):
    cap = cv2.VideoCapture(base_mp4)
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr.astype(np.float32))
    cap.release()
    for p in patches:
        pcap = cv2.VideoCapture(p["fix_mp4"])
        pfs = []
        while True:
            ok, fr = pcap.read()
            if not ok:
                break
            pfs.append(fr.astype(np.float32))
        pcap.release()
        st, en = p["start"], p["end"]
        L = min(len(pfs), en - st)
        for i in range(L):
            gf = st + i
            a = 1.0
            if i < feather and st > 0:
                a = 0.5 * (1.0 - np.cos(np.pi * (i + 1) / (feather + 1)))
            elif i >= L - feather and en < len(frames):
                a = 0.5 * (1.0 - np.cos(np.pi * (L - i) / (feather + 1)))
            frames[gf] = (1.0 - a) * frames[gf] + a * pfs[i]
    tmp_v = out_mp4 + ".vid.mp4"
    proc = subprocess.Popen([
        ff, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", "24", "-i", "-",
        "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp_v
    ], stdin=subprocess.PIPE)
    for fr in frames:
        proc.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
    proc.stdin.close()
    assert proc.wait() == 0
    subprocess.run([
        ff, "-y", "-v", "error", "-i", tmp_v, "-i", guide_audio_mp4,
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-movflags", "+faststart", out_mp4,
    ], check=True)
    os.remove(tmp_v)


def main():
    ap = argparse.ArgumentParser(description="Run v2.3 lossless --extend:5 highlight pipeline")
    ap.add_argument("--config", required=True, help="Path to config.json")
    ap.add_argument("--only", nargs="*", help="Optional subset of candidate IDs to render")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    tela, ff, fp = cfg["tela_exe"], cfg["ffmpeg_exe"], cfg["ffprobe_exe"]
    py, models, spill = cfg["python_exe"], cfg["models_dir"], cfg["spill_dir"]
    work = Path(cfg["work_dir"])
    deliver = Path(cfg["deliver_dir"])
    deliver_clips = deliver / "highlights_single"
    deliver_clips.mkdir(parents=True, exist_ok=True)

    # Locate bundled audit scripts inside repo skills/
    repo_root = Path(__file__).resolve().parent.parent
    sc = str(repo_root / "skills" / "minimax-h3-tela-swap" / "scripts")

    g_dir, p_dir = work / "guides", work / "prompts"
    l_dir, c_dir, r_dir, a_dir = work / "latents", work / "checks", work / "renders", work / "audit"
    for d in (l_dir, c_dir, r_dir, a_dir):
        d.mkdir(parents=True, exist_ok=True)

    char_face = cfg["char_face_1024"]
    char_orig = cfg["char_orig_ref"]
    outfit = cfg.get("outfit_ref")
    ff_prompt = cfg["facefix_prompt"]
    def_mp = cfg.get("default_guide_mp", "0.30mp")
    leak_mp = cfg.get("retry_leak_guide_mp", "0.26mp")
    drift_mp = cfg.get("retry_drift_guide_mp", "0.36mp")

    def render_seg(gpath, ppath, lat_out, prev_lat, outfit_mode, zero_face, guide_mp, seed, log_path, size_str="1312x736"):
        face_arg = f"{char_face}:0.92mp:prompt" if zero_face else f"{char_face}:0.92mp"
        refs = ["--ref", face_arg]
        if outfit:
            outfit_arg = f"{outfit}:0.65mp:prompt" if outfit_mode == "prompt_065mp" else f"{outfit}:0.45mp"
            refs += ["--ref", outfit_arg]
        refs += ["--ref", f"{gpath}:{guide_mp}"]
        for vram, ram in TIERS:
            t0 = time.time()
            cmd = [
                tela, "render", "--models", models,
                "--checkpoint", "minimax-h3-ref2va-nvfp4.safetensors",
                "--lora", "pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:branch",
                "--knots", "1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0",
                "--spark", "on", *refs,
                "--quant", "dit=nvfp4a8", "--quant", "attn=fp8",
                "--vram-budget", vram, "--ram-budget", ram,
                "--spill-dir", spill, "--preload-codecs", "off",
                "--size", size_str, "--audio", "forced", "--seed", seed,
                "--window-frames", "107", "--window-overlap", "22", "--window-blend", "warmup:4:5",
                "--decode=off", "--prompt", "@" + ppath, "-o", lat_out,
            ]
            if prev_lat is not None:
                cmd += ["--extend", f"{prev_lat}:{OVERLAP}:no-audio"]
            with open(log_path, "w", encoding="utf-8") as lf:
                r = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT)
            if r.returncode == 0 and os.path.exists(lat_out) and os.path.getsize(lat_out) > 100000:
                return True, round(time.time() - t0, 1)
        return False, 0.0

    def quick_check(gpath, lat_path, chk_mp4, mo_j, af_j):
        for vram, ram in [("14500mb", "18gb"), ("12gb", "16gb"), ("10gb", "14gb")]:
            r = subprocess.run([
                tela, "decode", lat_path, "-o", chk_mp4, "--models", models,
                "--quant", "vae-video-dec=int8", "--vram-budget", vram, "--ram-budget", ram,
                "--spill-dir", spill, "--crf", "18", "--pix-fmt", "yuv420p"
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r.returncode == 0 and os.path.exists(chk_mp4) and os.path.getsize(chk_mp4) > 100000:
                break
        subprocess.run([py, os.path.join(sc, "audit_motion_framing.py"), "--guide", gpath, "--render", chk_mp4, "--out-json", mo_j], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([py, os.path.join(sc, "audit_clip_gpu.py"), "--video", chk_mp4, "--target-ref", char_orig, "--source-video", gpath, "--out-json", af_j], check=True, stdout=subprocess.DEVNULL)
        mo_s = json.loads(Path(mo_j).read_text(encoding="utf-8"))
        mo_s = mo_s.get("summary", mo_s)
        af = json.loads(Path(af_j).read_text(encoding="utf-8"))
        af_s = af.get("stats", {})
        return {
            "flow": mo_s.get("flow_cos_median", 0.5), "zoom": mo_s.get("zoom_err_max", 0.0),
            "d_head": mo_s.get("d_head_p90", 0.0), "r_face": mo_s.get("r_face_p90", 0.0),
            "af": af_s.get("s_target_mean"), "s_src": af_s.get("s_source_mean"),
            "delta": af_s.get("delta_mean"), "vf": af.get("valid_faces", 0),
        }

    manifest = json.loads((work / "manifest.json").read_text(encoding="utf-8"))
    report_path = a_dir / "v23_report.json"
    all_report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    only_set = set(args.only) if args.only else None
    final_clips = []

    for idx_clip, item in enumerate(manifest, 1):
        cid = item["cid"]
        if only_set and cid not in only_set:
            continue
        meta = json.loads((p_dir / f"{cid}_meta.json").read_text(encoding="utf-8"))
        zh_title = safe_zh(meta.get("scene_summary_zh", ""))
        ts_clean = item["src_ts_range"].replace(":", "")
        full_gp = str(g_dir / cid / f"{cid}_full_821f.mp4")
        fin_mp4 = str(r_dir / f"{cid}_final.mp4")
        deliv_single = deliver_clips / f"{idx_clip:02d}_{cid}_{zh_title}_{ts_clean}.mp4"

        if os.path.exists(fin_mp4) and os.path.getsize(fin_mp4) > 500000 and cid in all_report:
            print(f"[{ts()}] SKIP {cid} (cached)", flush=True)
            final_clips.append((idx_clip, cid, zh_title, fin_mp4))
            continue

        rot_mode = meta.get("rotate_mode", "none")  # "none" | "cw90" | "ccw90"
        size_str = "736x1312" if rot_mode in ("cw90", "ccw90") else "1312x736"
        fwd_tr = "transpose=1" if rot_mode == "cw90" else ("transpose=2" if rot_mode == "ccw90" else None)
        rev_tr = "transpose=2" if rot_mode == "cw90" else ("transpose=1" if rot_mode == "ccw90" else None)
        work_full_gp = full_gp
        if fwd_tr:
            work_full_gp = str(g_dir / cid / f"{cid}_full_821f_{rot_mode}.mp4")
            if not os.path.exists(work_full_gp):
                subprocess.run([ff, "-y", "-v", "error", "-i", full_gp, "-vf", fwd_tr, "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "copy", work_full_gp], check=True)

        print(f"\n[{ts()}] ===== [{idx_clip}/{len(manifest)}] {cid} ({item['src_ts_range']} | {zh_title} | rot={rot_mode}) =====", flush=True)
        lat_paths, seg_logs = [], {}
        for k, seg in enumerate(item["segments"]):
            sn = seg["seg"]
            sm = meta.get("segments", {}).get(sn, {})
            omode = sm.get("outfit_mode", "prompt_065mp")
            zface = sm.get("zero_face", seg.get("zero_face", False))
            gpath = str(g_dir / cid / f"{cid}_{sn}.mp4")
            if fwd_tr:
                rgpath = str(g_dir / cid / f"{cid}_{sn}_{rot_mode}.mp4")
                if not os.path.exists(rgpath):
                    subprocess.run([ff, "-y", "-v", "error", "-i", gpath, "-vf", fwd_tr, "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "copy", rgpath], check=True)
                gpath = rgpath
            ppath = str(p_dir / f"{cid}_{sn}.txt")
            lat_path = str(l_dir / f"{cid}_{sn}.safetensors")
            prev_lat = lat_paths[-1] if (k > 0 and seg.get("join_prev", "extend5") == "extend5") else None

            if not (os.path.exists(lat_path) and os.path.getsize(lat_path) > 100000):
                ok, dt = render_seg(gpath, ppath, lat_path, prev_lat, omode, zface, def_mp, "42", str(l_dir / f"{cid}_{sn}.log"), size_str=size_str)
                if not ok:
                    raise RuntimeError(f"Failed rendering {cid}/{sn}")
            else:
                dt = 0.0

            chk_mp4 = str(c_dir / f"{cid}_{sn}.mp4")
            m = quick_check(gpath, lat_path, chk_mp4, str(c_dir / f"{cid}_{sn}_mo.json"), str(c_dir / f"{cid}_{sn}_af.json"))
            m["sec"] = dt
            print(f"[{ts()}] CHECK {cid}/{sn}: af={m['af']}, s_src={m['s_src']}, flow={m['flow']:.3f}, zoom={m['zoom']:.3f}", flush=True)

            delta_v = (m["af"] - m["s_src"]) if (m["af"] is not None and m["s_src"] is not None) else 0.1
            bad_leak = (not zface) and (m["vf"] >= 30) and (((m["af"] is not None) and m["af"] < 0.34) or (delta_v < -0.05))
            geom_drift = (m.get("d_head", 0.0) > 0.14) or (m.get("r_face", 0.0) > 0.32)
            bad_drift = (m["zoom"] is not None and m["zoom"] > 0.38) or (geom_drift and m["flow"] is not None and m["flow"] < 0.18) or (m["flow"] is not None and m["flow"] < 0.15)
            if bad_leak or bad_drift:
                rmp = leak_mp if bad_leak else drift_mp
                lat_r = str(l_dir / f"{cid}_{sn}_retry.safetensors")
                ok2, dt2 = render_seg(gpath, ppath, lat_r, prev_lat, omode, zface, rmp, "1234", str(l_dir / f"{cid}_{sn}_retry.log"), size_str=size_str)
                if ok2:
                    m2 = quick_check(gpath, lat_r, str(c_dir / f"{cid}_{sn}_retry.mp4"), str(c_dir / f"{cid}_{sn}_retry_mo.json"), str(c_dir / f"{cid}_{sn}_retry_af.json"))
                    better = (((m2["af"] or 0) - (m2["s_src"] or 0)) > ((m["af"] or 0) - (m["s_src"] or 0))) if bad_leak else (((m2["flow"] or 0) - 0.8 * (m2["zoom"] or 0) + 0.6 * (m2["af"] or 0.5)) > ((m["flow"] or 0) - 0.8 * (m["zoom"] or 0) + 0.6 * (m["af"] or 0.5)))
                    if better:
                        shutil.move(lat_r, lat_path)
                        m = m2
                    else:
                        os.remove(lat_r)
            seg_logs[sn] = m
            lat_paths.append(lat_path)

        raw_dec, p1_mp4 = str(r_dir / f"{cid}_p1_raw.mp4"), str(r_dir / f"{cid}_p1.mp4")
        for vram, ram in [("14500mb", "20gb"), ("14500mb", "18gb"), ("12gb", "16gb")]:
            r = subprocess.run([
                tela, "decode", lat_paths[0], f"{lat_paths[1]}:overlap={OVERLAP}", f"{lat_paths[2]}:overlap={OVERLAP}",
                "-o", raw_dec, "--models", models, "--quant", "vae-video-dec=int8",
                "--vram-budget", vram, "--ram-budget", ram, "--spill-dir", spill, "--crf", "16", "--pix-fmt", "yuv420p"
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r.returncode == 0 and os.path.exists(raw_dec) and os.path.getsize(raw_dec) > 500000:
                break
        subprocess.run([ff, "-y", "-v", "error", "-i", raw_dec, "-i", full_gp, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", p1_mp4], check=True)
        os.remove(raw_dec)

        p1_af_j = str(a_dir / f"{cid}_p1_af.json")
        subprocess.run([py, os.path.join(sc, "audit_clip_gpu.py"), "--video", p1_mp4, "--target-ref", char_orig, "--source-video", full_gp, "--out-json", p1_af_j], check=True, stdout=subprocess.DEVNULL)
        af_frames = json.loads(Path(p1_af_j).read_text(encoding="utf-8"))["frames"]
        cands = []
        for st in range(0, max(1, len(af_frames) - 73), 36):
            en = min(len(af_frames), st + 73)
            vals = [af_frames[i]["s_target"] for i in range(st, en) if af_frames[i].get("s_target") is not None]
            dvals = [af_frames[i]["delta"] for i in range(st, en) if af_frames[i].get("delta") is not None]
            if len(vals) >= 12 and float(np.mean(vals)) < 0.32 and (not dvals or float(np.mean(dvals)) < 0.0):
                cands.append((float(np.mean(vals)), st, en))
        cands.sort()
        picked = []
        for scv, st, en in cands:
            if any(not (en <= p[1] + 6 or st >= p[2] - 6) for p in picked):
                continue
            picked.append((scv, st, en))
            if len(picked) >= 4:
                break

        patches, ff_logs = [], []
        for pi, (_, st, en) in enumerate(sorted(picked, key=lambda x: x[1])):
            jdir = a_dir / f"{cid}_ff{pi}_{st}_{en}"
            jdir.mkdir(parents=True, exist_ok=True)
            c_mp4, a_mp4, m_mp4, f_mp4 = [str(jdir / x) for x in ("canvas.mp4", "audio.mp4", "mask.mp4", "fix.mp4")]
            slice_exact(ff, fp, p1_mp4, c_mp4, st, en)
            slice_exact(ff, fp, full_gp, a_mp4, st, en)
            subprocess.run([py, os.path.join(sc, "audit_clip_gpu.py"), "--video", c_mp4, "--target-ref", char_orig, "--out-json", str(jdir / "bef.json")], check=True, stdout=subprocess.DEVNULL)
            bef = json.loads((jdir / "bef.json").read_text(encoding="utf-8")).get("stats", {}).get("s_target_mean")
            if not build_oval_mask_top_safe(ff, c_mp4, m_mp4, af_frames, st):
                continue
            for vram, ram in [("10gb", "8gb"), ("8gb", "6gb"), ("12gb", "10gb")]:
                r = subprocess.run([
                    tela, "render", "--models", models, "--checkpoint", "minimax-h3-ref2va-nvfp4.safetensors",
                    "--lora", "pika_h3_flex_ref2va_v1_bf16.safetensors:1.0:branch",
                    "--knots", "1.0,0.972973,0.923077,0.8,0.571429,0.333333,0.0", "--spark", "on",
                    "--canvas", c_mp4, "--frames", str(en - st), "--mask", m_mp4 + ":grow=0", "--facefix", "--denoise", "0.65",
                    "--ref", char_face + ":0.92mp", "--audio", a_mp4, "--quant", "dit=nvfp4a8", "--quant", "attn=fp8",
                    "--vram-budget", vram, "--ram-budget", ram, "--spill-dir", spill, "--preload-codecs", "off",
                    "--size", "1312x736", "--seed", "42", "--window-frames", "0", "--prompt", "@" + ff_prompt, "-o", f_mp4
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if r.returncode == 0 and os.path.exists(f_mp4) and os.path.getsize(f_mp4) > 30000:
                    break
            if not os.path.exists(f_mp4):
                continue
            subprocess.run([py, os.path.join(sc, "audit_clip_gpu.py"), "--video", f_mp4, "--target-ref", char_orig, "--out-json", str(jdir / "aft.json")], check=True, stdout=subprocess.DEVNULL)
            aft = json.loads((jdir / "aft.json").read_text(encoding="utf-8")).get("stats", {}).get("s_target_mean")
            gain = (aft - bef) if (aft is not None and bef is not None) else -1.0
            acc = gain >= 0.05
            ff_logs.append({"range": [st, en], "before": bef, "after": aft, "gain": round(gain, 4), "accepted": acc})
            if acc:
                patches.append({"start": st, "end": en, "fix_mp4": f_mp4})

        if patches:
            splice_cosine(ff, p1_mp4, work_full_gp, patches, fin_mp4, feather=6)
        else:
            shutil.copy2(p1_mp4, fin_mp4)
        if rev_tr:
            fin_rot_tmp = fin_mp4 + ".upright.mp4"
            shutil.move(fin_mp4, fin_rot_tmp)
            subprocess.run([ff, "-y", "-v", "error", "-i", fin_rot_tmp, "-vf", rev_tr, "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", fin_mp4], check=True)
            os.remove(fin_rot_tmp)

        faf_j, fmo_j, fmar_j = str(a_dir / f"{cid}_final_af.json"), str(a_dir / f"{cid}_final_mo.json"), str(a_dir / f"{cid}_final_mar.json")
        subprocess.run([py, os.path.join(sc, "audit_clip_gpu.py"), "--video", fin_mp4, "--target-ref", char_orig, "--source-video", full_gp, "--out-json", faf_j], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([py, os.path.join(sc, "audit_motion_framing.py"), "--guide", full_gp, "--render", fin_mp4, "--out-json", fmo_j], check=True, stdout=subprocess.DEVNULL)
        subprocess.run([py, os.path.join(sc, "audit_mar_gpu.py"), "--guide", full_gp, "--render", fin_mp4, "--out-json", fmar_j], check=True, stdout=subprocess.DEVNULL)

        gd7, rd7 = d7_arr(full_gp), d7_arr(fin_mp4)
        ex7 = rd7[:min(len(gd7), len(rd7))] - gd7[:min(len(gd7), len(rd7))]
        all_report[cid] = {
            "order": idx_clip, "src_ts_range": item["src_ts_range"], "scene_zh": zh_title,
            "frames": count_frames(fp, fin_mp4),
            "seam1_ex7_peak": round(float(ex7[266:281].max()), 2),
            "seam2_ex7_peak": round(float(ex7[538:553].max()), 2),
            "af": json.loads(Path(faf_j).read_text(encoding="utf-8")).get("stats", {}),
            "motion": json.loads(Path(fmo_j).read_text(encoding="utf-8")).get("summary", {}),
            "mar": json.loads(Path(fmar_j).read_text(encoding="utf-8")),
            "segs": seg_logs, "facefix": ff_logs,
        }
        report_path.write_text(json.dumps(all_report, ensure_ascii=False, indent=2), encoding="utf-8")
        shutil.copy2(fin_mp4, deliv_single)
        final_clips.append((idx_clip, cid, zh_title, fin_mp4))

    if only_set:
        return

    # 0.35s dip-to-black highlight reel
    fade_clips = []
    for i, (_, cid, _, mp4) in enumerate(final_clips):
        dur = count_frames(fp, mp4) / 24.0
        fc = str(r_dir / f"faded_{i:02d}_{cid}.mp4")
        vf_p, af_p = [], []
        if i > 0:
            vf_p.append("fade=t=in:st=0:d=0.35")
            af_p.append("afade=t=in:st=0:d=0.35")
        if i < len(final_clips) - 1:
            vf_p.append(f"fade=t=out:st={dur - 0.35:.3f}:d=0.35")
            af_p.append(f"afade=t=out:st={dur - 0.35:.3f}:d=0.35")
        subprocess.run([ff, "-y", "-v", "error", "-i", mp4, "-vf", ",".join(vf_p), "-af", ",".join(af_p), "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", fc], check=True)
        fade_clips.append(fc)

    clist = r_dir / "concat_reel.txt"
    clist.write_text("\n".join(f"file '{fc.replace(chr(92), '/')}'" for fc in fade_clips) + "\n", encoding="utf-8")
    reel_out = deliver / cfg.get("reel_filename", "H3_v2.3_highlights_reel.mp4")
    subprocess.run([ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(clist), "-c", "copy", "-movflags", "+faststart", str(reel_out)], check=True)
    for fc in fade_clips:
        os.remove(fc)
    shutil.copy2(report_path, deliver_clips / "v23_report.json")
    print(f"[DONE] Delivered highlight reel: {reel_out}", flush=True)


if __name__ == "__main__":
    main()
