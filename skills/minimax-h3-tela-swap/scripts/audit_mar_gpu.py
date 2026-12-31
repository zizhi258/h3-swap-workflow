"""GPU 106-point Mouth Dynamics (MAR) Auditor comparing guide vs rendered video."""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort
from insightface.app import FaceAnalysis


def mar_from_106(lmk):
    pts = lmk[52:72]
    w = float(pts[:, 0].max() - pts[:, 0].min())
    h = float(pts[:, 1].max() - pts[:, 1].min())
    return h / w if w > 1e-3 else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guide", required=True)
    ap.add_argument("--render", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--step", type=int, default=2)
    args = ap.parse_args()

    if hasattr(ort, "preload_dlls"):
        try:
            ort.preload_dlls()
        except Exception:
            pass
    app = FaceAnalysis(name="buffalo_l", providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    app.prepare(ctx_id=0, det_size=(640, 640))

    g_cap = cv2.VideoCapture(args.guide)
    r_cap = cv2.VideoCapture(args.render)
    gm, rm = [], []
    open_total, open_match = 0, 0
    idx = 0
    while True:
        o1, gf = g_cap.read()
        o2, rf = r_cap.read()
        if not o1 or not o2:
            break
        if idx % args.step == 0:
            gfs = [f for f in app.get(gf) if f.det_score >= 0.55]
            rfs = [f for f in app.get(rf) if f.det_score >= 0.55]
            if gfs and rfs:
                g0 = max(gfs, key=lambda f: (f.bbox[2]-f.bbox[0])*(f.bbox[3]-f.bbox[1]))
                r0 = max(rfs, key=lambda f: (f.bbox[2]-f.bbox[0])*(f.bbox[3]-f.bbox[1]))
                if getattr(g0, "landmark_2d_106", None) is not None and getattr(r0, "landmark_2d_106", None) is not None:
                    a, b = mar_from_106(g0.landmark_2d_106), mar_from_106(r0.landmark_2d_106)
                    gm.append(a)
                    rm.append(b)
                    if a >= 0.48:
                        open_total += 1
                        if b >= a * 0.85:
                            open_match += 1
        idx += 1
    g_cap.release()
    r_cap.release()

    if gm:
        ga, ra = np.array(gm), np.array(rm)
        corr = float(np.corrcoef(ga, ra)[0, 1]) if len(ga) > 3 and ga.std() > 1e-4 and ra.std() > 1e-4 else 0.0
        res = {
            "pairs": int(len(ga)),
            "guide_mar_mean": round(float(ga.mean()), 4),
            "guide_mar_max": round(float(ga.max()), 4),
            "render_mar_mean": round(float(ra.mean()), 4),
            "render_mar_max": round(float(ra.max()), 4),
            "std_ratio": round(float(ra.std() / max(1e-4, ga.std())), 3),
            "corr": round(corr, 3),
            "open_match": f"{open_match}/{open_total}",
        }
    else:
        res = {"pairs": 0}
    Path(args.out_json).write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"[MAR_QA] {Path(args.render).name}: {res}", flush=True)


if __name__ == "__main__":
    main()
