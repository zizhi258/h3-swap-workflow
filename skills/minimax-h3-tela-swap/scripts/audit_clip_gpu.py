"""Standalone serial GPU ArcFace auditor for one video clip (exits cleanly to release 100% VRAM)."""
import argparse
import json
import statistics
import time
from pathlib import Path
import cv2
import numpy as np


def l2_norm(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-8 else v


def load_gpu_app():
    import onnxruntime as ort
    from insightface.app import FaceAnalysis

    if hasattr(ort, "preload_dlls"):
        try:
            ort.preload_dlls()
        except Exception:
            pass
    avail = ort.get_available_providers()
    if "CUDAExecutionProvider" not in avail:
        raise RuntimeError(f"CUDAExecutionProvider missing: {avail}")
    app = FaceAnalysis(name="buffalo_l", providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    app.prepare(ctx_id=0, det_size=(640, 640))
    active = app.det_model.session.get_providers()
    if "CUDAExecutionProvider" not in active:
        raise RuntimeError(f"InsightFace fell back to CPU: {active}")
    return app


def get_largest_face(app, bgr):
    faces = app.get(bgr)
    if not faces:
        return None
    return max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))


def build_target_emb(app, img_path: Path) -> np.ndarray:
    img = cv2.imread(str(img_path))
    if img is None:
        raise FileNotFoundError(img_path)
    face = get_largest_face(app, img)
    if face is None:
        raise RuntimeError(f"No face detected in target ref: {img_path}")
    return l2_norm(face.embedding.astype(np.float32))


def build_source_gallery(app, video_path: Path, max_samples: int = 24) -> np.ndarray | None:
    cap = cv2.VideoCapture(str(video_path))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    idxs = set(np.linspace(0, n - 1, num=min(max_samples, n), dtype=int))
    strong, fallback = [], []
    i = 0
    while cap.grab():
        if i in idxs:
            ok, frame = cap.retrieve()
            if not ok:
                raise RuntimeError(f"Unreadable frame {i}: {video_path}")
            face = get_largest_face(app, frame)
            if face is not None:
                emb = l2_norm(face.embedding.astype(np.float32))
                fallback.append(emb)
                if face.det_score >= 0.55:
                    strong.append(emb)
        i += 1
    cap.release()
    if not i:
        raise RuntimeError(f"Empty source video: {video_path}")
    embs = strong or fallback
    return np.stack(embs, axis=0) if embs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--target-ref", required=True)
    ap.add_argument("--source-video", default=None)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--min-det", type=float, default=0.45)
    ap.add_argument("--multi-face", action="store_true", help="Select by target similarity and record other boxes")
    args = ap.parse_args()

    t0 = time.time()
    app = load_gpu_app()
    t_emb = build_target_emb(app, Path(args.target_ref))
    s_gal = build_source_gallery(app, Path(args.source_video)) if args.source_video else None

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise FileNotFoundError(args.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    frame_records = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        candidates = [f for f in app.get(frame) if f.det_score >= args.min_det]
        if args.multi_face:
            candidates.sort(key=lambda f: float(t_emb @ l2_norm(f.embedding)), reverse=True)
        else:
            candidates.sort(key=lambda f: float(np.prod(f.bbox[2:] - f.bbox[:2])), reverse=True)
        face = candidates[0] if candidates else None
        if face is not None and float(face.det_score) >= args.min_det:
            emb = l2_norm(face.embedding.astype(np.float32))
            s_t = float(np.dot(t_emb, emb))
            if s_gal is not None:
                sims = s_gal @ emb
                top_k = np.sort(sims)[-min(3, len(sims)):]
                s_s = float(np.mean(top_k))
                delta = s_t - s_s
            else:
                s_s = None
                delta = None
            bbox = [round(float(v), 2) for v in face.bbox]
            kps = [[round(float(x), 2), round(float(y), 2)] for x, y in face.kps] if getattr(face, "kps", None) is not None else None
            frame_records.append({
                "frame": idx,
                "det": round(float(face.det_score), 4),
                "bbox": bbox,
                "exclude": [f.bbox.tolist() for f in candidates[1:]],
                "ambiguous": len(candidates) > 1 and s_t - float(t_emb @ l2_norm(candidates[1].embedding)) < .08,
                "kps": kps,
                "s_target": round(s_t, 4),
                "s_source": round(s_s, 4) if s_s is not None else None,
                "delta": round(delta, 4) if delta is not None else None,
            })
        else:
            frame_records.append({
                "frame": idx,
                "det": round(float(face.det_score), 4) if face is not None else 0.0,
                "bbox": None,
                "kps": None,
                "s_target": None,
                "s_source": None,
                "delta": None,
            })
        idx += 1
    cap.release()

    st_vals = [r["s_target"] for r in frame_records if r["s_target"] is not None]
    ss_vals = [r["s_source"] for r in frame_records if r["s_source"] is not None]
    dl_vals = [r["delta"] for r in frame_records if r["delta"] is not None]
    elapsed = time.time() - t0

    report = {
        "video": args.video,
        "width": w,
        "height": h,
        "fps": round(fps, 3),
        "total_frames": idx,
        "valid_faces": len(st_vals),
        "elapsed_s": round(elapsed, 2),
        "audit_fps": round(idx / max(0.01, elapsed), 2),
        "stats": {
            "s_target_mean": round(statistics.mean(st_vals), 4) if st_vals else None,
            "s_target_median": round(statistics.median(st_vals), 4) if st_vals else None,
            "s_target_min": round(min(st_vals), 4) if st_vals else None,
            "s_target_max": round(max(st_vals), 4) if st_vals else None,
            "s_source_mean": round(statistics.mean(ss_vals), 4) if ss_vals else None,
            "delta_mean": round(statistics.mean(dl_vals), 4) if dl_vals else None,
            "below_038_count": sum(1 for v in st_vals if v < 0.38),
        },
        "frames": frame_records,
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[AUDIT] {Path(args.video).name}: {idx}f ({len(st_vals)} faces) in {elapsed:.1f}s ({report['audit_fps']} FPS) | s_target mean={report['stats']['s_target_mean']} min={report['stats']['s_target_min']} below0.38={report['stats']['below_038_count']}", flush=True)


if __name__ == "__main__":
    main()
