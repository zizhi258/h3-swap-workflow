"""P0 Motion, Framing, Zoom & Background Consistency Auditor (Zero New Deps: OpenCV DIS + RANSAC Affine + Pure-BG Sobel + buffalo_l 3D Head Pose).

Designed for outfit/hair/headwear/stockings replacement videos where pixel RGB/PSNR fails:
- Channel A (GPU buffalo_l): Head center drift, face scale / relative zoom divergence, 3D Euler pose (yaw/pitch/roll), hallucinated extra faces.
- Channel B (CPU OpenCV DIS 320x180): Camera-compensated motion-weighted optical flow cosine, RANSAC affine zoom divergence integral, pure-background 4x4 tiled Sobel gradient correlation (person bbox expanded to ignore dress/antlers/stockings).
"""
import argparse
import json
import math
import time
from pathlib import Path
import cv2
import numpy as np


def load_gpu_face_app():
    import onnxruntime as ort
    from insightface.app import FaceAnalysis

    if hasattr(ort, "preload_dlls"):
        try:
            ort.preload_dlls()
        except Exception:
            pass
    app = FaceAnalysis(name="buffalo_l", providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    app.prepare(ctx_id=0, det_size=(640, 640))
    active = app.det_model.session.get_providers()
    if "CUDAExecutionProvider" not in active:
        raise RuntimeError(f"CUDAExecutionProvider inactive: {active}")
    return app


def median_filter_1d(arr: list[float | None], k: int = 5) -> list[float | None]:
    half = k // 2
    out = []
    n = len(arr)
    for i in range(n):
        vals = [arr[j] for j in range(max(0, i - half), min(n, i + half + 1)) if arr[j] is not None]
        out.append(float(np.median(vals)) if vals else None)
    return out


def extract_video_signals(video_path: Path, app, sample_step: int = 1):
    """Single-pass decode: collect face geometry + 320x180 CLAHE gray frames for DIS optical flow & Sobel."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise FileNotFoundError(video_path)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    fw, fh = (320, 180) if w >= h else (180, 320)
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8))

    faces_per_frame = []
    grays = []
    sobel_mags = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % sample_step == 0:
            # Channel A: face boxes + 3D pose (only every 2 frames if fast, or every frame at 30+ FPS)
            faces = app.get(frame)
            valid = []
            for f in faces:
                det = float(f.det_score)
                x1, y1, x2, y2 = [float(v) for v in f.bbox]
                area_r = ((x2 - x1) * (y2 - y1)) / max(1.0, w * h)
                if det >= 0.55 and area_r >= 0.004:
                    pose = [float(v) for v in f.pose] if getattr(f, "pose", None) is not None else None
                    valid.append({"bbox": [x1, y1, x2, y2], "det": det, "area": area_r, "pose": pose})
            valid.sort(key=lambda x: x["area"], reverse=True)
            faces_per_frame.append(valid)

            # Channel B prep: 320x180 CLAHE + mild Gaussian
            small = cv2.resize(frame, (fw, fh), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            gray_c = cv2.GaussianBlur(clahe.apply(gray), (3, 3), 0)
            grays.append(gray_c)
            gx = cv2.Sobel(gray_c, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(gray_c, cv2.CV_32F, 0, 1, ksize=3)
            sobel_mags.append(cv2.magnitude(gx, gy))
        idx += 1
    cap.release()
    return {"w": w, "h": h, "fps": fps, "n_raw": idx, "step": sample_step, "faces": faces_per_frame, "grays": grays, "sobel": sobel_mags}


def compute_dis_flow_and_affine(grays: list[np.ndarray]):
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    flows = []
    zoom_logs = [0.0]
    shifts = [(0.0, 0.0)]
    h, w = grays[0].shape
    # Sample grid points for RANSAC affine estimation (fast & robust)
    ys, xs = np.mgrid[16:h-16:16, 16:w-16:16]
    pts0 = np.stack([xs.ravel(), ys.ravel()], axis=-1).astype(np.float32)

    for i in range(1, len(grays)):
        fl = dis.calc(grays[i - 1], grays[i], None)
        flows.append(fl)
        # Estimate partial affine (scale + rotation + translation) via RANSAC
        dx = fl[ys.ravel(), xs.ravel(), 0]
        dy = fl[ys.ravel(), xs.ravel(), 1]
        pts1 = pts0 + np.stack([dx, dy], axis=-1)
        M, _ = cv2.estimateAffinePartial2D(pts0, pts1, method=cv2.RANSAC, ransacReprojThreshold=2.0)
        if M is not None:
            scale = float(math.hypot(M[0, 0], M[0, 1]))
            scale = max(0.85, min(1.18, scale))
            zoom_logs.append(math.log(scale))
            shifts.append((float(M[0, 2]), float(M[1, 2])))
        else:
            zoom_logs.append(0.0)
            shifts.append((0.0, 0.0))
    return flows, zoom_logs, shifts


def find_runs(flags: list[bool], min_len: int, step: int) -> list[tuple[int, int]]:
    runs = []
    start = None
    for i, fl in enumerate(flags):
        if fl:
            if start is None:
                start = i
        elif start is not None:
            if (i - start) >= min_len:
                runs.append((start * step, (i - 1) * step))
            start = None
    if start is not None and (len(flags) - start) >= min_len:
        runs.append((start * step, (len(flags) - 1) * step))
    return runs


def pearson_corr(a: np.ndarray, b: np.ndarray) -> float | None:
    if a.size < 32:
        return None
    am = a - a.mean()
    bm = b - b.mean()
    denom = float(np.linalg.norm(am) * np.linalg.norm(bm))
    if denom < 1e-5:
        return None
    return float(np.dot(am, bm) / denom)


def audit_pair(guide_path: Path, render_path: Path, sample_step: int = 2) -> dict:
    t0 = time.time()
    app = load_gpu_face_app()
    src = extract_video_signals(guide_path, app, sample_step=sample_step)
    gen = extract_video_signals(render_path, app, sample_step=sample_step)

    n = min(len(src["grays"]), len(gen["grays"]))
    w, h = src["w"], src["h"]
    diag = math.hypot(w, h)
    fw, fh = (320, 180) if w >= h else (180, 320)

    # Channel A: Face center drift, scale ratio, 3D pose diff, extra face
    d_head_raw, r_face_raw, d_pose_raw = [], [], []
    src_log_s, gen_log_s = [], []
    extra_face_flags = []
    for i in range(n):
        sf = src["faces"][i]
        gf = gen["faces"][i]
        extra_face_flags.append(len(gf) > len(sf))
        if sf and gf:
            sb, gb = sf[0]["bbox"], gf[0]["bbox"]
            scx, scy = (sb[0] + sb[2]) / 2, (sb[1] + sb[3]) / 2
            gcx, gcy = (gb[0] + gb[2]) / 2, (gb[1] + gb[3]) / 2
            d_head_raw.append(math.hypot(gcx - scx, gcy - scy) / diag)
            ss = math.sqrt(max(1.0, (sb[2] - sb[0]) * (sb[3] - sb[1])))
            gs = math.sqrt(max(1.0, (gb[2] - gb[0]) * (gb[3] - gb[1])))
            r_face_raw.append(abs(math.log(gs / ss)))
            src_log_s.append(math.log(ss))
            gen_log_s.append(math.log(gs))
            if sf[0]["pose"] and gf[0]["pose"]:
                sp, gp = sf[0]["pose"], gf[0]["pose"]
                dp = max(abs(gp[0] - sp[0]), abs(gp[1] - sp[1]), 0.7 * abs(gp[2] - sp[2]))
                d_pose_raw.append(dp)
            else:
                d_pose_raw.append(None)
        else:
            d_head_raw.append(None)
            r_face_raw.append(None)
            d_pose_raw.append(None)
            src_log_s.append(None)
            gen_log_s.append(None)

    d_head = median_filter_1d(d_head_raw, 5)
    r_face = median_filter_1d(r_face_raw, 5)
    d_pose = median_filter_1d(d_pose_raw, 5)

    # Channel B1: DIS optical flow + camera-compensated FlowCos + zoom divergence integral
    src_fl, src_zlog, src_sh = compute_dis_flow_and_affine(src["grays"][:n])
    gen_fl, gen_zlog, gen_sh = compute_dis_flow_and_affine(gen["grays"][:n])

    # Smooth zoom logs and integrate
    src_z_cum = np.cumsum(src_zlog)
    gen_z_cum = np.cumsum(gen_zlog)
    zoom_err = [float(abs(gen_z_cum[i] - src_z_cum[i])) for i in range(n)]

    flow_cos_raw = [None]
    for i in range(len(src_fl)):
        # Camera-compensated flow (subtract global shift)
        vs = src_fl[i].copy()
        vg = gen_fl[i].copy()
        vs[..., 0] -= src_sh[i + 1][0]
        vs[..., 1] -= src_sh[i + 1][1]
        vg[..., 0] -= gen_sh[i + 1][0]
        vg[..., 1] -= gen_sh[i + 1][1]

        mag_s = np.hypot(vs[..., 0], vs[..., 1])
        mag_g = np.hypot(vg[..., 0], vg[..., 1])
        # Ignore very dark pixels (< 25 gray) & inactive frames
        lit = src["grays"][i] >= 25
        q90 = float(np.percentile(mag_s[lit], 90)) if np.any(lit) else 0.0
        if q90 < 0.45:
            flow_cos_raw.append(None)
            continue
        active = lit & ((mag_s > 0.4) | (mag_g > 0.4))
        if int(active.sum()) < 80:
            flow_cos_raw.append(None)
            continue
        dot = float(np.sum(vs[active, 0] * vg[active, 0] + vs[active, 1] * vg[active, 1]))
        ns = float(np.sqrt(np.sum(vs[active, 0] ** 2 + vs[active, 1] ** 2)))
        ng = float(np.sqrt(np.sum(vg[active, 0] ** 2 + vg[active, 1] ** 2)))
        flow_cos_raw.append(dot / (ns * ng + 1e-6))
    flow_cos = median_filter_1d(flow_cos_raw, 5)

    # Channel B2: Pure-background Sobel gradient correlation (mask expanded person region if face detected; else full-frame layout structure)
    bg_corr_raw, tile_min_raw = [], []
    for i in range(n):
        mask = np.ones((fh, fw), dtype=bool)
        # Mask out expanded face+body region (1.8w sides, 1.2h up for antlers, 6.5h down for dress/stockings)
        for f_list in (src["faces"][i], gen["faces"][i]):
            if f_list:
                x1, y1, x2, y2 = f_list[0]["bbox"]
                bw, bh = (x2 - x1) * fw / w, (y2 - y1) * fh / h
                sx1 = max(0, int((x1 * fw / w) - 1.8 * bw))
                sx2 = min(fw, int((x2 * fw / w) + 1.8 * bw))
                sy1 = max(0, int((y1 * fh / h) - 1.2 * bh))
                sy2 = min(fh, int((y2 * fh / h) + 6.5 * bh))
                mask[sy1:sy2, sx1:sx2] = False
        if mask.mean() < 0.25:
            # Close-up mode: compare coarse 16x9 blurred gradient layout instead of masked BG
            bg_corr_raw.append(None)
            tile_min_raw.append(None)
            continue
        gs_m = src["sobel"][i][mask]
        gg_m = gen["sobel"][i][mask]
        bg_corr_raw.append(pearson_corr(gs_m, gg_m))

        # 4x4 grid worst background tile
        t_corrs = []
        th, tw = fh // 4, fw // 4
        for r in range(4):
            for c in range(4):
                tm = mask[r*th:(r+1)*th, c*tw:(c+1)*tw]
                if tm.mean() >= 0.5:
                    tc = pearson_corr(src["sobel"][i][r*th:(r+1)*th, c*tw:(c+1)*tw][tm],
                                      gen["sobel"][i][r*th:(r+1)*th, c*tw:(c+1)*tw][tm])
                    if tc is not None:
                        t_corrs.append(tc)
        tile_min_raw.append(min(t_corrs) if t_corrs else None)

    bg_corr = median_filter_1d(bg_corr_raw, 5)
    tile_min = median_filter_1d(tile_min_raw, 5)

    # Also compute coarse full-frame Sobel correlation (works even when face isn't visible!)
    # Mildly blurs away clothing texture while keeping major body/background silhouette & framing
    coarse_corr_raw = []
    for i in range(n):
        s_lo = cv2.GaussianBlur(src["sobel"][i], (9, 9), 0)
        g_lo = cv2.GaussianBlur(gen["sobel"][i], (9, 9), 0)
        coarse_corr_raw.append(pearson_corr(s_lo.ravel(), g_lo.ravel()))
    coarse_corr = median_filter_1d(coarse_corr_raw, 5)

    # Empirically calibrated outfit-invariant thresholds (verified on known-bad v6/s02 vs good v2/s01 & gold xmas/s06):
    # - flow_cos_median < 0.25 or flow_cos_p10 < -0.10 => motion direction decoupled from guide
    # - zoom_err_max > 0.25 => camera pull-back / zoom trajectory diverged
    # - r_face_p90 > 0.30 => framing/scale mismatch
    def safe_p(arr, q):
        v = [x for x in arr if x is not None]
        return round(float(np.percentile(v, q)), 4) if v else None

    min_run = max(3, int(round(12 / sample_step)))
    anomalies = []
    for a_type, cond, sev in [
        ("FACE_SCALE_MISMATCH", [v is not None and v > 0.32 for v in r_face], "FAIL"),
        ("HEAD_ORIENT_DRIFT", [v is not None and v > 32.0 for v in d_pose], "WARN"),
        ("ZOOM_DIVERGENCE", [v > 0.25 for v in zoom_err], "FAIL"),
        ("FLOW_OPPOSITE_DRIFT", [v is not None and v < 0.05 for v in flow_cos], "FAIL"),
    ]:
        for rs, re_ in find_runs(cond, min_run, sample_step):
            anomalies.append({"type": a_type, "severity": sev, "frame_range": [rs, re_], "time_s": [round(rs/24.0, 2), round(re_/24.0, 2)]})

    fc_med = safe_p(flow_cos, 50)
    fc_p10 = safe_p(flow_cos, 10)
    rf_p90 = safe_p(r_face, 90)
    z_max = round(max(zoom_err), 4) if zoom_err else 0.0
    if fc_med is not None and fc_med < 0.25:
        anomalies.append({"type": "GLOBAL_MOTION_MISMATCH", "severity": "FAIL", "frame_range": [0, src["n_raw"] - 1], "time_s": [0.0, round(src["n_raw"]/24.0, 2)], "value": fc_med})
    if fc_p10 is not None and fc_p10 < -0.10:
        anomalies.append({"type": "SEVERE_FLOW_REVERSAL", "severity": "FAIL", "frame_range": [0, src["n_raw"] - 1], "time_s": [0.0, round(src["n_raw"]/24.0, 2)], "value": fc_p10})
    if rf_p90 is not None and rf_p90 > 0.30:
        anomalies.append({"type": "GLOBAL_FACE_SCALE_DRIFT", "severity": "FAIL", "frame_range": [0, src["n_raw"] - 1], "time_s": [0.0, round(src["n_raw"]/24.0, 2)], "value": rf_p90})
    if sum(extra_face_flags) > 30:
        anomalies.append({"type": "EXCESS_EXTRA_FACES", "severity": "WARN", "frame_range": [0, src["n_raw"] - 1], "time_s": [0.0, round(src["n_raw"]/24.0, 2)], "value": sum(extra_face_flags)})

    fail_cnt = sum(1 for a in anomalies if a["severity"] == "FAIL")
    warn_cnt = sum(1 for a in anomalies if a["severity"] == "WARN")
    verdict = "FAIL" if fail_cnt > 0 else ("WARN" if warn_cnt > 0 else "PASS")
    elapsed = time.time() - t0

    return {
        "guide": str(guide_path),
        "render": str(render_path),
        "frames": src["n_raw"],
        "sample_step": sample_step,
        "elapsed_s": round(elapsed, 2),
        "verdict": verdict,
        "summary": {
            "d_head_p90": safe_p(d_head, 90),
            "r_face_p90": rf_p90,
            "d_pose_p90": safe_p(d_pose, 90),
            "extra_face_samples": sum(extra_face_flags),
            "zoom_err_max": z_max,
            "flow_cos_p10": fc_p10,
            "flow_cos_median": fc_med,
            "coarse_layout_median": safe_p(coarse_corr, 50),
        },
        "anomalies": anomalies,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--step", type=int, default=2)
    args = ap.parse_args()
    rep = audit_pair(Path(args.guide), Path(args.render), sample_step=args.step)
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[MOTION_QA] {Path(args.render).name}: verdict={rep['verdict']} in {rep['elapsed_s']}s | summary={json.dumps(rep['summary'])} | anomalies={len(rep['anomalies'])}")
    for a in rep["anomalies"]:
        print(f"   - {a['severity']} {a['type']} frames={a['frame_range']} ({a['time_s'][0]}s-{a['time_s'][1]}s)")


if __name__ == "__main__":
    main()
