"""Phase 1 Grounding & Slicing for selected highlight candidates (821f = 3x277f, 5f overlap)."""
import argparse
import json
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from insightface.app import FaceAnalysis

SEG_RANGES = [("s1", 0, 277), ("s2", 272, 549), ("s3", 544, 821)]
WIN_RANGES = [(0, 107), (85, 192), (170, 277)]


def count_frames(ffprobe: str, path: str) -> int:
    out = subprocess.check_output([
        ffprobe, "-v", "error", "-select_streams", "v:0", "-count_frames",
        "-show_entries", "stream=nb_read_frames", "-of", "default=nokey=1:noprint_wrappers=1", path
    ], text=True).strip()
    return int(out)


def mar_from_106(lmk) -> float:
    pts = lmk[52:72]
    w = float(pts[:, 0].max() - pts[:, 0].min())
    h = float(pts[:, 1].max() - pts[:, 1].min())
    return h / w if w > 1e-3 else 0.0


def extract_821f(ffmpeg: str, ffprobe: str, src: str, t_start: float, out_mp4: Path):
    if out_mp4.exists() and out_mp4.stat().st_size > 100000 and count_frames(ffprobe, str(out_mp4)) == 821:
        return
    pre = max(0.0, t_start - 1.5)
    off = t_start - pre
    dur = 821.0 / 24.0
    vf = f"fps=24,scale=1312:736:flags=lanczos,trim=start={off:.6f},setpts=PTS-STARTPTS,trim=start_frame=0:end_frame=821,setpts=PTS-STARTPTS"
    af = f"atrim=start={off:.6f}:duration={dur:.6f},asetpts=PTS-STARTPTS"
    subprocess.run([
        ffmpeg, "-y", "-v", "error",
        "-ss", f"{pre:.3f}", "-t", f"{off + dur + 2.5:.3f}", "-i", src,
        "-vf", vf, "-af", af,
        "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", str(out_mp4),
    ], check=True)
    assert count_frames(ffprobe, str(out_mp4)) == 821


def slice_exact(ffmpeg: str, ffprobe: str, src_mp4: Path, dst_mp4: Path, st: int, en: int):
    if dst_mp4.exists() and dst_mp4.stat().st_size > 50000 and count_frames(ffprobe, str(dst_mp4)) == (en - st):
        return
    t0, t1 = st / 24.0, en / 24.0
    subprocess.run([
        ffmpeg, "-y", "-v", "error", "-i", str(src_mp4),
        "-vf", f"trim=start_frame={st}:end_frame={en},setpts=PTS-STARTPTS",
        "-af", f"atrim=start={t0:.6f}:end={t1:.6f},asetpts=PTS-STARTPTS",
        "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", str(dst_mp4),
    ], check=True)


def make_hd_tile(frame: np.ndarray, label: str) -> np.ndarray:
    im = cv2.resize(frame, (640, 360), interpolation=cv2.INTER_AREA)
    cv2.rectangle(im, (0, 0), (640, 30), (15, 18, 24), -1)
    cv2.putText(im, label, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (110, 255, 175), 2, cv2.LINE_AA)
    return im


def main():
    ap = argparse.ArgumentParser(description="Slice 821f (3x277f) highlights + GPU face/MAR grounding + 640x360 HD sheets")
    ap.add_argument("--config", required=True, help="Path to config.json")
    ap.add_argument("--ids", nargs="+", required=True, help="Selected candidate IDs from scan (e.g. C02 C07 C08)")
    ap.add_argument("--scan-json", help="Override path to candidates_top.json")
    args = ap.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    ff, fp, src = cfg["ffmpeg_exe"], cfg["ffprobe_exe"], cfg["source_video"]
    work = Path(cfg["work_dir"])
    scan_path = Path(args.scan_json) if args.scan_json else (work / "scan" / "candidates_top.json")
    by_id = {c["id"]: c for c in json.loads(scan_path.read_text(encoding="utf-8"))["candidates"]}

    guides_dir = work / "guides"
    sheets_dir = work / "grounding"
    guides_dir.mkdir(parents=True, exist_ok=True)
    sheets_dir.mkdir(parents=True, exist_ok=True)

    if hasattr(ort, "preload_dlls"):
        try:
            ort.preload_dlls()
        except Exception:
            pass
    app = FaceAnalysis(name="buffalo_l", providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    app.prepare(ctx_id=0, det_size=(640, 640))

    manifest = []
    t0 = time.time()

    for cid in args.ids:
        cand = by_id[cid]
        c_dir = guides_dir / cid
        c_dir.mkdir(parents=True, exist_ok=True)
        full_mp4 = c_dir / f"{cid}_full_821f.mp4"
        print(f"[PREP] {cid} ({cand['ts_range']}) extracting 821f @ 24fps...", flush=True)
        extract_821f(ff, fp, src, cand["t_start"], full_mp4)
        for sname, st, en in SEG_RANGES:
            slice_exact(ff, fp, full_mp4, c_dir / f"{cid}_{sname}.mp4", st, en)

        cap = cv2.VideoCapture(str(full_mp4))
        frames = []
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(fr)
        cap.release()

        cuts, prev_h = [], None
        for idx in range(0, len(frames), 2):
            sm = cv2.resize(frames[idx], (160, 90), interpolation=cv2.INTER_AREA)
            h = cv2.calcHist([sm], [0, 1, 2], None, [8, 8, 8], [0, 256, 0, 256, 0, 256]).flatten()
            h = h / (h.sum() + 1e-6)
            if prev_h is not None:
                d = float(cv2.compareHist(prev_h.astype(np.float32), h.astype(np.float32), cv2.HISTCMP_BHATTACHARYYA))
                if d > 0.38:
                    cuts.append({"frame": idx, "sec": round(idx / 24.0, 2), "bhatt": round(d, 3)})
            prev_h = h

        fstats = {}
        for idx in range(0, len(frames), 4):
            faces = [f for f in app.get(frames[idx]) if float(f.det_score) >= 0.55]
            fem = [f for f in faces if getattr(f, "gender", -1) == 0]
            pool = fem if fem else faces
            if pool:
                bf = max(pool, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
                x1, y1, x2, y2 = [float(v) for v in bf.bbox]
                fstats[idx] = {
                    "n_faces": len(faces),
                    "area": round((max(1.0, x2 - x1) * max(1.0, y2 - y1)) / (1312.0 * 736.0) * 100.0, 2),
                    "mar": round(mar_from_106(bf.landmark_2d_106), 3) if getattr(bf, "landmark_2d_106", None) is not None else 0.0,
                    "yaw": round(float(bf.pose[1]), 1) if getattr(bf, "pose", None) is not None else 0.0,
                }
            else:
                fstats[idx] = {"n_faces": 0}

        segs_info = []
        for sname, st, en in SEG_RANGES:
            wins_info = []
            for wi, (ws, we) in enumerate(WIN_RANGES, 1):
                samples = [(idx, fstats[idx]) for idx in range(st + ws, st + we) if idx in fstats]
                valid = [(idx, d) for idx, d in samples if d["n_faces"] > 0]
                if valid:
                    f_secs = [round((idx - st) / 24.0, 2) for idx, _ in valid]
                    wins_info.append({
                        "win": wi, "local_sec": [round(ws / 24.0, 2), round(we / 24.0, 2)],
                        "valid_samples": f"{len(valid)}/{len(samples)}",
                        "face_sec_range": [f_secs[0], f_secs[-1]],
                        "med_area_pct": round(float(np.median([d["area"] for _, d in valid])), 2),
                        "mar_mean": round(float(np.mean([d["mar"] for _, d in valid])), 3),
                        "mar_max": round(float(np.max([d["mar"] for _, d in valid])), 3),
                    })
                else:
                    wins_info.append({"win": wi, "local_sec": [round(ws / 24.0, 2), round(we / 24.0, 2)], "valid_samples": f"0/{len(samples)}", "med_area_pct": 0.0})
            join_prev = "none" if sname == "s1" else ("hard" if any(abs(c["frame"] - st) <= 12 for c in cuts) else "extend5")
            areas = [w["med_area_pct"] for w in wins_info if w["med_area_pct"] > 0]
            med_a = round(float(np.median(areas)), 2) if areas else 0.0
            segs_info.append({
                "seg": sname, "start_f": st, "end_f": en, "join_prev": join_prev,
                "zero_face": len(areas) == 0, "med_area_pct": med_a,
                "suggested_scale": "closeup" if med_a >= 8.0 else "wide", "windows": wins_info,
            })

        # 2 HD contact sheets (width=1280px, 640x360/tile)
        ta = [make_hd_tile(frames[st + (ws + we) // 2], f"{cid} {sn} W{wi} ({ws/24:.1f}-{we/24:.1f}s)") for sn, st, en in SEG_RANGES[:2] for wi, (ws, we) in enumerate(WIN_RANGES, 1)]
        sa_p = sheets_dir / f"{cid}_hd_A_s1_s2.jpg"
        cv2.imwrite(str(sa_p), np.vstack([np.hstack(ta[0:2]), np.hstack(ta[2:4]), np.hstack(ta[4:6])]), [int(cv2.IMWRITE_JPEG_QUALITY), 90])

        sn, st, en = SEG_RANGES[2]
        tb = [make_hd_tile(frames[st + (ws + we) // 2], f"{cid} {sn} W{wi} ({ws/24:.1f}-{we/24:.1f}s)") for wi, (ws, we) in enumerate(WIN_RANGES, 1)]
        tb.append(make_hd_tile(frames[800], f"{cid} s3 END (33.3s)"))
        sb_p = sheets_dir / f"{cid}_hd_B_s3.jpg"
        cv2.imwrite(str(sb_p), np.vstack([np.hstack(tb[0:2]), np.hstack(tb[2:4])]), [int(cv2.IMWRITE_JPEG_QUALITY), 90])

        g_obj = {"cid": cid, "src_ts_range": cand["ts_range"], "src_t_start": cand["t_start"], "frames": 821, "hard_cuts_detected": cuts, "sheet_A": str(sa_p), "sheet_B": str(sb_p), "segments": segs_info}
        (sheets_dir / f"{cid}_grounding.json").write_text(json.dumps(g_obj, indent=2, ensure_ascii=False), encoding="utf-8")
        manifest.append(g_obj)

    (work / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE] Prepared {len(manifest)} clips in {time.time()-t0:.1f}s -> {work / 'manifest.json'}", flush=True)


if __name__ == "__main__":
    main()
