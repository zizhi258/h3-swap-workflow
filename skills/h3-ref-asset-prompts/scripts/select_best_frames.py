#!/usr/bin/env python3
"""
Select optimal candidate reference frames from a video for H3 Character / Outfit
asset generation via ComfyUI Krea2 QuadView.

- Defaults to CPUExecutionProvider for InsightFace (0 MB GPU VRAM) so it can
  run safely even while local ComfyUI holds Krea2 models in VRAM.
- Handles Windows Unicode / Chinese file paths cleanly via subprocess + np.fromfile.
- Generates 1280px-wide HD candidate contact sheets (exact 640x360 per cell)
  matching the DSH HD visual inspection redline, plus full-resolution Top-K PNGs.
"""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np


DEFAULT_FFMPEG_DIR = Path(r"C:\project\tela-windows-x86_64-0.5.20--50系cu134\bin")


def find_bin(name: str) -> str:
    cand = DEFAULT_FFMPEG_DIR / f"{name}.exe"
    if cand.exists():
        return str(cand)
    found = shutil.which(name)
    if found:
        return found
    raise FileNotFoundError(f"Cannot find {name} in {DEFAULT_FFMPEG_DIR} or PATH")


def imread_unicode(path: Path):
    data = np.fromfile(str(path), dtype=np.uint8)
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def imwrite_unicode(path: Path, img, params=None) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    ext = path.suffix.lower() or ".png"
    ok, buf = cv2.imencode(ext, img, params or [])
    if not ok:
        return False
    buf.tofile(str(path))
    return True


def probe_video(ffprobe_bin: str, video_path: Path) -> dict:
    cmd = [
        ffprobe_bin,
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,nb_frames,duration",
        "-show_entries", "format=duration",
        "-of", "json",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
    info = json.loads(res.stdout)
    streams = info.get("streams") or []
    if not streams:
        raise RuntimeError(f"No video stream found in {video_path}")
    st = streams[0]
    width = int(st["width"])
    height = int(st["height"])
    num, den = (st.get("r_frame_rate") or "24/1").split("/")
    fps = float(num) / max(float(den), 1e-6)
    dur_str = st.get("duration") or info.get("format", {}).get("duration") or "0"
    duration = float(dur_str) if dur_str != "N/A" else 0.0
    nb_frames = st.get("nb_frames")
    if duration <= 0 and nb_frames and str(nb_frames).isdigit():
        duration = int(nb_frames) / max(fps, 1e-6)
    return {
        "width": width,
        "height": height,
        "fps": fps,
        "duration": duration,
        "nb_frames": int(nb_frames) if (nb_frames and str(nb_frames).isdigit()) else int(round(duration * fps)),
    }


def extract_sample_frames(ffmpeg_bin: str, video_path: Path, tmp_dir: Path, duration: float, sample_fps: float, max_samples: int):
    margin = min(0.35, duration * 0.03) if duration > 3.0 else 0.0
    eff_dur = max(0.2, duration - 2.0 * margin)
    if sample_fps <= 0:
        sample_fps = min(2.0, max(0.2, max_samples / max(eff_dur, 1.0)))
    elif eff_dur * sample_fps > max_samples:
        sample_fps = max(0.15, max_samples / eff_dur)

    vf = f"fps={sample_fps:.6f},scale='min(960,iw)':-2:flags=area"
    pattern = str(tmp_dir / "f_%05d.jpg")
    cmd = [ffmpeg_bin, "-v", "error", "-y"]
    if margin > 0:
        cmd += ["-ss", f"{margin:.3f}", "-t", f"{eff_dur:.3f}"]
    cmd += ["-i", str(video_path), "-vf", vf, "-q:v", "2", pattern]
    subprocess.run(cmd, check=True)

    files = sorted(tmp_dir.glob("f_*.jpg"))
    # Timestamp of 1-indexed frame k in ffmpeg fps filter starts around margin + (k-0.5)/sample_fps
    entries = []
    for idx, fpath in enumerate(files):
        t = min(max(0.0, margin + (idx + 0.5) / sample_fps), max(0.0, duration - 0.05))
        entries.append((idx, t, fpath))
    return entries, sample_fps


def extract_fullres_frame(ffmpeg_bin: str, video_path: Path, timestamp: float, out_png: Path):
    out_png.parent.mkdir(parents=True, exist_ok=True)
    # Fast seek slightly before timestamp, then accurate seek to avoid keyframe jump
    fast_ss = max(0.0, timestamp - 1.5)
    fine_ss = timestamp - fast_ss
    cmd = [
        ffmpeg_bin, "-v", "error", "-y",
        "-ss", f"{fast_ss:.3f}",
        "-i", str(video_path),
        "-ss", f"{fine_ss:.3f}",
        "-frames:v", "1",
        "-pix_fmt", "rgb24",
        str(out_png),
    ]
    subprocess.run(cmd, check=True)
    if not out_png.exists() or out_png.stat().st_size == 0:
        # Fallback: single slow accurate seek
        cmd2 = [
            ffmpeg_bin, "-v", "error", "-y",
            "-i", str(video_path),
            "-ss", f"{timestamp:.3f}",
            "-frames:v", "1",
            "-pix_fmt", "rgb24",
            str(out_png),
        ]
        subprocess.run(cmd2, check=True)


def calc_laplacian_sharpness(gray_img, target_w: int) -> float:
    h, w = gray_img.shape[:2]
    if h < 8 or w < 8:
        return 0.0
    scale = target_w / float(max(w, 1))
    resized = cv2.resize(gray_img, (max(8, int(round(w * scale))), max(8, int(round(h * scale)))), interpolation=cv2.INTER_AREA)
    lap = cv2.Laplacian(resized, cv2.CV_64F)
    return float(lap.var())


def calc_gradient_energy(gray_img, target_w: int = 480) -> float:
    h, w = gray_img.shape[:2]
    if h < 8 or w < 8:
        return 0.0
    scale = target_w / float(max(w, 1))
    resized = cv2.resize(gray_img, (max(8, int(round(w * scale))), max(8, int(round(h * scale)))), interpolation=cv2.INTER_AREA)
    gx = cv2.Sobel(resized, cv2.CV_64F, 1, 0, ksize=3)
    gy = cv2.Sobel(resized, cv2.CV_64F, 0, 1, ksize=3)
    mag = np.sqrt(gx * gx + gy * gy)
    return float(np.mean(mag))


def calc_hsv_hist(img_bgr):
    hsv = cv2.cvtColor(cv2.resize(img_bgr, (160, 90), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [24, 16], [0, 180, 0, 256])
    cv2.normalize(hist, hist)
    return hist


def exposure_health(gray_img) -> float:
    mean_val = float(np.mean(gray_img))
    std_val = float(np.std(gray_img))
    if mean_val < 20.0 or mean_val > 245.0 or std_val < 12.0:
        return 0.05
    bright_pen = 1.0
    if mean_val < 50.0:
        bright_pen = max(0.25, (mean_val - 20.0) / 30.0)
    elif mean_val > 220.0:
        bright_pen = max(0.25, (245.0 - mean_val) / 25.0)
    contrast_pen = min(1.0, std_val / 32.0)
    return float(bright_pen * (0.4 + 0.6 * contrast_pen))


def make_hd_contact_sheet(items: list, out_path: Path, prefix: str, cols: int = 2, cell_w: int = 640, cell_h: int = 360):
    if not items:
        return
    rows = int(math.ceil(len(items) / float(cols)))
    canvas = np.full((rows * cell_h, cols * cell_w, 3), 24, dtype=np.uint8)
    for idx, it in enumerate(items):
        img = imread_unicode(Path(it["image_path"]))
        if img is None:
            continue
        r = idx // cols
        c = idx % cols
        ih, iw = img.shape[:2]
        scale = min(cell_w / float(iw), cell_h / float(ih))
        nw = max(1, int(round(iw * scale)))
        nh = max(1, int(round(ih * scale)))
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
        x0 = c * cell_w + (cell_w - nw) // 2
        y0 = r * cell_h + (cell_h - nh) // 2
        canvas[y0:y0 + nh, x0:x0 + nw] = resized

        # Draw crisp top-left label banner
        label = it["label"]
        bx0 = c * cell_w + 6
        by0 = r * cell_h + 6
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.58, 2)
        cv2.rectangle(canvas, (bx0 - 4, by0 - 2), (bx0 + tw + 8, by0 + th + 10), (15, 15, 15), -1)
        cv2.putText(canvas, label, (bx0 + 2, by0 + th + 3), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (255, 255, 255), 2, cv2.LINE_AA)

        # Draw cell divider border
        cv2.rectangle(canvas, (c * cell_w, r * cell_h), ((c + 1) * cell_w - 1, (r + 1) * cell_h - 1), (64, 64, 64), 1)

    imwrite_unicode(out_path, canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 92])


def select_diverse_topk(scored: list, score_key: str, top_k: int, min_gap_sec: float, hist_thresh: float = 0.965):
    valid = [x for x in scored if x.get(score_key, 0.0) > 0.0]
    valid.sort(key=lambda x: x[score_key], reverse=True)
    if not valid:
        return []

    selected = []
    # Pass 1: enforce both temporal gap and visual histogram diversity
    for cand in valid:
        if len(selected) >= top_k:
            break
        if any(abs(cand["time_sec"] - s["time_sec"]) < min_gap_sec for s in selected):
            continue
        if any(cv2.compareHist(cand["_hist"], s["_hist"], cv2.HISTCMP_CORREL) > hist_thresh for s in selected):
            continue
        selected.append(cand)

    # Pass 2: relax histogram diversity, keep half temporal gap
    if len(selected) < top_k:
        for cand in valid:
            if len(selected) >= top_k:
                break
            if cand in selected:
                continue
            if any(abs(cand["time_sec"] - s["time_sec"]) < min_gap_sec * 0.5 for s in selected):
                continue
            selected.append(cand)

    # Pass 3: fill remaining from top scores
    if len(selected) < top_k:
        for cand in valid:
            if len(selected) >= top_k:
                break
            if cand not in selected:
                selected.append(cand)

    return selected


def init_face_app(device: str):
    from insightface.app import FaceAnalysis

    if device == "cuda":
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        ctx_id = 0
    else:
        providers = ["CPUExecutionProvider"]
        ctx_id = -1

    app = FaceAnalysis(
        name="buffalo_l",
        allowed_modules=["detection", "landmark_3d_68"],
        providers=providers,
    )
    app.prepare(ctx_id=ctx_id, det_size=(640, 640), det_thresh=0.45)
    return app


def main():
    parser = argparse.ArgumentParser(description="Extract and score Top-K candidate reference frames from video.")
    parser.add_argument("--video", required=True, help="Input video path (supports Unicode/Chinese paths).")
    parser.add_argument("--out-dir", required=True, help="Output directory for candidate frames, HD sheet, and JSON report.")
    parser.add_argument("--mode", choices=["character", "outfit", "both"], default="both", help="Selection mode.")
    parser.add_argument("--top-k", type=int, default=4, help="Number of candidate frames per mode (4 => 2x2 1280x720 HD sheet).")
    parser.add_argument("--sample-fps", type=float, default=0.0, help="Sampling FPS (0 = auto adapt to ~160 frames).")
    parser.add_argument("--max-samples", type=int, default=180, help="Max sampled frames across the video.")
    parser.add_argument("--min-gap-sec", type=float, default=1.5, help="Minimum seconds between selected candidate frames.")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu", help="InsightFace device (default cpu: 0 VRAM conflict with ComfyUI).")
    args = parser.parse_args()

    t0 = time.time()
    video_path = Path(args.video)
    if not video_path.exists():
        print(f"ERROR: Video not found: {video_path}", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_bin = find_bin("ffmpeg")
    ffprobe_bin = find_bin("ffprobe")
    meta = probe_video(ffprobe_bin, video_path)

    tmp_dir = Path(tempfile.mkdtemp(prefix="h3_scan_"))
    try:
        entries, eff_fps = extract_sample_frames(
            ffmpeg_bin, video_path, tmp_dir, meta["duration"], args.sample_fps, args.max_samples
        )
        if not entries:
            raise RuntimeError("No frames extracted from video.")

        app = init_face_app(args.device)

        records = []
        for idx, t_sec, fpath in entries:
            img = imread_unicode(fpath)
            if img is None:
                continue
            H, W = img.shape[:2]
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            exp_full = exposure_health(gray)
            hist = calc_hsv_hist(img)

            # Central 80% region for outfit/body sharpness
            cx0, cx1 = int(W * 0.10), int(W * 0.90)
            cy0, cy1 = int(H * 0.08), int(H * 0.94)
            center_gray = gray[cy0:cy1, cx0:cx1]
            body_lap = calc_laplacian_sharpness(center_gray, target_w=480)
            body_grad = calc_gradient_energy(center_gray, target_w=480)
            hsv_center = cv2.cvtColor(img[cy0:cy1, cx0:cx1], cv2.COLOR_BGR2HSV)
            color_std = float(np.std(hsv_center[:, :, 1])) / 64.0

            faces = app.get(img)
            best_face = None
            if faces:
                # Choose largest high-confidence face
                best_face = max(
                    faces,
                    key=lambda f: float(f.det_score) * max(1.0, (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1])),
                )

            rec = {
                "sample_idx": idx,
                "time_sec": round(t_sec, 3),
                "num_faces": len(faces),
                "exposure_full": round(exp_full, 4),
                "body_lap": round(body_lap, 2),
                "body_grad": round(body_grad, 2),
                "color_detail": round(min(1.0, color_std), 4),
                "has_face": best_face is not None,
                "_hist": hist,
            }

            if best_face is not None:
                x1, y1, x2, y2 = [float(v) for v in best_face.bbox]
                det = float(best_face.det_score)
                pose = getattr(best_face, "pose", None)
                if pose is not None and len(pose) >= 3:
                    pitch, yaw, roll = float(pose[0]), float(pose[1]), float(pose[2])
                else:
                    pitch, yaw, roll = 0.0, 0.0, 0.0

                fx1 = max(0, int(round(x1)))
                fy1 = max(0, int(round(y1)))
                fx2 = min(W, int(round(x2)))
                fy2 = min(H, int(round(y2)))
                face_gray = gray[fy1:fy2, fx1:fx2]
                face_lap = calc_laplacian_sharpness(face_gray, target_w=160) if face_gray.size > 0 else 0.0
                face_exp = exposure_health(face_gray) if face_gray.size > 0 else 0.05

                fh_ratio = (y2 - y1) / float(max(H, 1))
                fw_ratio = (x2 - x1) / float(max(W, 1))
                top_margin = y1 / float(max(H, 1))
                side_margin = min(x1 / float(max(W, 1)), (W - x2) / float(max(W, 1)))
                bottom_room = (H - y2) / float(max(H, 1))

                rec.update({
                    "det_score": round(det, 4),
                    "pitch": round(pitch, 2),
                    "yaw": round(yaw, 2),
                    "roll": round(roll, 2),
                    "face_h_ratio": round(fh_ratio, 4),
                    "face_w_ratio": round(fw_ratio, 4),
                    "top_margin": round(top_margin, 4),
                    "side_margin": round(side_margin, 4),
                    "bottom_room": round(bottom_room, 4),
                    "face_lap": round(face_lap, 2),
                    "face_exp": round(face_exp, 4),
                })

            records.append(rec)

        # Compute video-relative sharpness percentiles for scale-adaptive normalization
        face_laps = sorted([r["face_lap"] for r in records if r.get("has_face") and r.get("det_score", 0) >= 0.55])
        body_laps = sorted([r["body_lap"] for r in records])

        def pct_rank(val, sorted_arr):
            if not sorted_arr:
                return 0.0
            lo, hi = 0, len(sorted_arr)
            while lo < hi:
                mid = (lo + hi) // 2
                if sorted_arr[mid] < val:
                    lo = mid + 1
                else:
                    hi = mid
            return lo / float(max(len(sorted_arr), 1))

        for r in records:
            # --- Character Score ---
            if r["has_face"] and r["det_score"] >= 0.55 and r["face_h_ratio"] >= 0.08:
                frontal = math.exp(-((abs(r["yaw"]) / 22.0) ** 2 + (abs(r["pitch"]) / 20.0) ** 2 + (abs(r["roll"]) / 26.0) ** 2))
                fh = r["face_h_ratio"]
                if 0.22 <= fh <= 0.52:
                    size_s = 1.0
                elif fh < 0.22:
                    size_s = max(0.15, fh / 0.22)
                else:
                    size_s = max(0.35, 1.0 - (fh - 0.52) / 0.45)

                headroom = min(1.0, max(0.15, r["top_margin"] / 0.09))
                side_ok = min(1.0, max(0.25, r["side_margin"] / 0.05))
                margin_s = 0.65 * headroom + 0.35 * side_ok

                abs_sharp = min(1.0, r["face_lap"] / 280.0)
                rel_sharp = pct_rank(r["face_lap"], face_laps)
                sharp_s = 0.55 * abs_sharp + 0.45 * rel_sharp

                single_bonus = 1.0 if r["num_faces"] == 1 else 0.90
                char_score = (
                    single_bonus
                    * r["det_score"]
                    * r["face_exp"]
                    * (0.40 * frontal + 0.28 * sharp_s + 0.18 * size_s + 0.14 * margin_s)
                )
                r["char_score"] = round(float(char_score), 5)
            else:
                r["char_score"] = 0.0

            # --- Outfit Score ---
            abs_bsharp = min(1.0, r["body_lap"] / 260.0) * 0.6 + min(1.0, r["body_grad"] / 38.0) * 0.4
            rel_bsharp = pct_rank(r["body_lap"], body_laps)
            bsharp_s = 0.55 * abs_bsharp + 0.45 * rel_bsharp

            if r["has_face"] and r["det_score"] >= 0.50:
                fh = r["face_h_ratio"]
                br = r["bottom_room"]
                if fh <= 0.22 and br >= 0.45:
                    framing_s = 1.0
                elif fh <= 0.30 and br >= 0.35:
                    framing_s = 0.85
                elif fh <= 0.40 and br >= 0.25:
                    framing_s = 0.62
                else:
                    framing_s = 0.22
                # Mild preference for body clearly visible (front/3/4)
                yaw_bonus = 0.92 + 0.08 * math.exp(-((abs(r["yaw"]) / 45.0) ** 2))
                framing_s *= yaw_bonus
            else:
                # Non-face frames (back view / headless full body / torso close-up):
                # Keep as valid outfit candidates if sharp & detailed
                framing_s = 0.72 if r["body_grad"] >= 14.0 else 0.40

            outfit_score = r["exposure_full"] * (0.45 * bsharp_s + 0.43 * framing_s + 0.12 * r["color_detail"])
            r["outfit_score"] = round(float(outfit_score), 5)

        report = {
            "video": str(video_path),
            "video_meta": meta,
            "sample_fps": round(eff_fps, 4),
            "sampled_frames": len(records),
            "device": args.device,
            "elapsed_sec": 0.0,
            "modes": {},
        }

        modes_to_run = ["character", "outfit"] if args.mode == "both" else [args.mode]
        for m in modes_to_run:
            score_key = "char_score" if m == "character" else "outfit_score"
            chosen = select_diverse_topk(records, score_key, args.top_k, args.min_gap_sec)
            sheet_items = []
            exported = []
            for rank, cand in enumerate(chosen, start=1):
                png_path = out_dir / f"{m}_top{rank}.png"
                extract_fullres_frame(ffmpeg_bin, video_path, cand["time_sec"], png_path)
                if m == "character":
                    label = f"C{rank} | {cand['time_sec']:.1f}s | yaw={cand.get('yaw', 0):.0f} | det={cand.get('det_score', 0):.2f} | sh={cand.get('face_lap', 0):.0f}"
                else:
                    fh_str = f"fh={cand['face_h_ratio']:.2f}" if cand.get("has_face") else "noface/body"
                    label = f"O{rank} | {cand['time_sec']:.1f}s | {fh_str} | sh={cand.get('body_lap', 0):.0f}"

                clean_cand = {k: v for k, v in cand.items() if not k.startswith("_")}
                clean_cand["rank"] = rank
                clean_cand["image_path"] = str(png_path)
                clean_cand["label"] = label
                exported.append(clean_cand)
                sheet_items.append({"image_path": str(png_path), "label": label})

            sheet_path = out_dir / f"{m}_candidates_hd.jpg"
            if sheet_items:
                make_hd_contact_sheet(sheet_items, sheet_path, prefix=m, cols=2, cell_w=640, cell_h=360)

            report["modes"][m] = {
                "count": len(exported),
                "sheet_hd_path": str(sheet_path) if sheet_items else None,
                "recommended_top1": str(exported[0]["image_path"]) if exported else None,
                "candidates": exported,
            }

        report["elapsed_sec"] = round(time.time() - t0, 2)
        report_path = out_dir / "selection_report.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

        print(json.dumps({
            "status": "OK",
            "report_path": str(report_path),
            "elapsed_sec": report["elapsed_sec"],
            "sampled_frames": report["sampled_frames"],
            "modes": {
                m: {
                    "count": d["count"],
                    "sheet_hd_path": d["sheet_hd_path"],
                    "recommended_top1": d["recommended_top1"],
                }
                for m, d in report["modes"].items()
            },
        }, ensure_ascii=False, indent=2))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
