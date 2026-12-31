"""Generic validator for MiniMax-H3 multi-window 6-section prompts (SOP v2.2).

Usage:
  python validate_h3_prompts.py --prompt path.txt --windows 3 [--strict-expr] [--no-skirt-words] [--headless] [--wide-shot] [--allow-push-in]
"""
import argparse
import re
import sys
from pathlib import Path

HEADERS = [
    "subject_definitions:",
    "summary:",
    "retention_analysis:",
    "detailed_description:",
    "overall_soundscape:",
    "non_diegetic_music:",
]

RE_NEG = re.compile(
    r"\b(no|not|never|without|avoid|forbid|do\s+not|don't|cannot|prevent|zero|unwanted|"
    r"revert|bleed|mix|swap|blur|blurred|blurry|distort|flicker|drift|artifact|hallucinate)\b",
    re.IGNORECASE,
)
RE_MAKEUP = re.compile(r"\b(glossy|coral-red|blush|porcelain|lipstick|red\s+lips|rose)\b", re.IGNORECASE)
RE_BAD_PROP = re.compile(r"\b(pink\s+toy|upright\s+toy|raised\s+toy|toy|prop)\b", re.IGNORECASE)
RE_ORIG = re.compile(
    r"\b(original\s+actress|guide\s+woman|pigtails|hair\s+ties|tattoo|grey\s+top|gray\s+top|white\s+anklet|short\s+socks)\b",
    re.IGNORECASE,
)
RE_AUDIO_TAG = re.compile(r"\(S1\)|<d>", re.IGNORECASE)
RE_SKIRT = re.compile(r"\b(dress|skirt|hem)\b", re.IGNORECASE)
RE_HEAD_BODY = re.compile(r"\b(hair|braid|braids|face|mouth|expression|expressions|eyes|eyebrows|lips)\b", re.IGNORECASE)
RE_UNCANNY_MOUTH = re.compile(
    r"\b(wide\s+open|mouth\s+wide|mouth\s+opens?\s+wide|wide\s+mouth|open-mouthed|lips\s+wide|lips\s+fall\s+wide|gaping|"
    r"tongue\s+out|tongue\s+showing|tongue\s+lifting|tongue\s+visible|tongue\s+on\s+the\s+lower\s+lip|jaw\s+dropped)\b",
    re.IGNORECASE,
)
RE_CLOSEUP_MICROFACE = re.compile(
    r"\b(upper\s+teeth|lower\s+teeth|nasolabial|cheek\s+tension|mouth\s+interior)\b",
    re.IGNORECASE,
)
RE_FAKE_ZOOM = re.compile(
    r"\b(push-in|push\s+in|zoom\s+in|zooming\s+in|dolly\s+in|tight\s+close-up|extreme\s+close-up)\b",
    re.IGNORECASE,
)


def check_prompt(
    path: Path,
    expected_windows: int,
    strict_expr: bool = True,
    no_skirt_words: bool = False,
    headless: bool = False,
    wide_shot: bool = False,
    allow_wide_mouth: bool = False,
    allow_push_in: bool = False,
    min_chars: int = 1900,
    max_chars: int = 2600,
) -> list[str]:
    errs = []
    label = path.name
    if not path.exists():
        return [f"{label}: missing ({path})"]
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        errs.append(f"{label}: has UTF-8 BOM")
    text = raw.decode("utf-8")
    if "```" in text:
        errs.append(f"{label}: contains markdown fence")

    windows = [w.strip() for w in text.split("||")]
    if expected_windows > 0 and len(windows) != expected_windows:
        errs.append(f"{label}: window count {len(windows)} != {expected_windows}")

    for i, w in enumerate(windows):
        n = len(w)
        if n < min_chars or n > max_chars:
            errs.append(f"{label} w{i}: char count {n} outside [{min_chars}, {max_chars}]")
        pos = -1
        for h in HEADERS:
            idx = w.find(h)
            if idx < 0:
                errs.append(f"{label} w{i}: missing '{h}'")
            elif idx <= pos:
                errs.append(f"{label} w{i}: out of order '{h}'")
            else:
                pos = idx
        checks = [
            ("banned_neg", RE_NEG),
            ("oversat_makeup", RE_MAKEUP),
            ("bad_prop", RE_BAD_PROP),
            ("orig_actor", RE_ORIG),
            ("audio_tag", RE_AUDIO_TAG),
        ]
        if not allow_wide_mouth:
            checks.append(("uncanny_wide_mouth", RE_UNCANNY_MOUTH))
        if wide_shot:
            checks.append(("wide_shot_closeup_microface", RE_CLOSEUP_MICROFACE))
            if not allow_push_in:
                checks.append(("wide_shot_fake_zoom", RE_FAKE_ZOOM))
        if no_skirt_words:
            checks.append("skirt_word")
        for item in checks:
            if item == "skirt_word":
                hits = sorted(set(m.group(0) for m in RE_SKIRT.finditer(w)))
                if hits:
                    errs.append(f"{label} w{i}: banned_skirt_words hits={hits}")
            else:
                tag, rx = item
                hits = sorted(set(m.group(0) for m in rx.finditer(w)))
                if hits:
                    errs.append(f"{label} w{i}: {tag} hits={hits}")

        if "<Picture 1>" not in w:
            errs.append(f"{label} w{i}: missing <Picture 1>")
        if re.search(r"\[Shot\s+(?:[2-9]|\d{2,})\]", w):
            errs.append(f"{label} w{i}: must use [Shot 1] per window")
        if re.search(r"F\d{3,4}-F\d{3,4}", w):
            errs.append(f"{label} w{i}: contains pasted global frame range")

        m_v1 = re.search(r"^<Video 1>:.*", w, re.MULTILINE)
        if not m_v1:
            errs.append(f"{label} w{i}: missing '<Video 1>:' retention line")
        else:
            v1_low = m_v1.group(0).lower()
            if not any(k in v1_low for k in ("pose", "motion", "action", "posture", "movement", "gesture", "framing", "camera", "angle", "rhythm", "hand", "body")):
                errs.append(f"{label} w{i}: <Video 1> line missing pose/motion/camera anchor")
            if strict_expr and "attribute_transfer" not in v1_low:
                errs.append(f"{label} w{i}: <Video 1> line must use attribute_transfer")

        if strict_expr:
            m_s1 = re.search(r"^<Subject 1>:.*", w, re.MULTILINE)
            if not m_s1 or "attribute_transfer" not in m_s1.group(0).lower():
                errs.append(f"{label} w{i}: <Subject 1> retention line missing attribute_transfer")

        if headless:
            m_dd = re.search(r"detailed_description:(.*?)overall_soundscape:", w, re.DOTALL)
            if m_dd:
                hits = sorted(set(m.group(0) for m in RE_HEAD_BODY.finditer(m_dd.group(1))))
                if hits:
                    errs.append(f"{label} w{i}: headless detailed_description contains head/face words {hits}")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--windows", type=int, default=0, help="Expected window count (0 = skip count check)")
    ap.add_argument("--strict-expr", action="store_true", default=True, help="strict attribute_transfer checks (default on)")
    ap.add_argument("--no-strict-expr", action="store_true", help="disable attribute_transfer checks")
    ap.add_argument("--no-skirt-words", action="store_true")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--wide-shot", action="store_true", help="ban close-up micro-face phrases and fake push-in/zoom-in words that cause wide-shot drift/zoom creep")
    ap.add_argument("--allow-wide-mouth", action="store_true", help="opt-out of v2.1 anti-uncanny wide-mouth/tongue word ban")
    ap.add_argument("--allow-push-in", action="store_true", help="opt-out of v2.2 anti-fake-zoom check when the source shot genuinely pushes in")
    args = ap.parse_args()

    p = Path(args.prompt)
    errs = check_prompt(
        p,
        args.windows,
        strict_expr=bool(args.strict_expr) and not args.no_strict_expr,
        no_skirt_words=args.no_skirt_words,
        headless=args.headless,
        wide_shot=args.wide_shot,
        allow_wide_mouth=args.allow_wide_mouth,
        allow_push_in=args.allow_push_in,
    )
    if errs:
        for e in errs:
            print(f"[FAIL] {e}")
        sys.exit(1)
    lens = [len(w.strip()) for w in p.read_text(encoding="utf-8").split("||")]
    print(f"[PASS] {p.name}: {len(lens)}w chars={lens}")


if __name__ == "__main__":
    main()
