"""Compile v3.0 scene observations into validated H3 windows."""
import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from validate_h3_prompts import HEADERS, check_prompt

ROTATIONS = ("none", "cw90", "ccw90")
OUTFITS = ("visual_045mp", "prompt_065mp")


def clean(value):
    if not isinstance(value, str) or "||" in value or any(h in value for h in HEADERS):
        raise ValueError(f"Expected plain text, got {value!r}")
    return " ".join(value.split()).rstrip(". ")


def required(row, key):
    value = clean(row.get(key, ""))
    if not value:
        raise ValueError(f"Missing {key}")
    return value


def flag(row, key, default=False):
    value = row.get(key, default)
    if not isinstance(value, bool):
        raise ValueError(f"{key} must be a JSON boolean")
    return value


def compile_window(profile, meta, w):
    hidden = meta["zero_face"]
    portrait = meta["rotate_mode"] != "none"
    view = "vertical portrait" if portrait else "horizontal landscape"
    scale = "wide composition" if meta["wide_shot"] else "composition"
    posture = required(w, "posture_framing")
    camera = required(w, "camera_light_note")
    audio = required(w, "audio_cue")
    outfit = ", ".join(meta["require_kw"]) or required(profile, "outfit_visual")
    skin = required(profile, "skin")
    male = flag(w, "male_body_visible")
    partner = ""
    if male or meta["has_male_face"]:
        partner = "The male partner: fully_preserved - visible contours, position, clothing and movement as recorded in <Video 1>.\n"
    if hidden:
        identity = "The subject palette follows <Picture 1>"
        motion = "body rhythm, weight distribution and posture"
        action = "The upper frame boundary follows the recorded crop through every movement."
        if w.get("eye_expression") or w.get("mouth_cue"):
            raise ValueError("Leave eye_expression and mouth_cue empty for zero_face")
    else:
        identity = f"{required(profile, 'face')} from <Picture 1>, {required(profile, 'hair_headwear')}"
        motion = "eye closure, brow movement, gaze, head angle, live expression and natural mouth movement"
        eyes = required(w, "eye_expression")
        mouth = required(w, "mouth_cue")
        if meta["wide_shot"] and len(mouth.split()) > 15:
            raise ValueError("Wide shot mouth_cue exceeds 15 words")
        note = clean(profile.get("closed_eye_note", "")) if re.search(r"\b(closed|shut)\b", eyes, re.I) else ""
        action = f"The identity matches <Picture 1>. {eyes}. {mouth}."
        if note:
            action += f" {note}."
    notes = " ".join(clean(w[k]) + "." for k in ("exposure_note", "outfit_anchor_note") if w.get(k))
    sections = [
        f"<Subject 1> is the adult subject. {identity}. Wardrobe from <Picture 2> includes {outfit}. "
        f"Surface appearance follows {skin}. <Audio 1> is the synchronized track of <Video 1>.",
        f"[video editing + audio reuse] A {view} frame follows <Subject 1> in the {scale} of <Video 1>.",
        f"<Subject 1>: fully_preserved - styling from <Picture 2>, {motion} attribute_transfer from <Video 1>.\n"
        f"{partner}<Video 1>: attribute_transfer - camera trajectory, framing, visible gestures, body position, "
        "pace of movement, lighting and spatial relationships.\n<Audio 1>: partially_copy - original sound at source timing.",
        f"[Shot 1] {posture}. {camera}. {action} Visible wardrobe details follow {outfit}. {notes}".strip(),
        f"{audio}. The timing and relative levels of the recorded sounds follow <Audio 1> throughout the shot.",
        "N/A. Retain <Audio 1> at its recorded timing."
    ]
    # Drop optional instructions as a unit. Never truncate a supplied observation or a required anchor.
    instructions = [
        "The distance between the subject and each frame edge follows the changing crop in <Video 1>.",
        "At the start of each movement, the leading body contour follows its recorded path and the rest of the pose settles at the same pace.",
        "Fabric follows the movement beneath it, with folds gathering at points of compression and opening as the material stretches.",
        "The visible parts of the outfit keep their position relative to the body as the viewing angle changes.",
        "Where shapes overlap, the nearer contour covers the farther surface in the order shown by the camera.",
        "The size and placement of background features follow the original perspective as the camera moves.",
        "Light falls across the visible surfaces from the recorded direction, with changes in brightness tied to the angle of each surface.",
        "The boundaries between fabric and skin follow the visible garment construction and the recorded crop.",
        "The timing of changes in direction follows the acceleration, pauses and settling motion of the guide.",
        "The last visible pose retains its position in the frame and its direction of movement into the next instant.",
        "The depth of field follows the recorded focus plane as the distance to the subject changes.",
        "Fine material edges take on the same softness as neighboring objects at the same depth.",
        "The contrast of the subject and the surrounding scene changes together with the recorded exposure."
    ]
    def assemble():
        return "\n\n".join(h + "\n" + body for h, body in zip(HEADERS, sections))

    for line in instructions:
        if len(assemble()) >= 2140:
            break
        sections[3] += " " + line
    return assemble()


def compile_spec(data, out, manifest=None):
    profile = data["character_profile"]
    context = {c["cid"]: c for c in manifest["clips"]} if manifest else {}
    seen = set()
    if not data["clips"]:
        raise ValueError("Empty clips")
    for clip in data["clips"]:
        cid, mode = clip["cid"], clip["rotate_mode"]
        if not re.fullmatch(r"[\w-]+", cid) or cid.casefold() in seen or mode not in ROTATIONS:
            raise ValueError(f"Invalid or duplicate cid / rotation: {cid} {mode}")
        seen.add(cid.casefold())
        segments = clip["segments"]
        if not segments or set(segments) != {f"s{i+1}" for i in range(len(segments))}:
            raise ValueError(f"{cid}: expected consecutive s1, s2, ...")
        if manifest and (mode != context[cid]["rotate_mode"] or len(segments) != len(context[cid]["segments"])):
            raise ValueError(f"{cid}: orientation or segment count differs from manifest")
        for i in range(len(segments)):
            sn = f"s{i+1}"
            seg = segments[sn]
            name = f"{cid}_{sn}"
            meta = {k: flag(seg, k) for k in ("wide_shot", "zero_face", "allow_push_in", "has_male_face")}
            outfit = seg["outfit_mode"]
            if outfit not in OUTFITS or (meta["zero_face"] and outfit != "prompt_065mp"):
                raise ValueError(f"{name}: invalid outfit mode for this segment")
            core = profile.get("outfit_core", [])
            if not isinstance(core, list) or any(not clean(v) for v in core):
                raise ValueError("outfit_core must be a list of nonempty phrases")
            if outfit == "prompt_065mp" and not core:
                raise ValueError("prompt_065mp requires outfit_core")
            windows = seg["windows"]
            count = len(context[cid]["segments"][i]["windows"]) if manifest else seg.get("window_count", len(windows))
            if not isinstance(windows, list) or not windows or len(windows) != count:
                raise ValueError(f"{name}: expected {count} nonempty windows")
            meta.update(cid=cid, seg=sn, rotate_mode=mode, outfit_mode=outfit, windows=count,
                        scene_summary_zh=required(clip, "scene_summary_zh"),
                        no_skirt_words=flag(seg, "no_skirt_words", flag(profile, "no_skirt_words")),
                        require_kw=[clean(v) for v in core] if outfit == "prompt_065mp" else [])
            prompts = [compile_window(profile, meta, w) for w in windows]
            meta["chars"] = [len(w) for w in prompts]
            dest = out / (name + ".txt")
            dest.write_bytes("\n||\n".join(prompts).encode("utf-8"))
            errors = validate(dest, meta)
            if errors:
                raise ValueError("\n".join(errors))
            (out / (name + "_meta.json")).write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            print(name, meta["chars"])


def validate(path, meta):
    return check_prompt(path, meta["windows"], headless=meta["zero_face"], wide_shot=meta["wide_shot"],
                        no_skirt_words=meta["no_skirt_words"], allow_push_in=meta["allow_push_in"],
                        require_kw=meta["require_kw"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spec", "--scene-spec", type=Path, required=True)
    p.add_argument("--manifest", type=Path)
    p.add_argument("--out-dir", "--out", type=Path, required=True)
    a = p.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    try:
        with TemporaryDirectory(dir=a.out_dir) as staging:
            compile_spec(json.loads(a.spec.read_text(encoding="utf-8-sig")), Path(staging),
                         json.loads(a.manifest.read_text(encoding="utf-8-sig")) if a.manifest else None)
            for f in Path(staging).iterdir():
                f.replace(a.out_dir / f.name)
    except (ValueError, KeyError, TypeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
