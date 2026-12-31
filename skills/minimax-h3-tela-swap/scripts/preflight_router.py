"""First-Pass-Right v3.0. Read-only streaming scan, global frame ranges [start,end)."""
import argparse
import json
import math
import re
from pathlib import Path

import cv2
import numpy as np

from audit_clip_gpu import build_target_emb, load_gpu_app, l2_norm

ROT = {"cw90": cv2.ROTATE_90_CLOCKWISE, "ccw90": cv2.ROTATE_90_COUNTERCLOCKWISE}


def inputs(paths):
    for path in paths:
        if path.is_dir():
            files = sorted(path.rglob("*.mp4"))
            # Prefer complete clips over previously sliced guides in the same folder.
            complete = {p.parent for p in files if "_full_" in p.stem}
            yield from inputs([p for p in files if p.parent not in complete or "_full_" in p.stem])
        elif path.suffix.lower() == ".json":
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            for item in data if isinstance(data, list) else data["clips"]:
                row = {"path": item} if isinstance(item, str) else item
                yield path.parent / row["path"], row
        else:
            yield path, {}


def read_frames(path):
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError(f"Cannot decode {path}")
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            yield i, frame
            i += 1
        if not i:
            raise ValueError(f"Empty clip {path}")
    finally:
        cap.release()


def sample(app, image, target):
    faces = [f for f in app.get(image) if f.det_score >= .55]
    if not faces:
        return {}
    face = max(faces, key=lambda f: np.prod(f.bbox[2:] - f.bbox[:2]))
    dx, dy = face.kps[1] - face.kps[0]
    roll = math.atan2(dy, dx)
    # Remove roll before measuring the height/width of the two eye contours and lips.
    c, s = math.cos(roll), math.sin(roll)
    points = face.landmark_2d_106 @ np.array([[c, -s], [s, c]])

    def aspect(pts):
        w, h = np.ptp(pts, axis=0)
        return float(h / max(w, .001))

    return dict(roll=math.degrees(roll), det=float(face.det_score), faces=len(faces),
                area=float(np.prod(face.bbox[2:] - face.bbox[:2])) * 100 / np.prod(image.shape[:2]),
                mar=aspect(points[52:72]), ear=(aspect(points[33:43]) + aspect(points[87:97])) / 2,
                similarity=float(target @ l2_norm(face.embedding)))


def scan(path, app, target, args):
    diffs, hist, native = [], [], {}
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    expected = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    for i, frame in read_frames(path):
        sm = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA)
        h = cv2.calcHist([cv2.cvtColor(sm, cv2.COLOR_BGR2HSV)], [0, 1, 2], None,
                         [12, 8, 8], [0, 180, 0, 256, 0, 256])
        diffs.append(float(cv2.absdiff(sm, prev).mean()) if i else 0.)
        hist.append(cv2.compareHist(h, last, cv2.HISTCMP_BHATTACHARYYA) if i else 0.)
        prev, last = sm, h
        if i % args.step == 0:
            native[i] = sample(app, frame, target)
    if expected and len(diffs) != expected:
        raise ValueError(f"{path}: decoded {len(diffs)} of {expected} frames")
    # Evaluate both signs even with plentiful detections if the eye vector is tilted.
    tests = {"none": native}
    rolls = [v["roll"] for v in native.values() if v]
    if len(rolls) < .75 * len(native) or (rolls and np.percentile(np.abs(rolls), 75) >= 45):
        tests.update({mode: {} for mode in ROT})
        for i, frame in read_frames(path):
            if i in native:
                for mode, code in ROT.items():
                    tests[mode][i] = sample(app, cv2.rotate(frame, code), target)

    def score(rows):
        valid = [v for v in rows.values() if v]
        value = sum(v["det"] * max(0., 1 - abs(v["roll"]) / 90) for v in valid) / len(rows)
        return dict(score=round(value, 4), detection_rate=round(len(valid) / len(rows), 4),
                    roll_deg=median(valid, "roll"))

    scores = {k: score(v) for k, v in tests.items()}
    mode = max(scores, key=lambda k: scores[k]["score"])
    if scores[mode]["score"] <= scores["none"]["score"] + .04:
        mode = "none"
    return fps, diffs, hist, mode, scores, tests[mode]


def detect_cuts(diffs, hist, args):
    cuts = []
    for i, (mad, bh) in enumerate(zip(diffs, hist)):
        if mad < args.mad and bh < args.hsv:
            continue
        local = np.median(diffs[max(i-10, 0):i] + diffs[i+1:i+11])
        strong = bh >= args.hsv or mad >= max(30, 2.8 * local)
        row = dict(frame=i, mad=round(mad, 2), bhatt=round(bh, 4),
                   confidence="high" if strong else "candidate")
        if cuts and i - cuts[-1]["frame"] <= 8:
            if (strong, mad) > (cuts[-1]["confidence"] == "high", cuts[-1]["mad"]):
                cuts[-1] = row
        else:
            cuts.append(row)
    return cuts


def median(rows, key):
    return round(float(np.median([v[key] for v in rows])), 4) if rows else None


def telemetry(samples, diffs, start, end, risk, args):
    rows = [v for i, v in samples.items() if start <= i < end]
    valid = [v for v in rows if v]
    area = median(valid, "area") or 0
    sim = median(valid, "similarity")
    motion = round(float(np.percentile(diffs[start+1:end] or [0], 90)), 3)
    closed = sum(v["ear"] < args.ear for v in valid)
    return dict(start_f=start, end_f=end, samples=len(rows), valid_samples=len(valid),
                zero_face=not valid, multi_face_samples=sum(v["faces"] > 1 for v in valid),
                med_area_pct=area, suggested_scale="wide" if area < 8 else "closeup",
                wide_shot=area < 8, roll_deg=median(valid, "roll"), ear=median(valid, "ear"),
                closed_eye_ratio=round(closed / len(valid), 3) if valid else None,
                mar=median(valid, "mar"), mar_max=round(max((v["mar"] for v in valid), default=0), 3),
                baseline_similarity=sim, same_ethnicity_risk=risk or (sim is not None and sim >= args.similarity),
                motion_mad_p90=motion, motion_level="high" if motion >= 11 else "medium" if motion >= 6 else "low")


def windows(start, end):
    while True:
        yield start, min(start + 107, end)
        if start + 107 >= end:
            break
        start += 85


def sheets(path, clip, out):
    mode, cid = clip["rotate_mode"], clip["cid"]
    size = (640, 360) if mode == "none" else (360, 640)
    labels = {int((w["start_f"] + w["end_f"]) / 2): f"{s['seg']} W{n}"
              for s in clip["segments"] for n, w in enumerate(s["windows"], 1)}
    selected = set(np.linspace(0, len(labels)-1, min(16, len(labels)), dtype=int))
    keep = {f for j, f in enumerate(sorted(labels)) if j in selected}
    tiles = []
    for i, frame in read_frames(path):
        if i in keep:
            if mode in ROT:
                frame = cv2.rotate(frame, ROT[mode])
            tile = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
            cv2.rectangle(tile, (0, 0), (size[0], 26), (20, 20, 20), -1)
            cv2.putText(tile, f"{cid} {labels[i]}  f{i}", (5, 20), 0, .55, (190, 255, 210), 1, cv2.LINE_AA)
            tiles.append(tile)
    files = []
    for k in range(0, len(tiles), 8):
        batch = tiles[k:k+8]
        if len(batch) % 2:
            batch.append(np.zeros_like(batch[0]))
        grid = np.vstack([np.hstack(batch[i:i+2]) for i in range(0, len(batch), 2)])
        f = out / f"{cid}_hd_{1+k//8}.jpg"
        cv2.imencode(".jpg", grid)[1].tofile(str(f))
        files.append(str(f))
    return files


def route(path, item, app, target, args):
    cid = item.get("cid", re.sub(r"_full_\d+f$", "", path.stem))
    if not re.fullmatch(r"[\w-]+", cid):
        raise ValueError(f"Use a simple cid in job JSON for {path}")
    fps, diffs, hist, mode, scores, samples = scan(path, app, target, args)
    n = len(diffs)
    cuts = detect_cuts(diffs, hist, args)

    def stats(a, b):
        return telemetry(samples, diffs, a, b, args.same_ethnicity_risk or item.get("same_ethnicity_risk", False), args)

    clip = stats(0, n)
    if n < 73 or args.segment_frames < 73 or abs(fps - 24) > .01 or item.get("skip") or 0 < clip["valid_samples"] < .08 * clip["samples"]:
        bucket = "high_risk_skip"
    elif clip["zero_face"]:
        bucket = "headless"
    elif mode != "none":
        bucket = "rotated_lying"
    elif cuts or clip["motion_level"] == "high":
        bucket = "high_motion_or_cut"
    elif clip["closed_eye_ratio"] >= .25 or clip["same_ethnicity_risk"]:
        bucket = "live_expr_closed_eyes"
    else:
        bucket = "standard"
    segments = []
    for st in range(0, n, args.segment_frames - args.overlap):
        en = min(n, st + args.segment_frames)
        seg = stats(st, en)
        near = any(st-24 <= c["frame"] <= st+args.overlap+24 for c in cuts)
        mid = [c["frame"] for c in cuts if st < c["frame"] < en]
        live = seg["same_ethnicity_risk"] or (seg["closed_eye_ratio"] or 0) >= .25
        mp = .40 if mid or seg["motion_level"] == "high" or seg["zero_face"] else .30 if live or mode in ROT else .36
        seg.update(seg=f"s{len(segments)+1}", rotate_mode=mode, guide_mp=mp,
                   join_prev="none" if not st else "hard" if near or args.overlap != 5 else "extend5",
                   mid_cuts=mid, outfit_mode="prompt_065mp" if seg["zero_face"] else "visual_045mp",
                   windows=[stats(a, b) for a, b in windows(st, en)])
        segments.append(seg)
        if en == n:
            break
    clip.update(cid=cid, path=str(path.resolve()), frames=n, fps=fps, risk_bucket=bucket,
                rotate_mode=mode, orientation_tests=scores, cuts=cuts, segments=segments)
    if args.build_sheets:
        clip["sheets"] = sheets(path, clip, args.out_dir)
    return clip


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", nargs="*", type=Path)
    p.add_argument("--job", type=Path)
    p.add_argument("--clips", nargs="+", type=Path, default=[])
    p.add_argument("--target-ref", required=True, type=Path)
    p.add_argument("--out-dir", "--out", required=True, type=Path)
    p.add_argument("--segment-frames", type=int, default=277)
    p.add_argument("--overlap", type=int, default=5)
    p.add_argument("--step", type=int, default=8)
    p.add_argument("--mad", type=float, default=22)
    p.add_argument("--hsv", type=float, default=.38)
    p.add_argument("--ear", type=float, default=.19)
    p.add_argument("--similarity", type=float, default=.30)
    p.add_argument("--same-ethnicity-risk", action="store_true")
    p.add_argument("--build-sheets", action="store_true")
    args = p.parse_args()
    if not 0 <= args.overlap < args.segment_frames or args.step < 1:
        p.error("Require 0 <= overlap < segment length and positive sampling step")
    jobs = list(inputs(args.inputs + args.clips + ([args.job] if args.job else [])))
    if not jobs:
        p.error("Supply MP4s, a directory or --job JSON")
    args.out_dir = args.out_dir.resolve()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    app = load_gpu_app()
    target = build_target_emb(app, args.target_ref)
    clips = []
    for path, item in jobs:
        cid = item.get("cid", re.sub(r"_full_\d+f$", "", path.stem))
        if any(c["cid"].casefold() == cid.casefold() for c in clips):
            p.error(f"Duplicate cid {cid}")
        clip = route(path, item, app, target, args)
        clips.append(clip)
        print(clip["cid"], clip["risk_bucket"], clip["rotate_mode"], clip["cuts"], clip["orientation_tests"], flush=True)
    data = dict(version="3.0", target_ref=str(args.target_ref.resolve()), segment_frames=args.segment_frames,
                overlap=args.overlap, clips=clips)
    (args.out_dir / "preflight_manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
