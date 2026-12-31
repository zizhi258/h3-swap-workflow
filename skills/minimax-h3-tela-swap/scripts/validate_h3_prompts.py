"""Generic validator for MiniMax-H3 multi-window 6-section prompts (SOP v3.0).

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
    r"\b(no|not|never|without|avoid|forbid|do\s+not|don['\u2019]t|can['\u2019]t|cannot|prevent|zero|unwanted|"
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
RE_SKIRT = re.compile(r"\b(dress(?:es)?|skirts?|hems?|hemline)\b", re.IGNORECASE)
RE_HEAD_BODY = re.compile(r"\b(heads?|headwear|hair|braids?|faces?|facial|mouth|expressions?|eyes?|eyelids?|brows?|eyebrows?|lips?|nose|chin|gaze|cheeks?|jaw|teeth)\b", re.IGNORECASE)
RE_UNCANNY_MOUTH = re.compile(
    r"\b(wide[\s-]+open|mouth\s+wide|mouth\s+opens?\s+wide|wide\s+mouth|open-mouthed|lips\s+wide|lips\s+fall\s+wide|gaping|"
    r"tongue|jaw\s+dropped)\b",
    re.IGNORECASE,
)
RE_CLOSEUP_MICROFACE = re.compile(
    r"\b(upper\s+teeth|lower\s+teeth|nasolabial|cheek\s+tension|mouth\s+interior)\b",
    re.IGNORECASE,
)
RE_FAKE_ZOOM = re.compile(
    r"\b((?:push(?:es|ing)?|zoom(?:s|ing)?|dolly(?:ing)?)[\s-]*in|close[\s-]*up)\b",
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
    min_chars: int = 2050,
    max_chars: int = 2480,
    allow_pores: bool = False,
    allow_static_expr: bool = False,
    no_dd_pic1_check: bool = False,
    require_kw=(),
) -> list[str]:
    errs = []
    label = path.name
    if not path.exists():
        return [f"{label}: missing ({path})"]
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        errs.append(f"{label}: has UTF-8 BOM")
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if "```" in text:
        errs.append(f"{label}: contains markdown fence")

    windows = [w.strip() for w in text.split("||")]
    if expected_windows > 0 and len(windows) != expected_windows:
        errs.append(f"{label}: window count {len(windows)} != {expected_windows}")

    for i, w in enumerate(windows):
        n = len(w)
        if n < min_chars or n > max_chars:
            errs.append(f"{label} w{i}: char count {n} outside [{min_chars}, {max_chars}]")
        for h in HEADERS:
            if w.count(h) != 1 or not re.search(r"^" + h, w, re.M):
                errs.append(f"{label} w{i}: expected one section {h}")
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
            checks.append(("banned_skirt_words", RE_SKIRT))
        if not allow_pores:
            checks.append(("pores", re.compile(r"\bpores?\b", re.I)))
        if not allow_static_expr:
            checks.append(("static_expr", re.compile(
                r"\b(?:large\s+dark[\s\u2010-\u2013-]+brown\s+eyes|relaxed\s+lip\s+corners)\b", re.I)))
        if headless:
            checks.append(("headless_head_words", RE_HEAD_BODY))
        for tag, rx in checks:
            hits = sorted(set(m.group(0) for m in rx.finditer(w)))
            if hits:
                errs.append(f"{label} w{i}: {tag} hits={hits}")

        dd = w.partition("detailed_description:")[2].partition("overall_soundscape:")[0]
        if "<Picture 1>" not in w:
            errs.append(f"{label} w{i}: missing <Picture 1>")
        if not headless and not no_dd_pic1_check and "<Picture 1>" not in dd:
            errs.append(f"{label} w{i}: missing <Picture 1> in detailed_description")
        for kw in require_kw or ():
            if not kw.strip() or not re.search(r"(?<!\w)" + re.escape(kw.strip()) + r"(?!\w)", dd, re.I):
                errs.append(f"{label} w{i}: missing required keyword {kw!r} in detailed_description")
        if re.findall(r"\[Shot[^\]]*\]", w, re.I) != ["[Shot 1]"] or "[Shot 1]" not in dd:
            errs.append(f"{label} w{i}: must use [Shot 1] once in detailed_description")
        if re.search(r"F\d{3,4}-F\d{3,4}", w):
            errs.append(f"{label} w{i}: contains pasted global frame range")

        retention = w.partition("retention_analysis:")[2].partition("detailed_description:")[0]
        m_v1 = re.search(r"^<Video 1>:.*", retention, re.MULTILINE)
        if not m_v1:
            errs.append(f"{label} w{i}: missing '<Video 1>:' retention line")
        else:
            v1_low = m_v1.group(0).lower()
            if not any(k in v1_low for k in ("pose", "motion", "action", "posture", "movement", "gesture", "framing", "camera", "angle", "rhythm", "hand", "body")):
                errs.append(f"{label} w{i}: <Video 1> line missing pose/motion/camera anchor")
            if strict_expr and "attribute_transfer" not in v1_low:
                errs.append(f"{label} w{i}: <Video 1> line must use attribute_transfer")

        if strict_expr:
            m_s1 = re.search(r"^<Subject 1>:.*", retention, re.MULTILINE)
            if not m_s1 or "attribute_transfer" not in m_s1.group(0).lower():
                errs.append(f"{label} w{i}: <Subject 1> retention line missing attribute_transfer")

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
    ap.add_argument("--allow-wide-mouth", action="store_true", help="opt-out of v3.0 anti-uncanny wide-mouth/tongue word ban")
    ap.add_argument("--allow-push-in", action="store_true", help="opt-out of v3.0 anti-fake-zoom check when the source shot genuinely pushes in")
    ap.add_argument("--allow-pores", action="store_true")
    ap.add_argument("--allow-static-expr", action="store_true")
    ap.add_argument("--no-dd-pic1-check", action="store_true")
    ap.add_argument("--require-kw", action="append", default=[])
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
        allow_pores=args.allow_pores,
        allow_static_expr=args.allow_static_expr,
        no_dd_pic1_check=args.no_dd_pic1_check,
        require_kw=args.require_kw,
    )
    if errs:
        for e in errs:
            print(f"[FAIL] {e}")
        sys.exit(1)
    lens = [len(w.strip()) for w in p.read_text(encoding="utf-8").split("||")]
    print(f"[PASS] {p.name}: {len(lens)}w chars={lens}")


if __name__ == "__main__":
    main()
