#!/usr/bin/env python3
"""
Automate local ComfyUI Krea2 QuadView asset generation + post-processing
(3-view crop & front+back horizontal stitching) for MiniMax-H3 (tela).

Subcommands:
  check         Verify ComfyUI API reachability, required Krea2 nodes/models, and GPU safety.
  generate      Upload reference image, inject prompt/size/seed into krea2_quadview_api.json,
                queue on local ComfyUI, wait for completion, and save output PNG.
  refine-chest  Lossless local chest skin/realism refinement (C2 DifferentialDiffusion preset:
                FinePorn_V7 + AsianAdultNSFW + Verite_realism + seedra_skin_krea2, d=0.55).
                Leaves face, hair, and outfit 100% pixel-identical.
  crop-3view    Split a 1536x1024 3-view character sheet into face_closeup / front / side PNGs.
  stitch-h      Trim outer white padding on 2-3 single-shot mannequin PNGs and stitch horizontally.
  free-vram     Ask ComfyUI to unload models & free VRAM (call before launching tela.exe).
"""

import argparse
import hashlib
import json
import mimetypes
import os
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_WORKFLOW = SCRIPT_DIR.parent / "workflows" / "krea2_quadview_api.json"
DEFAULT_CHEST_WORKFLOW = SCRIPT_DIR.parent / "workflows" / "krea2_chest_refine_api.json"
DEFAULT_URL = "http://127.0.0.1:8188"
DEFAULT_CHEST_PROMPT = (
    "r3alsk1n, raw candid photograph of a young adult East Asian woman's natural firm perky full bare breasts, "
    "youthful naturally uplifted rounded breast shape with firm supple upper slope and perky high-set contour, "
    "authentic matte real human skin texture with fine pores, subtle skin tone variation and faint delicate veining, "
    "realistic soft pale-pink areolas with natural organic edges and small soft pink forward-pointing nipples, "
    "gentle clean under-breast crease, natural soft diffused daylight matching the surrounding pale skin on her shoulders and neck, "
    "realistic unretouched photography"
)
REQUIRED_NODES = [
    "UNETLoader",
    "LoraLoaderModelOnly",
    "CLIPLoader",
    "VAELoader",
    "LoadImage",
    "ImageResizeKJv2",
    "VAEEncode",
    "Krea2EditModelPatch",
    "Krea2EditGroundedEncode",
    "EmptySD3LatentImage",
    "KSampler",
    "VAEDecode",
    "SaveImage",
]


def http_json(method: str, url: str, payload=None, timeout: int = 15):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_bytes(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def is_tela_running() -> bool:
    if os.name != "nt":
        return False
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq tela.exe"],
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
        return "tela.exe" in out.lower()
    except Exception:
        return False


def upload_image(base_url: str, image_path: Path) -> str:
    raw = image_path.read_bytes()
    sha = hashlib.sha1(raw).hexdigest()[:10]
    ext = image_path.suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        ext = ".png"
    safe_name = f"h3ref_{sha}{ext}"
    mime = mimetypes.guess_type(safe_name)[0] or "image/png"

    boundary = f"----H3ComfyBoundary{uuid.uuid4().hex}"
    parts = []
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{safe_name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    )
    body = parts[0].encode("utf-8") + raw + b"\r\n"
    body += (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="overwrite"\r\n\r\n'
        f"true\r\n"
        f"--{boundary}--\r\n"
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    name = res.get("name")
    subfolder = res.get("subfolder") or ""
    if not name:
        raise RuntimeError(f"Unexpected upload response: {res}")
    return f"{subfolder}/{name}" if subfolder else name


def sanitize_prefix(prefix: str) -> str:
    # Avoid colons / illegal Windows path chars in SaveImage filename_prefix
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", prefix.strip())
    return cleaned or "krea2_h3_asset"


def cmd_check(args):
    base_url = args.url.rstrip("/")
    tela_up = is_tela_running()
    try:
        stats = http_json("GET", f"{base_url}/system_stats", timeout=5)
    except Exception as e:
        print(json.dumps({
            "status": "COMFYUI_UNREACHABLE",
            "url": base_url,
            "error": str(e),
            "tela_running": tela_up,
            "hint": r"请先启动本地 ComfyUI（C:\project\ComfyUI-aki-v3.2\绘世启动器.exe），确认 http://127.0.0.1:8188 可访问后再重试。",
        }, ensure_ascii=False, indent=2))
        sys.exit(2)

    wf = json.loads(Path(args.workflow).read_text(encoding="utf-8"))
    missing_nodes = []
    missing_models = []
    for node_type in REQUIRED_NODES:
        try:
            info = http_json("GET", f"{base_url}/object_info/{urllib.parse.quote(node_type)}", timeout=8)
            if node_type not in info:
                missing_nodes.append(node_type)
                continue
            req_in = info[node_type].get("input", {}).get("required", {})
            if node_type == "UNETLoader":
                need = wf["25"]["inputs"]["unet_name"]
                avail = req_in.get("unet_name", [[]])[0]
                if need not in avail:
                    missing_models.append(f"UNET:{need}")
            elif node_type == "LoraLoaderModelOnly":
                need = wf["16"]["inputs"]["lora_name"]
                avail = req_in.get("lora_name", [[]])[0]
                if need not in avail:
                    missing_models.append(f"LORA:{need}")
            elif node_type == "CLIPLoader":
                need = wf["21"]["inputs"]["clip_name"]
                avail = req_in.get("clip_name", [[]])[0]
                if need not in avail:
                    missing_models.append(f"CLIP:{need}")
            elif node_type == "VAELoader":
                need = wf["9"]["inputs"]["vae_name"]
                avail = req_in.get("vae_name", [[]])[0]
                if need not in avail:
                    missing_models.append(f"VAE:{need}")
        except Exception:
            missing_nodes.append(node_type)

    ok = (not missing_nodes) and (not missing_models)
    result = {
        "status": "OK" if ok else "INCOMPLETE",
        "url": base_url,
        "comfyui_version": stats.get("system", {}).get("comfyui_version"),
        "devices": [
            {
                "name": d.get("name"),
                "vram_total_gb": round(d.get("vram_total", 0) / (1024 ** 3), 2),
                "vram_free_gb": round(d.get("vram_free", 0) / (1024 ** 3), 2),
            }
            for d in stats.get("devices", [])
        ],
        "tela_running": tela_up,
        "missing_nodes": missing_nodes,
        "missing_models": missing_models,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if ok else 3)


def cmd_free_vram(args):
    base_url = args.url.rstrip("/")
    req = urllib.request.Request(
        f"{base_url}/free",
        data=json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        code = resp.status
    print(json.dumps({"status": "OK", "http_status": code, "action": "unload_models+free_memory"}, ensure_ascii=False))


def cmd_generate(args):
    base_url = args.url.rstrip("/")
    img_path = Path(args.image)
    if not img_path.exists():
        print(f"ERROR: Reference image not found: {img_path}", file=sys.stderr)
        sys.exit(1)

    if args.prompt_file:
        prompt_text = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    elif args.prompt:
        prompt_text = args.prompt.strip()
    else:
        print("ERROR: Must specify either --prompt-file or --prompt", file=sys.stderr)
        sys.exit(1)

    if not prompt_text:
        print("ERROR: Prompt text is empty.", file=sys.stderr)
        sys.exit(1)

    if not args.dry_run and not args.force and is_tela_running():
        print(
            "ERROR: tela.exe is currently running on the GPU. Wait for tela to finish or pass --force.",
            file=sys.stderr,
        )
        sys.exit(4)

    wf = json.loads(Path(args.workflow).read_text(encoding="utf-8"))
    seed = args.seed if args.seed is not None else random.randint(1, 2**50 - 1)
    wf["24"]["inputs"]["prompt"] = prompt_text
    wf["7"]["inputs"]["width"] = int(args.width)
    wf["7"]["inputs"]["height"] = int(args.height)
    wf["14"]["inputs"]["seed"] = int(seed)
    wf["14"]["inputs"]["steps"] = int(args.steps)
    wf["14"]["inputs"]["cfg"] = float(args.cfg)
    wf["16"]["inputs"]["strength_model"] = float(args.lora_strength)
    wf["23"]["inputs"]["ref_boost"] = float(args.ref_boost)
    wf["23"]["inputs"]["ref_boost_a"] = float(args.ref_boost_a)
    wf["5"]["inputs"]["filename_prefix"] = sanitize_prefix(args.prefix)

    if args.dry_run:
        wf["17"]["inputs"]["image"] = f"DRY_RUN::{img_path.name}"
        out_json = Path(args.out).with_suffix(".dry_run.json") if args.out else None
        if out_json:
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({
            "status": "DRY_RUN_OK",
            "workflow": str(args.workflow),
            "image": str(img_path),
            "prompt_chars": len(prompt_text),
            "width": args.width,
            "height": args.height,
            "seed": seed,
            "steps": args.steps,
            "lora_strength": args.lora_strength,
            "dry_run_json": str(out_json) if out_json else None,
        }, ensure_ascii=False, indent=2))
        return

    # 1. Verify ComfyUI is reachable
    try:
        http_json("GET", f"{base_url}/system_stats", timeout=5)
    except Exception as e:
        print(f"ERROR: ComfyUI unreachable at {base_url}: {e}", file=sys.stderr)
        sys.exit(2)

    t0 = time.time()
    # 2. Upload image
    uploaded_name = upload_image(base_url, img_path)
    wf["17"]["inputs"]["image"] = uploaded_name

    # 3. Queue prompt
    client_id = f"h3_asset_{uuid.uuid4().hex[:8]}"
    resp = http_json("POST", f"{base_url}/prompt", {"prompt": wf, "client_id": client_id}, timeout=20)
    if resp.get("node_errors"):
        print(json.dumps({"status": "NODE_ERRORS", "errors": resp["node_errors"]}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(5)
    prompt_id = resp.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"ComfyUI /prompt did not return prompt_id: {resp}")

    # 4. Poll /history/<prompt_id>
    deadline = time.time() + args.timeout
    hist_entry = None
    while time.time() < deadline:
        time.sleep(1.5)
        hist = http_json("GET", f"{base_url}/history/{prompt_id}", timeout=10)
        if prompt_id in hist:
            entry = hist[prompt_id]
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                print(json.dumps({
                    "status": "EXECUTION_ERROR",
                    "prompt_id": prompt_id,
                    "messages": status.get("messages"),
                }, ensure_ascii=False, indent=2), file=sys.stderr)
                sys.exit(6)
            if status.get("completed") or entry.get("outputs"):
                hist_entry = entry
                break

    if hist_entry is None:
        print(f"ERROR: Timed out waiting for ComfyUI prompt_id={prompt_id} after {args.timeout}s", file=sys.stderr)
        sys.exit(7)

    # 5. Download output images
    out_images = []
    for node_id, node_out in (hist_entry.get("outputs") or {}).items():
        for img_info in node_out.get("images") or []:
            out_images.append(img_info)
    if not out_images:
        print(f"ERROR: ComfyUI completed without output images: {hist_entry}", file=sys.stderr)
        sys.exit(8)

    saved_paths = []
    out_target = Path(args.out)
    for idx, img_info in enumerate(out_images):
        q = urllib.parse.urlencode({
            "filename": img_info["filename"],
            "subfolder": img_info.get("subfolder", ""),
            "type": img_info.get("type", "output"),
        })
        raw = http_bytes(f"{base_url}/view?{q}", timeout=30)
        if len(out_images) == 1:
            dest = out_target
        else:
            dest = out_target.with_name(f"{out_target.stem}_{idx+1}{out_target.suffix or '.png'}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        saved_paths.append(str(dest))

    # Optionally save prompt + metadata sidecar if requested
    if args.save_meta:
        meta_path = out_target.with_suffix(".meta.json")
        meta_path.write_text(json.dumps({
            "prompt_id": prompt_id,
            "source_image": str(img_path),
            "uploaded_image": uploaded_name,
            "seed": seed,
            "width": args.width,
            "height": args.height,
            "steps": args.steps,
            "lora_strength": args.lora_strength,
            "prompt": prompt_text,
            "outputs": saved_paths,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.unload_after:
        try:
            req = urllib.request.Request(
                f"{base_url}/free",
                data=json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=15).read()
        except Exception:
            pass

    print(json.dumps({
        "status": "OK",
        "prompt_id": prompt_id,
        "seed": seed,
        "elapsed_sec": round(time.time() - t0, 2),
        "outputs": saved_paths,
    }, ensure_ascii=False, indent=2))


def _runs_1d(mask):
    import numpy as np

    indexes = np.flatnonzero(mask)
    if indexes.size == 0:
        return []
    runs = []
    start = prev = int(indexes[0])
    for value in indexes[1:]:
        value = int(value)
        if value != prev + 1:
            runs.append((start, prev))
            start = value
        prev = value
    runs.append((start, prev))
    return runs


def detect_white_gutters(
    img_bgr,
    white_threshold: int = 220,
    white_ratio: float = 0.98,
    minimum_gutter: int = 6,
):
    """Min-RGB vertical white-gutter detector (ported from TelaContactSheet)."""
    import numpy as np

    _h, w = img_bgr.shape[:2]
    is_white = np.min(img_bgr, axis=2) >= int(white_threshold)
    col_white = is_white.mean(axis=0)
    raw_runs = _runs_1d(col_white >= float(white_ratio))
    edge = max(2, round(w * 0.02))
    gutters = [
        run for run in raw_runs
        if (run[1] - run[0] + 1) >= int(minimum_gutter)
        and run[0] > edge
        and run[1] < w - edge - 1
    ]
    centers = [round((start + end) / 2) for start, end in gutters]
    merged = []
    merge_dist = max(3, round(w * 0.01))
    for center in centers:
        if merged and center - merged[-1] <= merge_dist:
            merged[-1] = round((merged[-1] + center) / 2)
        else:
            merged.append(center)
    return merged, raw_runs


def parse_manual_cuts(value: str, width: int):
    text = str(value or "").strip()
    if not text or text.lower() in {"auto", "automatic", "none"}:
        return []
    cuts = []
    for token in text.replace(";", ",").replace(" ", ",").split(","):
        token = token.strip()
        if not token:
            continue
        try:
            cut = int(round(float(token)))
        except (TypeError, ValueError):
            continue
        if 1 < cut < width - 1:
            cuts.append(cut)
    return sorted(set(cuts))


def trim_panel_x(img_bgr, left: int, right: int, white_thresh: int = 245, pad: int = 18):
    import numpy as np

    region = img_bgr[:, left:right]
    occupied = np.any(region < int(white_thresh), axis=2).mean(axis=0)
    cols = np.flatnonzero(occupied > 0.005)
    if cols.size == 0:
        return left, right
    start = max(left, left + int(cols[0]) - pad)
    end = min(right, left + int(cols[-1]) + 1 + pad)
    if end - start < 2:
        return left, right
    return start, end


def prune_edge_artifacts(img_bgr, white_thresh: int = 242, pad: int = 18, min_span_px: int = 20):
    """Keep the primary central figure span and drop stray edge mannequin/ghost fragments."""
    import numpy as np

    h, w = img_bgr.shape[:2]
    sub = img_bgr[max(0, 6):max(1, h - 6), :]
    occ = np.any(sub < int(white_thresh), axis=2).mean(axis=0)
    spans = [r for r in _runs_1d(occ > 0.005) if (r[1] - r[0] + 1) >= int(min_span_px)]
    dropped = []
    if len(spans) > 1:
        def _score(sp):
            cx = (sp[0] + sp[1]) / 2.0
            dist_norm = abs(cx - w / 2.0) / max(w / 2.0, 1.0)
            return (sp[1] - sp[0] + 1) * max(0.25, 1.0 - 0.6 * dist_norm)

        best = max(spans, key=_score)
        dropped = [list(s) for s in spans if s != best]
        x0 = max(0, best[0] - pad)
        x1 = min(w, best[1] + 1 + pad)
        cropped = img_bgr[:, x0:x1]
    elif len(spans) == 1:
        x0 = max(0, spans[0][0] - pad)
        x1 = min(w, spans[0][1] + 1 + pad)
        cropped = img_bgr[:, x0:x1]
    else:
        cropped = img_bgr
    return cropped, [list(s) for s in spans], dropped


def tela_effective_dims(w: int, h: int, mp: float):
    import math

    budget = float(mp) * 1024.0 * 1024.0
    scale = min(1.0, math.sqrt(budget / max(float(w * h), 1.0)))
    ew = max(32, int(round((w * scale) / 32.0)) * 32)
    eh = max(32, int(round((h * scale) / 32.0)) * 32)
    return [ew, eh]


def trim_white_box(img_bgr, white_thresh: int = 242, pad: int = 8):
    import numpy as np

    h, w = img_bgr.shape[:2]
    nonwhite = np.any(img_bgr < white_thresh, axis=2)
    ys, xs = np.where(nonwhite)
    if ys.size == 0 or xs.size == 0:
        return img_bgr
    x0 = max(0, int(xs.min()) - pad)
    x1 = min(w, int(xs.max()) + 1 + pad)
    y0 = max(0, int(ys.min()) - pad)
    y1 = min(h, int(ys.max()) + 1 + pad)
    return img_bgr[y0:y1, x0:x1]


def cmd_crop_3view(args):
    import cv2
    import numpy as np

    in_path = Path(args.input)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = np.fromfile(str(in_path), dtype=np.uint8)
    img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError(f"Failed to read image: {in_path}")
    H, W = img.shape[:2]

    manual = parse_manual_cuts(args.manual_cuts, W)
    gutters, raw_runs = detect_white_gutters(
        img,
        white_threshold=args.gutter_threshold,
        white_ratio=args.white_ratio,
        minimum_gutter=args.min_gutter,
    )

    if manual:
        cuts = [0] + manual + [W]
        method = "manual_cuts"
    elif gutters:
        cuts = sorted(set([0] + [max(1, min(W - 1, c)) for c in gutters] + [W]))
        method = "rgb_white_gutters"
    else:
        cuts = [0, int(round(W * 0.45)), int(round(W * 0.73)), W]
        method = "fallback_proportional(no_gutters)"

    raw_panels = [
        trim_panel_x(img, cuts[i], cuts[i + 1], white_thresh=245, pad=args.panel_pad)
        for i in range(len(cuts) - 1)
    ]
    num_panels = len(raw_panels)

    # Handle 4-panel QuadView outputs cleanly (select panel 0 for face; [2, 3] for body views)
    if num_panels >= 4:
        selected = [0, 2, 3]
        review = "4+ panels detected; face uses panel 0 and body uses [2, 3]. Verify no panel merge."
    elif num_panels == 3:
        selected = [0, 1, 2]
        review = "none"
    else:
        selected = list(range(num_panels)) + [max(0, num_panels - 1)] * (3 - num_panels)
        review = f"only {num_panels} panel(s) detected; verify gutters or pass --manual-cuts."

    # Flag suspiciously wide face panel (possible merged face + first standing body)
    panel_widths = [b - a for a, b in raw_panels]
    face_w = panel_widths[selected[0]] if panel_widths else W
    median_w = float(np.median(panel_widths)) if panel_widths else float(W)
    width_outlier_warning = bool(face_w > max(W * 0.55, median_w * 1.85))
    if width_outlier_warning and review == "none":
        review = f"face panel width ({face_w}px) looks unusually wide vs canvas ({W}px); check for merged panels."

    # By default ONLY export face_closeup.png; tiny full-body faces in front/side
    # have lower identity accuracy and should not be fed unmasked to Tela.
    targets = [("face_closeup.png", raw_panels[selected[0]])]
    if args.include_body:
        targets.append(("front.png", raw_panels[selected[1]]))
        targets.append(("side.png", raw_panels[selected[2]]))

    saved = {}
    for name, (x0, x1) in targets:
        crop = img[:, x0:x1]
        if name == "face_closeup.png":
            trimmed = trim_white_box(crop, white_thresh=args.white_thresh, pad=16)
            # Pad to clean square on white background for Tela :0.92mp
            th, tw = trimmed.shape[:2]
            side = max(th, tw)
            sq = np.full((side, side, 3), 255, dtype=np.uint8)
            oy = (side - th) // 2
            ox = (side - tw) // 2
            sq[oy:oy + th, ox:ox + tw] = trimmed
            if args.face_size > 0:
                sq = cv2.resize(sq, (args.face_size, args.face_size), interpolation=cv2.INTER_LANCZOS4)
            out_img = sq
        else:
            out_img = trim_white_box(crop, white_thresh=args.white_thresh, pad=12)
            if args.mask_body_faces:
                # Blank out upper head/face oval on full-body crop so inaccurate tiny face never leaks
                bh, bw = out_img.shape[:2]
                cx, cy = bw // 2, int(bh * 0.115)
                rx, ry = max(12, int(bw * 0.22)), max(16, int(bh * 0.065))
                cv2.ellipse(out_img, (cx, cy), (rx, ry), 0, 0, 360, (248, 248, 248), -1)

        dest = out_dir / name
        ok, buf = cv2.imencode(".png", out_img)
        if not ok:
            raise RuntimeError(f"Failed to encode {dest}")
        buf.tofile(str(dest))
        saved[name] = {
            "path": str(dest),
            "size": [int(out_img.shape[1]), int(out_img.shape[0])],
        }

    print(json.dumps({
        "status": "OK",
        "method": method,
        "panels": num_panels,
        "gutters": manual if manual else gutters,
        "panel_bounds": [list(p) for p in raw_panels],
        "selected": selected,
        "panel_count_warning": num_panels != 3,
        "width_outlier_warning": width_outlier_warning,
        "review": review,
        "include_body": bool(args.include_body),
        "outputs": saved,
    }, ensure_ascii=False, indent=2))


def cmd_stitch_h(args):
    import cv2
    import numpy as np

    inputs = [Path(p) for p in args.inputs]
    if len(inputs) < 2:
        raise RuntimeError("stitch-h requires at least 2 input images.")

    target_h = int(args.height)
    cleaned_imgs = []
    prune_report = []

    for p in inputs:
        raw = np.fromfile(str(p), dtype=np.uint8)
        img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        if img is None:
            raise RuntimeError(f"Failed to read image: {p}")
        if args.prune_artifacts:
            img, spans, dropped = prune_edge_artifacts(img, white_thresh=args.white_thresh, pad=args.pad)
        else:
            spans, dropped = [], []
        trimmed = trim_white_box(img, white_thresh=args.white_thresh, pad=args.pad)
        cleaned_imgs.append(trimmed)
        prune_report.append({
            "input": str(p),
            "detected_spans": spans,
            "dropped_edge_artifacts": dropped,
            "trimmed_size": [int(trimmed.shape[1]), int(trimmed.shape[0])],
        })

    if args.fixed_canvas:
        target_w = int(args.width)
        slot_w = target_w // len(cleaned_imgs)
        canvas = np.full((target_h, target_w, 3), 255, dtype=np.uint8)
        for idx, trimmed in enumerate(cleaned_imgs):
            th, tw = trimmed.shape[:2]
            avail_w = max(16, slot_w - 24)
            avail_h = max(16, target_h - 24)
            scale = min(avail_w / float(tw), avail_h / float(th))
            nw = max(1, int(round(tw * scale)))
            nh = max(1, int(round(th * scale)))
            resized = cv2.resize(trimmed, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
            x0 = idx * slot_w + (slot_w - nw) // 2
            y0 = (target_h - nh) // 2
            canvas[y0:y0 + nh, x0:x0 + nw] = resized
        mode_name = "fixed_canvas"
    else:
        # Compact tight stitch (inspired by TelaContactSheet): preserve full target_h
        # with minimal horizontal gap so Tela 0.45mp/0.92mp budgets maximize subject pixels.
        resized_list = []
        for trimmed in cleaned_imgs:
            th, tw = trimmed.shape[:2]
            scale = target_h / float(th)
            nw = max(1, int(round(tw * scale)))
            resized_list.append(cv2.resize(trimmed, (nw, target_h), interpolation=cv2.INTER_LANCZOS4))
        spacer = np.full((target_h, max(0, int(args.gap)), 3), 255, dtype=np.uint8)
        canvas = resized_list[0]
        for nxt in resized_list[1:]:
            canvas = np.hstack([canvas, spacer, nxt]) if args.gap > 0 else np.hstack([canvas, nxt])
        target_w = int(canvas.shape[1])
        mode_name = "compact"

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".png", canvas)
    if not ok:
        raise RuntimeError(f"Failed to encode {out_path}")
    buf.tofile(str(out_path))
    print(json.dumps({
        "status": "OK",
        "mode": mode_name,
        "out": str(out_path),
        "size": [target_w, target_h],
        "tela_effective_at_0.45mp": tela_effective_dims(target_w, target_h, 0.45),
        "tela_effective_at_0.92mp": tela_effective_dims(target_w, target_h, 0.92),
        "prune_artifacts": bool(args.prune_artifacts),
        "inputs": prune_report,
    }, ensure_ascii=False, indent=2))


def _upload_bytes(base_url: str, raw: bytes, name_hint: str) -> str:
    sha = hashlib.sha1(raw).hexdigest()[:10]
    safe_name = f"{sanitize_prefix(name_hint)}_{sha}.png"
    boundary = f"----H3ComfyBoundary{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{safe_name}"\r\n'
        f"Content-Type: image/png\r\n\r\n"
    ).encode("utf-8") + raw + (
        f"\r\n--{boundary}\r\n"
        f'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    name = res.get("name")
    subfolder = res.get("subfolder") or ""
    if not name:
        raise RuntimeError(f"Unexpected upload response: {res}")
    return f"{subfolder}/{name}" if subfolder else name


def _queue_and_fetch_first(base_url: str, wf: dict, timeout: int = 240) -> bytes:
    client_id = f"h3_chest_{uuid.uuid4().hex[:8]}"
    resp = http_json("POST", f"{base_url}/prompt", {"prompt": wf, "client_id": client_id}, timeout=20)
    if resp.get("node_errors"):
        raise RuntimeError(f"ComfyUI node_errors: {json.dumps(resp['node_errors'], ensure_ascii=False)}")
    prompt_id = resp.get("prompt_id")
    if not prompt_id:
        raise RuntimeError(f"ComfyUI /prompt missing prompt_id: {resp}")
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(1.0)
        hist = http_json("GET", f"{base_url}/history/{prompt_id}", timeout=10)
        if prompt_id in hist:
            entry = hist[prompt_id]
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI execution error: {json.dumps(status.get('messages'), ensure_ascii=False)}")
            outs = entry.get("outputs") or {}
            for _nid, nd in outs.items():
                imgs = nd.get("images") or []
                if imgs:
                    img_info = imgs[0]
                    q = urllib.parse.urlencode({
                        "filename": img_info["filename"],
                        "subfolder": img_info.get("subfolder", ""),
                        "type": img_info.get("type", "output"),
                    })
                    return http_bytes(f"{base_url}/view?{q}", timeout=30)
    raise TimeoutError(f"Timed out waiting for ComfyUI prompt_id={prompt_id} after {timeout}s")


def _parse_chest_box(box_str: str, W: int, H: int):
    vals = [float(v.strip()) for v in box_str.replace(";", ",").split(",") if v.strip()]
    if len(vals) != 4:
        raise ValueError(f"--box must have 4 numbers (x1,y1,x2,y2), got: {box_str}")
    if max(vals) <= 1.0:
        x1, y1, x2, y2 = int(round(vals[0] * W)), int(round(vals[1] * H)), int(round(vals[2] * W)), int(round(vals[3] * H))
    else:
        x1, y1, x2, y2 = [int(round(v)) for v in vals]
    x1, x2 = max(0, min(W - 2, x1)), max(x1 + 2, min(W, x2))
    y1, y2 = max(0, min(H - 2, y1)), max(y1 + 2, min(H, y2))
    return (x1, y1, x2, y2)


def _auto_detect_chest_boxes(img_bgr, mode: str, include_side: bool = False):
    import numpy as np

    H, W = img_bgr.shape[:2]
    boxes = []

    def body_bbox_in_slice(x_start: int, x_end: int):
        region = img_bgr[:, x_start:x_end]
        nonwhite = np.any(region < 242, axis=2)
        ys, xs = np.where(nonwhite)
        if ys.size == 0 or xs.size == 0:
            return None
        return (x_start + int(xs.min()), int(ys.min()), x_start + int(xs.max()) + 1, int(ys.max()) + 1)

    if mode == "single-front":
        bb = body_bbox_in_slice(0, W)
        if bb is None:
            raise RuntimeError("No non-white subject found in image.")
        bx0, by0, bx1, by1 = bb
        bh = by1 - by0
        # Full-body standing adult: chest sits reliably around 21.5%..32.5% of body height from crown
        cx = (bx0 + bx1) / 2.0
        half_w = max(48.0, bh * 0.095)
        y1 = int(round(by0 + bh * 0.215))
        y2 = int(round(by0 + bh * 0.325))
        x1 = int(round(max(0, cx - half_w)))
        x2 = int(round(min(W, cx + half_w)))
        boxes.append(("front", (x1, y1, x2, y2)))
    elif mode == "3view-nude":
        gutters, _ = detect_white_gutters(img_bgr, white_threshold=220, white_ratio=0.98, minimum_gutter=6)
        cuts = sorted(set([0] + [max(1, min(W - 1, c)) for c in gutters] + [W])) if gutters else [0, int(W * 0.45), int(W * 0.73), W]
        panels = [trim_panel_x(img_bgr, cuts[i], cuts[i + 1], white_thresh=245, pad=12) for i in range(len(cuts) - 1)]
        if len(panels) < 2:
            raise RuntimeError(f"Expected >=2 panels for 3view-nude, got {len(panels)}")
        front_idx = 2 if len(panels) >= 4 else 1
        side_idx = 3 if len(panels) >= 4 else (2 if len(panels) >= 3 else None)

        bb = body_bbox_in_slice(*panels[front_idx])
        if bb:
            bx0, by0, bx1, by1 = bb
            bh = by1 - by0
            cx = (bx0 + bx1) / 2.0
            half_w = max(32.0, bh * 0.088)
            boxes.append(("front", (
                int(round(max(panels[front_idx][0], cx - half_w))),
                int(round(by0 + bh * 0.215)),
                int(round(min(panels[front_idx][1], cx + half_w))),
                int(round(by0 + bh * 0.325)),
            )))
        if include_side and side_idx is not None:
            sbb = body_bbox_in_slice(*panels[side_idx])
            if sbb:
                sx0, sy0, sx1, sy1 = sbb
                sbh = sy1 - sy0
                # Side profile breast sits on the front-facing side (usually left edge of side figure)
                boxes.append(("side", (
                    int(round(max(panels[side_idx][0], sx0 - sbh * 0.01))),
                    int(round(sy0 + sbh * 0.215)),
                    int(round(min(panels[side_idx][1], sx0 + (sx1 - sx0) * 0.62))),
                    int(round(sy0 + sbh * 0.330)),
                )))
    else:
        raise ValueError(f"Unknown refine-chest mode: {mode}")
    return boxes


def _build_chest_mask_and_crop(img_bgr, box, context_scale: float = 2.15, work_size: int = 1024):
    import cv2
    import numpy as np

    H, W = img_bgr.shape[:2]
    x1, y1, x2, y2 = box
    bw, bh = max(8, x2 - x1), max(8, y2 - y1)
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0

    side = int(round(max(bw, bh) * context_scale))
    side = max(128, min(side, min(W, H)))
    cx1 = int(round(cx - side / 2.0))
    cy1 = int(round(cy - side / 2.0))
    cx1 = max(0, min(W - side, cx1))
    cy1 = max(0, min(H - side, cy1))
    cx2, cy2 = cx1 + side, cy1 + side

    # Build smooth dual-breast + cleavage bridge mask in full-image coords
    mask_full = np.zeros((H, W), dtype=np.uint8)
    rx = max(12, int(round(bw * 0.29)))
    ry = max(12, int(round(bh * 0.48)))
    ly = int(round(cy + bh * 0.04))
    lx1 = int(round(cx - bw * 0.22))
    lx2 = int(round(cx + bw * 0.22))
    cv2.ellipse(mask_full, (lx1, ly), (rx, ry), 0, 0, 360, 255, -1)
    cv2.ellipse(mask_full, (lx2, ly), (rx, ry), 0, 0, 360, 255, -1)
    cv2.ellipse(mask_full, (int(round(cx)), int(round(cy - bh * 0.03))), (max(10, int(round(bw * 0.25))), max(10, int(round(bh * 0.38)))), 0, 0, 360, 255, -1)

    crop_bgr = img_bgr[cy1:cy2, cx1:cx2]
    mask_crop = mask_full[cy1:cy2, cx1:cx2]

    crop_work = cv2.resize(crop_bgr, (work_size, work_size), interpolation=cv2.INTER_LANCZOS4)
    mask_work = cv2.resize(mask_crop, (work_size, work_size), interpolation=cv2.INTER_LINEAR)
    ksize = max(15, (work_size // 25) | 1)
    mask_work_soft = cv2.GaussianBlur(mask_work, (ksize, ksize), 0)
    return (cx1, cy1, cx2, cy2), crop_work, mask_crop, mask_work_soft


def cmd_refine_chest(args):
    import cv2
    import numpy as np

    base_url = args.url.rstrip("/")
    in_path = Path(args.input)
    if not in_path.exists():
        print(f"ERROR: Input image not found: {in_path}", file=sys.stderr)
        sys.exit(1)

    if not args.force and is_tela_running():
        print("ERROR: tela.exe is currently running on the GPU. Wait for tela to finish or pass --force.", file=sys.stderr)
        sys.exit(4)

    try:
        http_json("GET", f"{base_url}/system_stats", timeout=5)
    except Exception as e:
        print(f"ERROR: ComfyUI unreachable at {base_url}: {e}", file=sys.stderr)
        sys.exit(2)

    raw = np.fromfile(str(in_path), dtype=np.uint8)
    img_bgr = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise RuntimeError(f"Failed to read image: {in_path}")
    H, W = img_bgr.shape[:2]

    if args.prompt_file:
        prompt_text = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    elif args.prompt:
        prompt_text = args.prompt.strip()
    else:
        prompt_text = DEFAULT_CHEST_PROMPT

    if args.box:
        targets = [("custom", _parse_chest_box(args.box, W, H))]
    else:
        targets = _auto_detect_chest_boxes(img_bgr, args.mode, include_side=args.include_side)

    wf_tpl = json.loads(Path(args.workflow).read_text(encoding="utf-8"))
    out_bgr = img_bgr.copy()
    t0 = time.time()
    refined_regions = []

    for idx, (label, box) in enumerate(targets):
        (cx1, cy1, cx2, cy2), crop_work, mask_crop, mask_work_soft = _build_chest_mask_and_crop(
            out_bgr, box, context_scale=args.context_scale, work_size=args.work_size
        )

        if args.save_debug:
            dbg = crop_work.copy()
            ov = mask_work_soft > 100
            dbg[ov] = (dbg[ov].astype(np.float32) * 0.65 + np.array([60, 60, 255], dtype=np.float32) * 0.35).astype(np.uint8)
            dbg_path = Path(args.out).with_name(f"{Path(args.out).stem}_debug_mask_{label}.png")
            dbg_path.parent.mkdir(parents=True, exist_ok=True)
            ok, buf = cv2.imencode(".png", dbg)
            if ok:
                buf.tofile(str(dbg_path))

        ok1, crop_buf = cv2.imencode(".png", crop_work)
        ok2, mask_buf = cv2.imencode(".png", mask_work_soft)
        if not (ok1 and ok2):
            raise RuntimeError("Failed to encode crop/mask buffers")

        up_crop = _upload_bytes(base_url, crop_buf.tobytes(), f"chest_crop_{label}")
        up_mask = _upload_bytes(base_url, mask_buf.tobytes(), f"chest_mask_{label}")

        seed = (args.seed + idx) if args.seed is not None else random.randint(1, 2**50 - 1)
        wf = json.loads(json.dumps(wf_tpl))
        wf["6"]["inputs"]["image"] = up_crop
        wf["60"]["inputs"]["image"] = up_mask
        wf["8"]["inputs"]["text"] = prompt_text if label != "side" else (
            prompt_text.replace("full bare breasts", "natural bare breast seen in side profile")
        )
        wf["11"]["inputs"]["seed"] = int(seed)
        wf["11"]["inputs"]["steps"] = int(args.steps)
        wf["11"]["inputs"]["denoise"] = float(args.denoise)
        wf["14"]["inputs"]["filename_prefix"] = sanitize_prefix(f"{args.prefix}_{label}")

        res_bytes = _queue_and_fetch_first(base_url, wf, timeout=args.timeout)
        res_arr = np.frombuffer(res_bytes, dtype=np.uint8)
        res_work = cv2.imdecode(res_arr, cv2.IMREAD_COLOR)
        if res_work is None:
            raise RuntimeError("Failed to decode ComfyUI refined image")

        # Resize refined patch back to exact context box and feather-blend seamlessly
        res_patch = cv2.resize(res_work, (cx2 - cx1, cy2 - cy1), interpolation=cv2.INTER_LANCZOS4).astype(np.float32)
        orig_patch = out_bgr[cy1:cy2, cx1:cx2].astype(np.float32)
        bk = max(11, (min(cx2 - cx1, cy2 - cy1) // 18) | 1)
        alpha = cv2.GaussianBlur(mask_crop, (bk, bk), 0).astype(np.float32) / 255.0
        alpha = alpha[..., None]
        blended = np.clip(orig_patch * (1.0 - alpha) + res_patch * alpha, 0, 255).astype(np.uint8)
        out_bgr[cy1:cy2, cx1:cx2] = blended

        refined_regions.append({
            "label": label,
            "chest_box": list(box),
            "context_crop": [cx1, cy1, cx2, cy2],
            "seed": seed,
            "denoise": float(args.denoise),
        })

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok, out_buf = cv2.imencode(".png", out_bgr)
    if not ok:
        raise RuntimeError(f"Failed to encode {out_path}")
    out_buf.tofile(str(out_path))

    if args.unload_after:
        try:
            req = urllib.request.Request(
                f"{base_url}/free",
                data=json.dumps({"unload_models": True, "free_memory": True}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=15).read()
        except Exception:
            pass

    print(json.dumps({
        "status": "OK",
        "preset": "C2_FinePornV7_DiffDiff_PerkyRealism",
        "input": str(in_path),
        "out": str(out_path),
        "size": [W, H],
        "elapsed_sec": round(time.time() - t0, 2),
        "regions": refined_regions,
    }, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Local ComfyUI Krea2 QuadView asset automation CLI.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="Check ComfyUI reachability, required nodes/models, and GPU safety.")
    p_check.add_argument("--url", default=DEFAULT_URL)
    p_check.add_argument("--workflow", default=str(DEFAULT_WORKFLOW))
    p_check.set_defaults(func=cmd_check)

    p_free = sub.add_parser("free-vram", help="Unload models & free VRAM on ComfyUI.")
    p_free.add_argument("--url", default=DEFAULT_URL)
    p_free.set_defaults(func=cmd_free_vram)

    p_gen = sub.add_parser("generate", help="Upload reference image and run Krea2 QuadView workflow on ComfyUI.")
    p_gen.add_argument("--image", required=True, help="Input reference image path (supports Chinese paths).")
    p_gen.add_argument("--prompt-file", help="UTF-8 text file containing positive English prompt (recommended on Windows).")
    p_gen.add_argument("--prompt", help="Inline positive English prompt.")
    p_gen.add_argument("--out", required=True, help="Destination output PNG path (supports Chinese paths).")
    p_gen.add_argument("--workflow", default=str(DEFAULT_WORKFLOW))
    p_gen.add_argument("--url", default=DEFAULT_URL)
    p_gen.add_argument("--width", type=int, default=1536)
    p_gen.add_argument("--height", type=int, default=1024)
    p_gen.add_argument("--seed", type=int, default=None)
    p_gen.add_argument("--steps", type=int, default=10)
    p_gen.add_argument("--cfg", type=float, default=1.0)
    p_gen.add_argument("--lora-strength", type=float, default=1.0)
    p_gen.add_argument("--ref-boost", type=float, default=1.0)
    p_gen.add_argument("--ref-boost-a", type=float, default=1.0)
    p_gen.add_argument("--prefix", default="krea2_h3_asset")
    p_gen.add_argument("--timeout", type=int, default=300)
    p_gen.add_argument("--dry-run", action="store_true")
    p_gen.add_argument("--save-meta", action="store_true")
    p_gen.add_argument("--unload-after", action="store_true")
    p_gen.add_argument("--force", action="store_true")
    p_gen.set_defaults(func=cmd_generate)

    p_crop = sub.add_parser("crop-3view", help="Extract high-res face_closeup.png via min-RGB white-gutter detection (body panels off by default).")
    p_crop.add_argument("--input", required=True)
    p_crop.add_argument("--out-dir", required=True)
    p_crop.add_argument("--white-thresh", type=int, default=242, help="White trim threshold inside extracted panel.")
    p_crop.add_argument("--gutter-threshold", type=int, default=220, help="Min-RGB threshold for vertical white gutters (TelaContactSheet default 220).")
    p_crop.add_argument("--white-ratio", type=float, default=0.98, help="Fraction of white pixels per column to qualify as a gutter.")
    p_crop.add_argument("--min-gutter", type=int, default=6, help="Minimum contiguous gutter width in px.")
    p_crop.add_argument("--panel-pad", type=int, default=18, help="Horizontal safety padding when trimming each panel.")
    p_crop.add_argument("--manual-cuts", default="", help="Optional comma-separated pixel x-coordinates to override auto gutters (e.g. '540,862,1188').")
    p_crop.add_argument("--face-size", type=int, default=1024, help="Square resize for face_closeup.png (0 = keep native).")
    p_crop.add_argument("--include-body", action="store_true", help="Also export front.png & side.png (not recommended unless masked).")
    p_crop.add_argument("--mask-body-faces", action="store_true", help="When --include-body is set, mask out the tiny head/face region on front/side.")
    p_crop.set_defaults(func=cmd_crop_3view)

    p_stitch = sub.add_parser("stitch-h", help="Auto-prune stray edge artifacts, tight-trim margins, and compactly stitch 2-3 mannequin PNGs horizontally.")
    p_stitch.add_argument("--inputs", nargs="+", required=True)
    p_stitch.add_argument("--out", required=True)
    p_stitch.add_argument("--width", type=int, default=1536, help="Canvas width when --fixed-canvas is set (ignored in default compact mode).")
    p_stitch.add_argument("--height", type=int, default=1024)
    p_stitch.add_argument("--gap", type=int, default=16, help="Horizontal white gap between figures in compact mode.")
    p_stitch.add_argument("--white-thresh", type=int, default=242)
    p_stitch.add_argument("--pad", type=int, default=18)
    p_stitch.add_argument("--fixed-canvas", action="store_true", help="Pad into fixed --width x --height canvas instead of Tela-optimal compact stitch.")
    p_stitch.add_argument("--no-prune-artifacts", dest="prune_artifacts", action="store_false", help="Disable automatic removal of stray edge mannequin fragments.")
    p_stitch.set_defaults(func=cmd_stitch_h, prune_artifacts=True)

    p_chest = sub.add_parser("refine-chest", help="Lossless local chest realism refinement (C2 preset: FinePorn_V7 + AsianAdultNSFW + Verite + seedra_skin, d=0.55).")
    p_chest.add_argument("--input", required=True, help="Input PNG to refine (supports Chinese paths).")
    p_chest.add_argument("--out", required=True, help="Output PNG path (can overwrite input safely).")
    p_chest.add_argument("--mode", choices=["single-front", "3view-nude"], default="single-front", help="Auto chest locator preset (ignored when --box is passed).")
    p_chest.add_argument("--box", default="", help="Optional custom chest box x1,y1,x2,y2 (normalized 0..1 or pixel coords).")
    p_chest.add_argument("--include-side", action="store_true", help="In 3view-nude mode, also refine the side-view chest panel.")
    p_chest.add_argument("--workflow", default=str(DEFAULT_CHEST_WORKFLOW))
    p_chest.add_argument("--url", default=DEFAULT_URL)
    p_chest.add_argument("--prompt", default="", help="Optional custom positive prompt override.")
    p_chest.add_argument("--prompt-file", default="", help="Optional UTF-8 prompt file override.")
    p_chest.add_argument("--denoise", type=float, default=0.55, help="Denoise strength (default 0.55 = C2 optimal perky realism).")
    p_chest.add_argument("--steps", type=int, default=12)
    p_chest.add_argument("--seed", type=int, default=4242)
    p_chest.add_argument("--context-scale", type=float, default=2.15, help="Square context crop multiplier around chest box.")
    p_chest.add_argument("--work-size", type=int, default=1024, help="High-res inpaint working resolution (default 1024).")
    p_chest.add_argument("--prefix", default="krea2_chest_refine")
    p_chest.add_argument("--timeout", type=int, default=240)
    p_chest.add_argument("--save-debug", action="store_true", help="Save debug mask overlay PNG alongside output.")
    p_chest.add_argument("--unload-after", action="store_true")
    p_chest.add_argument("--force", action="store_true")
    p_chest.set_defaults(func=cmd_refine_chest)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
