"""Phase 0.5 Full-Movie GPU Highlight Scanner (MiniMax-H3 SOP v2.3).

Streams 0.5 FPS 640x360 frames via NVDEC ffmpeg -> GPU InsightFace buffalo_l,
clusters the lead subject identity, scores 36s continuous windows for face-swap quality,
selects Top-K diverse chronological candidates, and renders 640x360/tile HD preview sheets.
"""
import argparse
import json
import math
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from insightface.app import FaceAnalysis


def fmt_ts(sec: float) -> str:
    sec = max(0, int(round(sec)))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def mar_from_106(lmk) -> float:
    pts = lmk[52:72]
    w = float(pts[:, 0].max() - pts[:, 0].min())
    h = float(pts[:, 1].max() - pts[:, 1].min())
    return h / w if w > 1e-3 else 0.0


def skin_ratio_bgr(img: np.ndarray) -> float:
    ycrcb = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb)
    mask = (
        (ycrcb[:, :, 0] > 45)
        & (ycrcb[:, :, 1] >= 133) & (ycrcb[:, :, 1] <= 173)
        & (ycrcb[:, :, 2] >= 77) & (ycrcb[:, :, 2] <= 127)
    )
    return float(mask.mean())


def probe_duration(ffprobe: str, src: str) -> float:
    out = subprocess.check_output(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", src],
        text=True,
    ).strip()
    return float(out)


def extract_frame_640x360(ffmpeg: str, src: str, t_sec: float) -> np.ndarray:
    cmd = [
        ffmpeg, "-v", "error",
        "-ss", f"{t_sec:.2f}",
        "-i", src,
        "-frames:v", "1",
        "-vf", "scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2",
        "-pix_fmt", "bgr24",
        "-f", "rawvideo", "-",
    ]
    raw = subprocess.check_output(cmd)
    if len(raw) != 640 * 360 * 3:
        return np.zeros((360, 640, 3), dtype=np.uint8)
    return np.frombuffer(raw, dtype=np.uint8).reshape((360, 640, 3)).copy()


def main():
    ap = argparse.ArgumentParser(description="NVDEC + GPU Highlight Scanner for MiniMax-H3")
    ap.add_argument("--config", help="Path to config.json")
    ap.add_argument("--src", help="Source video path (overrides config.source_video)")
    ap.add_argument("--out-dir", help="Output scan directory (default: <work_dir>/scan)")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--ffprobe", default="ffprobe")
    ap.add_argument("--fps", type=float, default=0.5)
    ap.add_argument("--win-sec", type=float, default=36.0)
    ap.add_argument("--top-k", type=int, default=20)
    ap.add_argument("--min-gap-sec", type=float, default=100.0)
    ap.add_argument("--reuse-cache", action="store_true")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8")) if args.config else {}
    src = args.src or cfg.get("source_video")
    ffmpeg = cfg.get("ffmpeg_exe", args.ffmpeg) if args.ffmpeg == "ffmpeg" else args.ffmpeg
    ffprobe = cfg.get("ffprobe_exe", args.ffprobe) if args.ffprobe == "ffprobe" else args.ffprobe
    out_dir = Path(args.out_dir or (Path(cfg["work_dir"]) / "scan"))
    assert src, "Provide --src or config.source_video"

    out_dir.mkdir(parents=True, exist_ok=True)
    cache_path = out_dir / "scan_timeline.json"
    duration = probe_duration(ffprobe, src)
    print(f"[SCAN] src={src} duration={duration:.1f}s ({fmt_ts(duration)})", flush=True)

    if args.reuse_cache and cache_path.exists():
        records = json.loads(cache_path.read_text(encoding="utf-8"))["records"]
        print(f"[SCAN] Loaded {len(records)} cached samples", flush=True)
    else:
        if hasattr(ort, "preload_dlls"):
            try:
                ort.preload_dlls()
            except Exception:
                pass
        app = FaceAnalysis(name="buffalo_l", providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
        app.prepare(ctx_id=0, det_size=(640, 640))

        w, h = 640, 360
        frame_bytes = w * h * 3
        cmd = [
            ffmpeg, "-v", "error", "-hwaccel", "cuda", "-i", src,
            "-vf", f"fps={args.fps},scale={w}:{h}",
            "-pix_fmt", "bgr24", "-f", "rawvideo", "-",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=frame_bytes * 8)

        records, all_fem_embs = [], []
        prev_gray = prev_hist = None
        idx, t0 = 0, time.time()
        expected = int(duration * args.fps)

        while True:
            raw = proc.stdout.read(frame_bytes)
            if len(raw) < frame_bytes:
                break
            img = np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 3))
            t_sec = idx / args.fps

            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            hist = cv2.calcHist([img], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256]).flatten()
            hist = hist / (hist.sum() + 1e-6)
            motion = float(np.abs(gray.astype(np.float32) - prev_gray.astype(np.float32)).mean()) if prev_gray is not None else 0.0
            hdiff = float(cv2.compareHist(prev_hist.astype(np.float32), hist.astype(np.float32), cv2.HISTCMP_BHATTACHARYYA)) if prev_hist is not None else 0.0
            prev_gray, prev_hist = gray, hist

            faces = [f for f in app.get(img) if float(f.det_score) >= 0.50]
            face_infos = []
            for f in faces:
                x1, y1, x2, y2 = [float(v) for v in f.bbox]
                area_pct = (max(1.0, x2 - x1) * max(1.0, y2 - y1)) / (w * h) * 100.0
                crop = gray[max(0, int(y1)):min(h, int(y2)), max(0, int(x1)):min(w, int(x2))]
                sharp = float(cv2.Laplacian(crop, cv2.CV_64F).var()) if crop.size > 64 else 0.0
                pose = [float(v) for v in f.pose] if getattr(f, "pose", None) is not None else [0.0, 0.0, 0.0]
                mar = mar_from_106(f.landmark_2d_106) if getattr(f, "landmark_2d_106", None) is not None else 0.0
                gender = int(f.gender) if getattr(f, "gender", None) is not None else -1
                emb = f.normed_embedding
                if gender == 0 and float(f.det_score) >= 0.68 and area_pct >= 1.2 and emb is not None:
                    all_fem_embs.append(emb.astype(np.float32))
                face_infos.append({
                    "det": round(float(f.det_score), 3), "area": round(area_pct, 2), "gender": gender,
                    "pitch": round(pose[0], 1), "yaw": round(pose[1], 1), "roll": round(pose[2], 1),
                    "sharp": round(sharp, 1), "mar": round(mar, 3),
                    "emb": emb.astype(np.float32) if emb is not None else None,
                })

            records.append({
                "idx": idx, "t": round(t_sec, 2), "luma": round(float(gray.mean()), 1),
                "skin": round(skin_ratio_bgr(img), 3), "motion": round(motion, 2),
                "hdiff": round(hdiff, 3), "faces_raw": face_infos,
            })
            idx += 1
            if idx % 300 == 0:
                dt = time.time() - t0
                print(f"[SCAN] {idx}/{expected} t={fmt_ts(t_sec)} elapsed={dt:.1f}s ({idx/max(dt,0.1):.1f} fps)", flush=True)

        proc.wait()
        lead_emb = None
        if len(all_fem_embs) >= 10:
            mat = np.stack(all_fem_embs, axis=0)
            sub = mat[::max(1, len(mat) // 800)]
            best_i = int(np.argmax(((sub @ sub.T) > 0.45).sum(axis=1)))
            inliers = mat[(mat @ sub[best_i]) > 0.40]
            if len(inliers) >= 5:
                lead_emb = inliers.mean(axis=0)
                lead_emb /= (np.linalg.norm(lead_emb) + 1e-8)
                inliers2 = mat[(mat @ lead_emb) > 0.42]
                if len(inliers2) >= 5:
                    lead_emb = inliers2.mean(axis=0)
                    lead_emb /= (np.linalg.norm(lead_emb) + 1e-8)

        for rec in records:
            best, best_key = None, -1.0
            for fi in rec["faces_raw"]:
                sim = float(np.dot(fi["emb"], lead_emb)) if (lead_emb is not None and fi["emb"] is not None) else (0.5 if fi["gender"] == 0 else 0.0)
                if sim >= 0.30 or (lead_emb is None and fi["gender"] == 0):
                    key = fi["area"] * fi["det"] * (0.5 + max(0.0, sim))
                    if key > best_key:
                        best_key = key
                        best = {k: fi[k] for k in ("det", "area", "pitch", "yaw", "roll", "sharp", "mar")}
                        best["sim"] = round(sim, 3)
            rec["n_faces"] = len(rec["faces_raw"])
            rec["lead"] = best
            del rec["faces_raw"]

        cache_path.write_text(json.dumps({"src": src, "duration": duration, "fps": args.fps, "records": records}, indent=2), encoding="utf-8")

    win_n = max(6, int(round(args.win_sec * args.fps)))
    n = len(records)
    start_min_idx = int(30 * args.fps)
    end_max_idx = max(start_min_idx + win_n, n - int(60 * args.fps))

    windows = []
    for i in range(start_min_idx, end_max_idx - win_n + 1):
        chunk = records[i : i + win_n]
        leads = [r["lead"] for r in chunk if r["lead"] is not None]
        cov = len(leads) / win_n
        if cov < 0.55:
            continue
        med_area = float(np.median([f["area"] for f in leads]))
        if med_area < 1.2:
            continue
        area_s = 1.0 if 2.5 <= med_area <= 16.0 else (max(0.0, (med_area - 0.8) / 1.7) if med_area < 2.5 else max(0.35, 1.0 - (med_area - 16.0) / 35.0))
        frontal_s = float(np.mean([max(0.0, 1.0 - abs(f["yaw"]) / 55.0) * max(0.0, 1.0 - abs(f["pitch"]) / 45.0) for f in leads]))
        sharp_s = float(min(1.0, np.median([f["sharp"] for f in leads]) / 220.0))
        mars = [f["mar"] for f in leads]
        expr_s = min(1.0, float(np.std(mars)) / 0.14) * 0.6 + min(1.0, max(0.0, float(np.mean(mars)) - 0.25) / 0.35) * 0.4
        cuts = sum(1 for r in chunk[1:] if r["hdiff"] > 0.32)
        stab_s = max(0.0, 1.0 - cuts * 0.18)
        luma_mean = float(np.mean([r["luma"] for r in chunk]))
        luma_s = 1.0 if luma_mean >= 55.0 else max(0.2, luma_mean / 55.0)
        skin_mean = float(np.mean([r["skin"] for r in chunk]))
        motion_med = float(np.median([r["motion"] for r in chunk]))
        mot_s = min(1.0, motion_med / 12.0) if motion_med <= 28.0 else max(0.4, 1.0 - (motion_med - 28.0) / 35.0)
        skin_s = min(1.0, max(0.0, (skin_mean - 0.12) / 0.35))

        score = (0.24 * cov + 0.18 * area_s + 0.18 * frontal_s + 0.11 * sharp_s + 0.10 * stab_s + 0.08 * skin_s + 0.06 * expr_s + 0.05 * mot_s) * luma_s
        if cov >= 0.80 and skin_mean >= 0.24 and cuts <= 2:
            score += 0.05

        windows.append({
            "t_start": chunk[0]["t"], "t_end": round(chunk[0]["t"] + args.win_sec, 2),
            "score": round(float(score), 4), "cov": round(cov, 3), "med_area": round(med_area, 2),
            "frontal": round(frontal_s, 3), "mean_yaw": round(float(np.mean([abs(f["yaw"]) for f in leads])), 1),
            "med_sharp": round(float(np.median([f["sharp"] for f in leads])), 1),
            "skin": round(skin_mean, 3), "cuts": int(cuts),
        })

    selected = []
    for b in range(int(math.ceil(duration / 600.0))):
        bwins = sorted([w for w in windows if b * 600.0 <= w["t_start"] < (b + 1) * 600.0], key=lambda x: x["score"], reverse=True)
        for cand in bwins:
            if all(abs(cand["t_start"] - s["t_start"]) >= args.min_gap_sec for s in selected):
                selected.append(cand)
                break
    for cand in sorted(windows, key=lambda x: x["score"], reverse=True):
        if len(selected) >= args.top_k:
            break
        if all(abs(cand["t_start"] - s["t_start"]) >= args.min_gap_sec for s in selected):
            selected.append(cand)

    selected.sort(key=lambda x: x["t_start"])
    for k, c in enumerate(selected, 1):
        c["id"] = f"C{k:02d}"
        c["ts_range"] = f"{fmt_ts(c['t_start'])}-{fmt_ts(c['t_end'])}"

    sheet_paths = []
    for s_idx in range(0, len(selected), 5):
        batch = selected[s_idx : s_idx + 5]
        rows = []
        for c in batch:
            ts_list = (c["t_start"] + 5.0, c["t_start"] + args.win_sec * 0.5, c["t_end"] - 5.0)
            tiles = [extract_frame_640x360(ffmpeg, src, t) for t in ts_list]
            for tile, tt in zip(tiles, ts_list):
                cv2.rectangle(tile, (0, 326), (175, 360), (0, 0, 0), -1)
                cv2.putText(tile, fmt_ts(tt), (8, 350), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (255, 255, 255), 2, cv2.LINE_AA)
            bar = np.full((38, 1920, 3), (22, 24, 30), dtype=np.uint8)
            hdr = f"{c['id']} | {c['ts_range']} | Score {c['score']:.3f} | FaceCov {int(c['cov']*100)}% Area {c['med_area']:.1f}% Yaw {c['mean_yaw']:.0f}deg Sharp {c['med_sharp']:.0f} Cuts {c['cuts']}"
            cv2.putText(bar, hdr, (14, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (120, 255, 160), 2, cv2.LINE_AA)
            rows.append(np.vstack([bar, np.hstack(tiles)]))
        sp = out_dir / f"candidates_sheet_{(s_idx // 5) + 1:02d}_{batch[0]['id']}_{batch[-1]['id']}.jpg"
        cv2.imwrite(str(sp), np.vstack(rows), [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        sheet_paths.append(str(sp))

    out_json = out_dir / "candidates_top.json"
    out_json.write_text(json.dumps({"src": src, "duration_sec": round(duration, 2), "candidates": selected, "sheets": sheet_paths}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE] Saved {len(selected)} candidates to {out_json}", flush=True)


if __name__ == "__main__":
    main()
