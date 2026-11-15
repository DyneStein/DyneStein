"""Builds every SVG on the DyneStein profile from one set of brand tokens.

Run:  python brand/build.py     (needs fonttools + brotli; fonts download on first run)
Out:  assets/*.svg

The brand is "confidence". His research is about models that know when they are wrong,
so the profile is drawn as research figures: a live reliability diagram, a forest plot
of real results, a career drawn as a training-loss curve, and builds as a triage queue.
Orange is the signal colour and means one thing everywhere: this is where a human looks.
Every number on the page comes from the submitted papers or the CV. None is decorative.
"""
import base64, functools, io, math, os, random
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, "brand", "fonts")
OUT = os.path.join(ROOT, "assets")

# ------------------------------------------------------------------ tokens
C = dict(
    bg="#121010", grid="#1f1b19", rule="#2b2522", ink="#f3ede5", ink2="#b0a69c",
    ink3="#776d64", sig="#ff6a1a", sig2="#ffa566", sigbg="#2a1508", model="#8b8f98",
)
W = 1200

FONT_URLS = {  # Google Fonts, SIL Open Font License
    "InstrumentSerif-Regular.ttf": "instrumentserif/InstrumentSerif-Regular.ttf",
    "InstrumentSerif-Italic.ttf": "instrumentserif/InstrumentSerif-Italic.ttf",
    "IBMPlexMono-Regular.ttf": "ibmplexmono/IBMPlexMono-Regular.ttf",
    "IBMPlexMono-Medium.ttf": "ibmplexmono/IBMPlexMono-Medium.ttf",
    "IBMPlexSans-VF.ttf": "ibmplexsans/IBMPlexSans%5Bwdth,wght%5D.ttf",
}
FONTS = {
    "serif":  ("InstrumentSerif-Regular.ttf", None),
    "serifi": ("InstrumentSerif-Italic.ttf", None),
    "mono":   ("IBMPlexMono-Regular.ttf", None),
    "monom":  ("IBMPlexMono-Medium.ttf", None),
    "sans":   ("IBMPlexSans-VF.ttf", {"wght": 400, "wdth": 100}),
    "sansm":  ("IBMPlexSans-VF.ttf", {"wght": 560, "wdth": 100}),
}


def _fetch_fonts():
    import urllib.request
    os.makedirs(FONT_DIR, exist_ok=True)
    for name, path in FONT_URLS.items():
        dst = os.path.join(FONT_DIR, name)
        if not os.path.exists(dst):
            urllib.request.urlretrieve("https://raw.githubusercontent.com/google/fonts/main/ofl/" + path, dst)


@functools.lru_cache(None)
def _instance(key):
    path, axes = FONTS[key]
    f = TTFont(os.path.join(FONT_DIR, path))
    if axes: instancer.instantiateVariableFont(f, axes, inplace=True)
    buf = io.BytesIO(); f.save(buf)
    return buf.getvalue()


@functools.lru_cache(None)
def _metrics(key):
    f = TTFont(io.BytesIO(_instance(key)))
    return f.getBestCmap(), f["hmtx"].metrics, f["head"].unitsPerEm


def width(key, text, size, ls=0.0):
    cmap, hmtx, upm = _metrics(key)
    adv = sum(hmtx.get(cmap.get(ord(ch), ".notdef"), (500, 0))[0] for ch in text)
    return adv * size / upm + ls * max(len(text) - 1, 0)


def face(key, chars):
    f = TTFont(io.BytesIO(_instance(key)))
    o = subset.Options(); o.flavor = "woff2"; o.layout_features = ["kern", "liga"]
    s = subset.Subsetter(o); s.populate(text="".join(sorted(set(chars + " ")))); s.subset(f)
    buf = io.BytesIO(); f.flavor = "woff2"; f.save(buf)
    return (f"@font-face{{font-family:'{key}';src:url(data:font/woff2;base64,"
            f"{base64.b64encode(buf.getvalue()).decode()}) format('woff2')}}")


def wrap(key, text, size, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if width(key, t, size) <= maxw: cur = t
        else: lines.append(cur); cur = w
    return lines + [cur]


class SVG:
    def __init__(self, w, h, title):
        self.w, self.h, self.title = w, h, title
        self.body, self.css, self.defs, self.used = [], [], [], {}

    def add(self, s): self.body.append(s)

    def use(self, key, s): self.used[key] = self.used.get(key, "") + s

    def text(self, x, y, s, key="sans", size=16, fill=None, ls=0, anchor="start", extra=""):
        self.use(key, s)
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        l = f' letter-spacing="{ls}"' if ls else ""
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{key}" font-size="{size}" '
                 f'fill="{fill or C["ink"]}"{a}{l}{extra}>{escape(s)}</text>')

    def rich(self, x, y, parts, size=16, anchor="start"):
        """parts: (text, fontkey, colour). One line, mixed fonts."""
        out = []
        for s, key, col in parts:
            self.use(key, s)
            out.append(f'<tspan font-family="{key}" fill="{col}">{escape(s)}</tspan>')
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" xml:space="preserve"{a}>{"".join(out)}</text>')

    def save(self, name):
        fonts = "".join(face(k, v) for k, v in self.used.items())
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
               f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.title)}">'
               f'<title>{escape(self.title)}</title>'
               f'<style>{fonts}{"".join(dict.fromkeys(self.css))}'
               f'@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>'
               f'<defs>{"".join(self.defs)}</defs>{"".join(self.body)}</svg>')
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, name), "w") as fh: fh.write(svg)
        print(f"{name:24s} {len(svg)/1024:6.1f} KB")


# ------------------------------------------------------------------ page furniture
def sheet(s, grid=True):
    """Every figure sits on the same warm sheet: dot grid and printer's crop marks, no box."""
    s.defs.append(f'<pattern id="dg" width="24" height="24" patternUnits="userSpaceOnUse">'
                  f'<circle cx="1" cy="1" r="1" fill="{C["grid"]}"/></pattern>')
    s.add(f'<rect width="{s.w}" height="{s.h}" fill="{C["bg"]}"/>')
    if grid: s.add(f'<rect width="{s.w}" height="{s.h}" fill="url(#dg)"/>')
    m, L = 14, 18
    for cx, cy, dx, dy in [(m, m, 1, 1), (s.w - m, m, -1, 1), (m, s.h - m, 1, -1), (s.w - m, s.h - m, -1, -1)]:
        s.add(f'<path d="M{cx} {cy + dy * L}V{cy}H{cx + dx * L}" fill="none" stroke="{C["ink3"]}" stroke-width="1.2"/>')


def caption(s, x, y, fig, text, right=None):
    s.rich(x, y, [(fig + "  ", "monom", C["sig"]), (text, "mono", C["ink2"])], 14)
    if right: s.text(s.w - x, y, right, "mono", 13, C["ink3"], anchor="end")


def overline(s, x, y, txt, fill=None, anchor="start"):
    s.text(x, y, txt.upper(), "mono", 12, fill or C["ink3"], ls=2.4, anchor=anchor)


def pulse_dot(s, x, y, r=4):
    s.css.append("@keyframes pd{0%,100%{opacity:1}50%{opacity:.25}}.pd{animation:pd 1.8s ease-in-out infinite}")
    s.add(f'<circle class="pd" cx="{x}" cy="{y}" r="{r}" fill="{C["sig"]}"/>')


def hr(s, y, x0=40, x1=None):
    s.add(f'<line x1="{x0}" y1="{y}" x2="{x1 or s.w - 40}" y2="{y}" stroke="{C["rule"]}"/>')


# ------------------------------------------------------------------ hero: the reliability diagram
def hero():
    H = 600
    s = SVG(W, H, "Dyen Asif. I build machine learning that knows when it is wrong.")
    sheet(s)
    overline(s, 56, 74, "uncertainty · calibration · human in the loop")
    s.text(50, 178, "Dyen Asif", "serif", 112)
    for k, ln in enumerate(["I build machine learning that knows when it is wrong,",
                            "and hands the case to a person before it costs anyone."]):
        s.text(56, 232 + k * 31, ln, "sans", 21, C["ink2"])
    y0 = 320
    s.add(f'<line x1="56" y1="{y0 - 8}" x2="56" y2="{y0 + 112}" stroke="{C["sig"]}" stroke-width="2"/>')
    code = [
        [("def ", C["ink3"]), ("decide", C["ink"]), ("(case):", C["ink3"])],
        [("    if ", C["ink3"]), ("unsure", C["ink"]), ("(case) ", C["ink3"]), ("or ", C["ink3"]), ("risky", C["ink"]), ("(case):", C["ink3"])],
        [("        return ", C["ink3"]), ("ask_a_human", C["sig"]), ("(case)", C["ink3"])],
        [("    return ", C["ink3"]), ("predict", C["ink"]), ("(case)", C["ink3"])],
    ]
    for k, parts in enumerate(code):
        s.rich(76, y0 + 14 + k * 28, [(t, "mono", c) for t, c in parts], 17)
    s.rich(56, 520, [("BS Computer Science, FAST-NUCES", "sans", C["ink2"]), ("   /   ", "mono", C["rule"]),
                     ("Dean's List, Spring 2026", "sans", C["ink2"]), ("   /   ", "mono", C["rule"]),
                     ("Islamabad", "sans", C["ink2"])], 16)
    caption(s, 56, 564, "Fig. 0", "a researcher, drawn as a calibrated model")

    px, py, pw, ph = 760, 110, 380, 380
    pulse_dot(s, px + 5, 82)
    overline(s, px + 18, 86, "live · reliability diagram", C["ink2"])
    for k in range(5):
        g = k / 4; yy = py + ph - g * ph
        s.add(f'<line x1="{px}" y1="{yy:.0f}" x2="{px + pw}" y2="{yy:.0f}" stroke="{C["grid"]}"/>')
        s.text(px - 10, yy + 4, ["0", ".25", ".5", ".75", "1"][k], "mono", 11, C["ink3"], anchor="end")
    s.add(f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" fill="none" stroke="{C["rule"]}"/>')
    s.defs.append(f'<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
                  f'<rect width="6" height="6" fill="{C["sigbg"]}"/><line x1="0" y1="0" x2="0" y2="6" stroke="{C["sig"]}" stroke-width="2.4"/></pattern>')
    bins = 10; bw = pw / bins
    acc = [.06, .17, .27, .36, .47, .55, .62, .68, .74, .79]   # illustrative: overconfident at the top
    s.css.append(".rb{transform-box:fill-box;transform-origin:50% 100%;animation:rb 5s ease-in-out infinite}"
                 "@keyframes rb{0%,100%{transform:scaleY(1)}50%{transform:scaleY(.93)}}"
                 ".gp{animation:gp 5s ease-in-out infinite}@keyframes gp{0%,100%{opacity:.95}50%{opacity:.5}}")
    for i, a in enumerate(acc):
        conf = (i + .5) / bins
        x = px + i * bw + 3; w = bw - 6
        ya, yc = py + ph - a * ph, py + ph - conf * ph
        d = f"-{i * .45:.2f}s"
        s.add(f'<rect class="rb" style="animation-delay:{d}" x="{x:.1f}" y="{ya:.1f}" width="{w:.1f}" '
              f'height="{ph - (ya - py):.1f}" fill="#2e2724"/>')
        if conf - a > .04:
            s.add(f'<rect class="gp" style="animation-delay:{d}" x="{x:.1f}" y="{yc:.1f}" width="{w:.1f}" '
                  f'height="{ya - yc:.1f}" fill="url(#hatch)"/>')
    s.add(f'<line x1="{px}" y1="{py + ph}" x2="{px + pw}" y2="{py}" stroke="{C["ink2"]}" stroke-dasharray="4 5"/>')
    s.text(px + 12, py + 24, "perfectly calibrated  ↗", "mono", 11.5, C["ink3"])
    s.text(px + pw / 2, py + ph + 28, "confidence", "mono", 12.5, C["ink3"], anchor="middle")
    s.text(px - 34, py + ph / 2, "accuracy", "mono", 12.5, C["ink3"], anchor="middle",
           extra=f' transform="rotate(-90 {px - 34} {py + ph / 2})"')
    s.add(f'<rect x="{px}" y="{py + ph + 52}" width="14" height="14" fill="url(#hatch)"/>')
    s.text(px + 24, py + ph + 64, "the gap: sure, and wrong. where it should ask.", "sans", 14, C["ink2"])
    s.save("hero.svg")


# ------------------------------------------------------------------ Fig. 1: forest plot of real results
def findings():
    rows = [
        ("g", "skin lesion classification", "manuscript under peer review"),
        ("Unsafe auto-accepts removed", "12 of 12 matched configs", [("p", 43, "43%", None)], "Holm p = 0.003"),
        ("Extra labels it costs", "oracle queries", [("p", 9.1, "9.1%", None)], "F1 unchanged, p = 0.305"),
        ("High-risk cases caught", "decision-level ablation",
         [("q", 10.2, "random", "below"), ("q", 12.6, "uncertainty", "above"), ("p", 29.3, "both signals 29.3%", None)],
         "the signals catch different cases"),
        ("Missed melanomas rescued", "false negatives recovered",
         [("q", .62, "baseline 0.62%", "below"), ("p", 5.57, "5.57%", None)], "9x the baseline"),
        ("Out-of-distribution win rate", "14,885 ISIC-2019 images",
         [("q", 75.0, "melanoma safety 75%", "below"), ("p", 83.3, "accuracy 83.3%", None)], "12 matched pairs"),
        ("g", "antimicrobial resistance", "ICIC 2026, first author"),
        ("Gain recovered with 400 tests", "vs retraining on everything", [("r", (50, 77), "50 to 77%", None)],
         "19 to 31% of a year's isolates"),
        ("Resistant-as-susceptible cut", "uncertainty sampling, 800 tests", [("r", (33, 73), "33 to 73%", None)],
         "invisible to accuracy"),
        ("Rules that beat random", "165 paired comparisons", [("p", 0, "0 of 165", None)], "a negative result, reported"),
    ]
    rh, gh = 66, 56
    top = 112
    H = top + 8 + sum(gh if r[0] == "g" else rh for r in rows) + 76
    s = SVG(W, H, "Fig. 1, what the experiments found: 43% fewer unsafe auto-accepts in 12 of 12 configurations; "
                  "both signals catch 29.3% of high-risk cases; 400 tests recover 50 to 77% of the gain.")
    sheet(s)
    caption(s, 40, 58, "Fig. 1", "what the experiments found", "every number is from a submitted paper")
    ax0, ax1 = 400, 880
    X = lambda v: ax0 + (ax1 - ax0) * v / 100
    for t in (0, 25, 50, 75, 100):
        s.add(f'<line x1="{X(t)}" y1="{top}" x2="{X(t)}" y2="{H - 70}" stroke="{C["grid"]}" stroke-dasharray="2 4"/>')
        s.text(X(t), top - 12, f"{t}%", "mono", 11.5, C["ink3"], anchor="middle")
    s.css.append(f"@keyframes sw{{0%{{transform:translateX(0)}}100%{{transform:translateX({ax1 - ax0}px)}}}}"
                 ".sw{animation:sw 18s linear infinite}")
    s.use("serifi", "τ")
    s.add(f'<g class="sw"><line x1="{ax0}" y1="{top}" x2="{ax0}" y2="{H - 70}" stroke="{C["sig"]}" '
          f'stroke-opacity=".32" stroke-dasharray="6 6"/><text x="{ax0 + 6}" y="{H - 74}" font-family="serifi" '
          f'font-size="22" fill="{C["sig"]}" fill-opacity=".75">τ</text></g>')
    y = top + 8
    for r in rows:
        if r[0] == "g":
            s.text(40, y + 36, r[1], "serifi", 23)
            s.text(40 + width("serifi", r[1], 23) + 18, y + 35, r[2], "mono", 12.5, C["ink3"])
            y += gh; continue
        name, sub, marks, note = r
        mid = y + rh / 2
        s.text(40, mid - 2, name, "sansm", 16.5)
        s.text(40, mid + 18, sub, "mono", 12.5, C["ink3"])
        s.add(f'<line x1="{ax0}" y1="{mid}" x2="{ax1}" y2="{mid}" stroke="{C["rule"]}"/>')
        for kind, v, lab, pos in marks:
            if kind == "r":
                a, b = v
                s.add(f'<rect x="{X(a)}" y="{mid - 5}" width="{X(b) - X(a)}" height="10" rx="5" fill="{C["sig"]}"/>')
                s.text(X(b) + 12, mid + 5, lab, "monom", 14, C["sig2"])
            elif kind == "p":
                cx = X(v)
                s.add(f'<path d="M{cx} {mid - 8}L{cx + 8} {mid}L{cx} {mid + 8}L{cx - 8} {mid}Z" fill="{C["sig"]}"/>')
                s.text(cx + 14, mid + 5, lab, "monom", 14, C["sig2"])
            else:
                cx = X(v)
                s.add(f'<circle cx="{cx}" cy="{mid}" r="5" fill="{C["bg"]}" stroke="{C["model"]}" stroke-width="2"/>')
                s.text(cx, mid + (-12 if pos == "above" else 22), lab, "mono", 11.5, C["model"], anchor="middle")
        s.text(W - 40, mid + 5, note, "sans", 14, C["ink3"], anchor="end")
        y += rh
    ly = H - 34
    s.add(f'<path d="M48 {ly - 6}L55 {ly + 1}L48 {ly + 8}L41 {ly + 1}Z" fill="{C["sig"]}"/>')
    s.text(64, ly + 6, "result", "mono", 12.5, C["ink2"])
    s.add(f'<rect x="132" y="{ly - 3}" width="26" height="8" rx="4" fill="{C["sig"]}"/>')
    s.text(166, ly + 6, "reported range", "mono", 12.5, C["ink2"])
    s.add(f'<circle cx="306" cy="{ly + 1}" r="5" fill="{C["bg"]}" stroke="{C["model"]}" stroke-width="2"/>')
    s.text(318, ly + 6, "comparison", "mono", 12.5, C["ink2"])
    s.rich(W - 40, ly + 6, [("τ", "serifi", C["sig"]), ("  a threshold, sweeping", "mono", C["ink3"])], 13, anchor="end")
    s.save("findings.svg")


# ------------------------------------------------------------------ papers, as a reference list
def ref(fname, n, title, authors, line, status, filled, role):
    H = 230
    s = SVG(W, H, f"[{n}] {title}. {line} Status: {status}.")
    sheet(s, grid=False)
    s.text(40, 100, f"[{n}]", "serifi", 60, C["sig"])
    s.text(140, 80, title, "serif", 38)
    s.rich(142, 114, [(a, "sansm" if "Asif" in a else "sans", C["ink"] if "Asif" in a else C["ink3"]) for a in authors], 15)
    for k, ln in enumerate(wrap("sans", line, 17, 730)[:2]):
        s.text(142, 156 + k * 26, ln, "sans", 17, C["ink2"])
    tw = width("monom", status.upper(), 12.5, 2) + 32
    x = W - 40 - tw
    if filled:
        s.add(f'<rect x="{x:.0f}" y="52" width="{tw:.0f}" height="32" rx="16" fill="{C["sig"]}"/>')
        s.text(x + tw / 2, 73, status.upper(), "monom", 12.5, "#1b0b02", ls=2, anchor="middle")
    else:
        s.add(f'<rect x="{x:.0f}" y="52" width="{tw:.0f}" height="32" rx="16" fill="none" stroke="{C["sig"]}" stroke-dasharray="3 3"/>')
        s.text(x + tw / 2, 73, status.upper(), "monom", 12.5, C["sig2"], ls=2, anchor="middle")
    s.text(W - 40, 114, role, "mono", 13, C["ink3"], anchor="end")
    s.text(W - 40, 194, "read the code  →", "mono", 13.5, C["ink2"], anchor="end")
    s.save(fname)


# ------------------------------------------------------------------ Fig. 2: career as a training-loss curve
def training_log():
    H = 470
    s = SVG(W, H, "Fig. 2, learning curve: FAST-NUCES from 2024, AI intern 2025, TA and Dean's List 2026, "
                  "research assistant, DenseFusion, ICIC 2026 accepted.")
    sheet(s)
    caption(s, 40, 58, "Fig. 2", "learning curve", "still training")
    x0, x1, yt, yb = 80, 1120, 150, 370
    m0, m1 = 2024 * 12 + 7, 2026 * 12 + 11          # Aug 2024 .. Dec 2026
    X = lambda y, m: x0 + (x1 - x0) * ((y * 12 + m - 1) - m0) / (m1 - m0)
    rng = random.Random(4)
    pts = []
    for i in range(121):
        t = i / 120
        loss = .12 + .82 * math.exp(-2.4 * t) + .03 * math.sin(t * 38) * (1 - t) + rng.uniform(-.01, .01)
        pts.append((x0 + (x1 - x0) * t, yb - (yb - yt) * (1 - loss)))
    ly = lambda x: pts[min(int(round((x - x0) / (x1 - x0) * 120)), 120)][1]
    s.add(f'<line x1="{x0}" y1="{yb + 20}" x2="{x1}" y2="{yb + 20}" stroke="{C["rule"]}"/>')
    for (yy, mm, lab) in [(2024, 8, "aug 2024"), (2025, 1, "2025"), (2026, 1, "2026"), (2026, 11, "nov 2026")]:
        xx = X(yy, mm)
        s.add(f'<line x1="{xx}" y1="{yb + 16}" x2="{xx}" y2="{yb + 24}" stroke="{C["ink3"]}"/>')
        s.text(xx, yb + 44, lab, "mono", 12, C["ink3"], anchor="middle")
    path = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    s.add(f'<path d="{path} L{x1} {yb + 20} L{x0} {yb + 20}Z" fill="#1a1412"/>')
    s.add(f'<path d="{path}" fill="none" stroke="{C["ink2"]}" stroke-width="2"/>')
    for r, op in [(11, .18), (5, 1)]:
        s.add(f'<circle r="{r}" fill="{C["sig"]}" opacity="{op}"><animateMotion dur="14s" repeatCount="indefinite" path="{path}"/></circle>')
    events = [
        (2024, 8, "BS CS begins", "FAST-NUCES"),
        (2025, 5, "AI intern", "AI GenMat"),
        (2026, 2, "TA, Discrete Structures", "Dean's List that term"),
        (2026, 5, "Research assistant", "Quranic RAG"),
        (2026, 6, "ML intern", "DenseFusion"),
        (2026, 10, "Applied AI engineer", "DenseFusion"),
        (2026, 11, "ICIC 2026 accepted", "first author"),
    ]
    used = {}
    for yy, mm, a, b in events:
        xx = X(yy, mm); cy = ly(xx)
        hot = a.startswith("ICIC")
        wl = max(width("sansm", a, 14.5), width("mono", b, 12)) + 14
        anchor = "end" if xx + wl > x1 + 30 else "start"
        span = (xx - wl, xx + 4) if anchor == "end" else (xx - 4, xx + wl)
        for side, lvl in [("up", 0), ("up", 1), ("dn", 0), ("dn", 1), ("up", 2)]:
            if used.get((side, lvl), -1e9) < span[0]:
                used[(side, lvl)] = span[1]; break
        ty = (cy - 40 - lvl * 46) if side == "up" else (cy + 46 + lvl * 46)
        ty = max(ty, 96)
        s.add(f'<line x1="{xx}" y1="{cy}" x2="{xx}" y2="{ty + (20 if side == "up" else -18)}" '
              f'stroke="{C["rule"]}" stroke-dasharray="2 3"/>')
        s.add(f'<circle cx="{xx}" cy="{cy}" r="{5.5 if hot else 3.5}" fill="{C["sig"] if hot else C["ink"]}"/>')
        tx = xx + (6 if anchor == "start" else -6)
        s.text(tx, ty - 2, a, "sansm", 14.5, C["sig2"] if hot else C["ink"], anchor=anchor)
        s.text(tx, ty + 15, b, "mono", 12, C["ink3"], anchor=anchor)
    s.save("training-log.svg")


# ------------------------------------------------------------------ Fig. 3: builds as a triage queue
def triage():
    rows = [
        ("Casrion", "Select text in any app, press one key, and it lands in timestamped Markdown.", "shipped", "v1.0.8, win + mac"),
        ("LabWala", "Lab reports explained in English, Urdu or Punjabi, by text or voice. Never diagnoses.", "shipped", "hackathon build"),
        ("AwaazSaathi", "Voice-first farm helpline for button phones, with a human expert on every risky answer.", "prototype", "punjabi, urdu"),
        ("ISBGlyph", "Islamabad as a smart-city simulation. Graphs, heaps and hash tables by hand. Zero STL.", "coursework", "c++, sfml"),
        ("x86 platformer", "Four levels in pure Assembly, with its own memory management, collisions and sound.", "coursework", "masm x86"),
    ]
    rh = 80
    H = 128 + len(rows) * rh + 44
    s = SVG(W, H, "Fig. 3, builds: " + "; ".join(r[0] for r in rows))
    sheet(s)
    caption(s, 40, 58, "Fig. 3", "things I built, triaged", "github.com/DyneStein")
    for x, h in [(40, "case"), (116, "build"), (300, "what it does")]:
        overline(s, x, 108, h)
    overline(s, W - 40, 108, "decision", anchor="end")
    hr(s, 124)
    for k, (name, what, dec, meta) in enumerate(rows):
        y = 124 + k * rh; mid = y + rh / 2
        s.text(40, mid + 6, f"#{k + 1:02d}", "mono", 15, C["ink3"])
        s.text(116, mid + 6, name, "sansm", 18)
        ls = wrap("sans", what, 15.5, 560)[:2]
        for j, ln in enumerate(ls):
            s.text(300, mid + 6 + (j - (len(ls) - 1) / 2) * 22, ln, "sans", 15.5, C["ink2"])
        tw = width("monom", dec.upper(), 12, 2) + 28
        x = W - 40 - tw
        on = dec == "shipped"
        s.add(f'<rect x="{x:.0f}" y="{mid - 24}" width="{tw:.0f}" height="26" rx="13" '
              + (f'fill="{C["sig"]}"/>' if on else f'fill="none" stroke="{C["ink3"]}"/>'))
        s.text(x + tw / 2, mid - 6.5, dec.upper(), "monom", 12, "#1b0b02" if on else C["ink2"], ls=2, anchor="middle")
        s.text(W - 40, mid + 22, meta, "mono", 12, C["ink3"], anchor="end")
        hr(s, y + rh)
    s.save("triage.svg")


# ------------------------------------------------------------------ contact and the closing rule
def contact(fname, label, value):
    Wc, H = 592, 100
    s = SVG(Wc, H, f"{label}: {value}")
    sheet(s, grid=False)
    overline(s, 40, 42, label)
    s.text(40, 74, value, "sans", 20)
    s.text(Wc - 40, 74, "→", "sans", 22, C["sig"], anchor="end")
    s.save(fname)


def colophon():
    H = 130
    s = SVG(W, H, "Uncertainty is information.")
    x0, x1, y = 40, W - 40, 50
    s.add(f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="#3a322e"/>')
    for i in range(101):
        xx = x0 + (x1 - x0) * i / 100
        s.add(f'<line x1="{xx:.1f}" y1="{y}" x2="{xx:.1f}" y2="{y - (14 if i % 10 == 0 else 6)}" stroke="#3a322e"/>')
        if i % 10 == 0: s.text(xx, y + 20, f"{i / 100:.1f}", "mono", 11, "#6b625b", anchor="middle")
    s.css.append(f"@keyframes cm{{0%,100%{{transform:translateX(0)}}50%{{transform:translateX(-{(x1 - x0) * .2:.0f}px)}}}}"
                 ".cm{animation:cm 9s ease-in-out infinite}")
    xm = x0 + (x1 - x0) * .91
    s.add(f'<g class="cm"><path d="M{xm} {y - 2}l-7 -12h14z" fill="{C["sig"]}"/></g>')
    s.text(x0, y + 62, "uncertainty is information", "serifi", 24, "#8a8078")
    s.text(x1, y + 62, "dyen asif · 2026", "mono", 12.5, "#6b625b", anchor="end")
    s.save("colophon.svg")


if __name__ == "__main__":
    _fetch_fonts()
    if os.path.isdir(OUT):
        for old in os.listdir(OUT): os.remove(os.path.join(OUT, old))
    hero()
    findings()
    ref("ref-1.svg", 1, "Risk-Aware Active Learning for Skin Lesions",
        ["L. Noor, ", "M. D. Asif", ", H. Ramzan, A. Atiq, M. A. Saeed, A. Jamil, A. Din"],
        "A clinician gets the case when the model is unsure, or when a separate risk head says it may be a missed melanoma.",
        "under peer review", False, "second author of seven")
    ref("ref-2.svg", 2, "Cost and Safety of Labels for AMR Prediction",
        ["M. D. Asif", ", H. Mastoor, M. Shahbaz"],
        "1,540 retraining simulations on clinical spectra from four hospitals. No acquisition rule beat random, so I measured cost and safety instead.",
        "accepted · icic 2026", True, "first author")
    ref("ref-3.svg", 3, "Hallucination-Free RAG for Quranic QA",
        ["M. D. Asif", ", with L. Noor (supervisor) and team, FAST-NUCES"],
        "Classical Arabic question answering that has to cite its source. I own the evaluation: retrieval metrics, a knowledge-graph guardrail, eight ablations.",
        "in progress", False, "research assistant")
    training_log()
    triage()
    contact("contact-email.svg", "email", "mdyenasif@gmail.com")
    contact("contact-linkedin.svg", "linkedin", "in/dynestein")
    colophon()
