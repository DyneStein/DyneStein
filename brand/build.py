"""Builds every SVG on the DyneStein profile from one set of brand tokens.

Run:  python brand/build.py     (needs fonttools + brotli; fonts download on first run)
Out:  assets/*.svg

The brand is "confidence under an aurora". The hero is the night sky over the Margalla
Hills with live aurora curtains; below it, his research is drawn as figures: a forest plot
of real results with real intervals, papers as a reference list, a learning curve, and
builds as a triage queue.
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
    "instr":  ("InstrumentSerif-Regular.ttf", None),
    "instri": ("InstrumentSerif-Italic.ttf", None),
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
def sheet(s, grid=True, glow=True):
    """Every figure sits on the same warm sheet: dot grid, printer's crop marks, and a faint
    aurora glow bleeding in from the top right, so the whole page reads as one night sky."""
    s.defs.append(f'<pattern id="dg" width="24" height="24" patternUnits="userSpaceOnUse">'
                  f'<circle cx="1" cy="1" r="1" fill="{C["grid"]}"/></pattern>')
    s.add(f'<rect width="{s.w}" height="{s.h}" fill="{C["bg"]}"/>')
    if glow:
        s.defs.append('<radialGradient id="sg" cx="1" cy="0" r="1"><stop offset="0" stop-color="#ff6a1a" stop-opacity=".13"/>'
                      '<stop offset=".45" stop-color="#ff4d6d" stop-opacity=".04"/><stop offset="1" stop-color="#ff4d6d" stop-opacity="0"/></radialGradient>')
        s.add(f'<rect x="{s.w * .45:.0f}" y="0" width="{s.w * .55:.0f}" height="{min(s.h, 420)}" fill="url(#sg)"/>')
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


def pill(s, x_end, y, txt, filled, size=12.5):
    tw = width("monom", txt.upper(), size, 2) + 32
    x = x_end - tw
    if filled:
        s.add(f'<rect x="{x:.0f}" y="{y}" width="{tw:.0f}" height="32" rx="16" fill="{C["sig"]}"/>')
        s.text(x + tw / 2, y + 21, txt.upper(), "monom", size, "#1b0b02", ls=2, anchor="middle")
    else:
        s.add(f'<rect x="{x:.0f}" y="{y}" width="{tw:.0f}" height="32" rx="16" fill="#120d0b" fill-opacity=".6" '
              f'stroke="{C["sig"]}" stroke-dasharray="3 3"/>')
        s.text(x + tw / 2, y + 21, txt.upper(), "monom", size, C["sig2"], ls=2, anchor="middle")


# ------------------------------------------------------------------ hero: aurora over the Margalla Hills
def _ribbon(W_, base, amp, lam, thick, phase, rise):
    """A closed aurora curtain: bright lower hem, tall fading rays above it. Same point count
    for every phase, so SMIL can morph between them."""
    xs = [x for x in range(-60, W_ + 61, 30)]
    top, bot = [], []
    for x in xs:
        u = x / W_
        c = base + amp * math.sin(2 * math.pi * u * lam + phase) + amp * .45 * math.sin(2 * math.pi * u * lam * 2.3 + phase * 1.7)
        t = thick * (.75 + .25 * math.sin(2 * math.pi * u * 1.6 + phase * .8))
        top.append((x, c - t * rise)); bot.append((x, c + t * .35))
    pts = top + bot[::-1]
    return "M" + " L".join(f"{x:.0f} {y:.0f}" for x, y in pts) + "Z"


def hero():
    H = 640
    s = SVG(W, H, "Dyen Asif. Trustworthy machine learning: models that know when they are wrong. "
                  "Two papers accepted at ICIC 2026, one under review, one preprint. Dean's List, Spring 2026. Islamabad.")
    s.defs.append('<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#070506"/>'
                  '<stop offset=".6" stop-color="#140c0a"/><stop offset="1" stop-color="#1c100b"/></linearGradient>')
    s.add(f'<rect width="{W}" height="{H}" fill="url(#sky)"/>')
    # stars
    rng = random.Random(11)
    s.css.append("@keyframes tw{0%,100%{opacity:.85}50%{opacity:.15}}.tw{animation:tw 4s ease-in-out infinite}")
    for i in range(90):
        x, y = rng.uniform(20, W - 20), rng.uniform(16, 360)
        s.add(f'<circle class="tw" style="animation-delay:-{rng.uniform(0, 4):.2f}s" cx="{x:.0f}" cy="{y:.0f}" '
              f'r="{rng.choice([.6, .8, 1, 1.3]):.1f}" fill="#fff4ea"/>')
    # aurora curtains
    s.defs.append('<filter id="soft" x="-10%" y="-60%" width="120%" height="220%"><feGaussianBlur stdDeviation="16"/></filter>'
                  '<filter id="haze" x="-10%" y="-60%" width="120%" height="220%"><feGaussianBlur stdDeviation="38"/></filter>'
                  '<filter id="mk" x="-10%" y="-60%" width="120%" height="220%"><feGaussianBlur stdDeviation="9"/></filter>'
                  '<pattern id="rays" width="7" height="10" patternUnits="userSpaceOnUse">'
                  '<rect x="0" width="2.2" height="10" fill="#fff"/></pattern>')
    curtains = [  # (base, amp, waves, thickness, rise, dur, colours bottom->top)
        (250, 34, 1.3, 58, 2.6, 26, ("#ffd27a", "#ff7a1a", "#ff4d6d")),
        (190, 26, 1.9, 40, 2.9, 34, ("#ffb347", "#ff4d6d", "#b0306b")),
        (300, 22, 2.6, 30, 2.0, 21, ("#fff0c2", "#ffa040", "#ff6a1a")),
    ]
    for k, (base, amp, lam, th, rise, dur, cols) in enumerate(curtains):
        frames = [_ribbon(W, base, amp, lam, th, ph, rise) for ph in (0, 1.6, 3.4, 5.0)]
        vals = ";".join(frames + [frames[0]])
        y0, y1 = base - th * rise - amp * 1.5, base + th * .5 + amp * 1.5
        s.defs.append(f'<linearGradient id="ag{k}" gradientUnits="userSpaceOnUse" x1="0" y1="{y1:.0f}" x2="0" y2="{y0:.0f}">'
                      f'<stop offset="0" stop-color="{cols[0]}" stop-opacity="0"/>'
                      f'<stop offset=".22" stop-color="{cols[0]}" stop-opacity=".95"/>'
                      f'<stop offset=".45" stop-color="{cols[1]}" stop-opacity=".6"/>'
                      f'<stop offset=".8" stop-color="{cols[2]}" stop-opacity=".18"/>'
                      f'<stop offset="1" stop-color="{cols[2]}" stop-opacity="0"/></linearGradient>')
        anim = f'<animate attributeName="d" dur="{dur}s" repeatCount="indefinite" values="{vals}" calcMode="spline" ' \
               f'keyTimes="0;.25;.5;.75;1" keySplines=".45 0 .55 1;.45 0 .55 1;.45 0 .55 1;.45 0 .55 1"/>'
        s.defs.append(f'<mask id="am{k}" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}">'
                      f'<path d="{frames[0]}" fill="#fff" filter="url(#mk)">{anim}</path></mask>')
        s.add(f'<g style="mix-blend-mode:screen">'
              f'<path d="{frames[0]}" fill="url(#ag{k})" filter="url(#haze)" opacity=".32">{anim}</path>'
              f'<path d="{frames[0]}" fill="url(#ag{k})" filter="url(#soft)" opacity=".72">{anim}</path>'
              f'<rect width="{W}" height="{H}" fill="url(#rays)" mask="url(#am{k})" opacity=".16"/></g>')
    # the Margalla Hills, as the ridge reads from Islamabad: rising west to east
    ridge = []
    rr = random.Random(5)
    for i in range(0, W + 41, 40):
        u = i / W
        y = 432 - 60 * u - 26 * math.sin(u * 7.5 + .6) - 14 * math.sin(u * 19 + 2) + rr.uniform(-5, 5)
        ridge.append((i, y))
    rp = "M0 " + f"{ridge[0][1]:.0f} " + " ".join(f"L{x} {y:.0f}" for x, y in ridge) + f" L{W} {H} L0 {H}Z"
    s.defs.append('<linearGradient id="rim" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ff6a1a" stop-opacity=".15"/>'
                  '<stop offset=".5" stop-color="#ffb347" stop-opacity=".55"/><stop offset="1" stop-color="#ff4d6d" stop-opacity=".25"/></linearGradient>'
                  '<linearGradient id="land" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0f0a09"/>'
                  '<stop offset="1" stop-color="#0a0707"/></linearGradient>')
    s.add(f'<path d="{rp}" fill="url(#land)"/>')
    s.add(f'<path d="M0 {ridge[0][1]:.0f} ' + " ".join(f"L{x} {y:.0f}" for x, y in ridge) +
          '" fill="none" stroke="url(#rim)" stroke-width="1.6"/>')
    # furniture
    m, L = 14, 18
    for cx, cy, dx, dy in [(m, m, 1, 1), (W - m, m, -1, 1), (m, H - m, 1, -1), (W - m, H - m, -1, -1)]:
        s.add(f'<path d="M{cx} {cy + dy * L}V{cy}H{cx + dx * L}" fill="none" stroke="#5a4e46" stroke-width="1.2"/>')
    pulse_dot(s, 50, 52)
    overline(s, 64, 56, "33.68° N  73.04° E  ·  islamabad", "#c9b9ab")
    overline(s, W - 48, 56, "trustworthy ml  ·  uncertainty  ·  calibration", "#8f8177", anchor="end")
    # identity, on the hills
    s.text(44, 530, "Dyen Asif", "instr", 100)
    s.text(50, 574, "I build machine learning that knows when it is wrong,", "sans", 20, C["ink2"])
    s.text(50, 602, "and hands the case to a person before it costs anyone.", "sans", 20, C["ink2"])
    pill(s, W - 48, 476, "2 papers accepted · icic 2026", True)
    pill(s, W - 48, 518, "1 under review · 1 preprint", False)
    pill(s, W - 48, 560, "dean's list · spring 2026", False)
    s.save("hero.svg")


# ------------------------------------------------------------------ Fig. 1: forest plot of real results
def findings():
    rows = [
        ("g", "antimicrobial resistance", "ICIC 2026, first author"),
        ("Gain recovered with 400 tests", "vs retraining on everything", [("r", (50, 77), "50 to 77%", None)],
         "19 to 31% of a year's isolates"),
        ("Resistant-as-susceptible cut", "uncertainty sampling, 800 tests", [("r", (33, 73), "33 to 73%", None)],
         "invisible to accuracy"),
        ("Rules that beat random", "165 paired comparisons", [("p", 0, "0 of 165", None)], "a negative result, reported"),
        ("g", "qur'anic question answering", "ICIC 2026, third of six"),
        ("Recall@10 against its ceiling", "AyaTEC benchmark",
         [("q", 79.82, "ceiling 0.798", "below"), ("p", 15.87, "0.159", None)], "about a fifth of what is reachable"),
        ("One search setting, ef", "HNSW query parameter", [("p", 18.9, "+18.9% recall@10", None)],
         "and it was recorded inconsistently"),
        ("Similarity as an answerability signal", "ROC AUC, 95% CI", [("ci", (52.5, 63.4, 74.4), "0.634", None)],
         "a weak signal for when to abstain"),
        ("Abstention gate refusals", "at a high-rejection threshold",
         [("q", 97.0, "unanswerable 97%", "below"), ("p", 88.3, "answerable 88.3%", "left")], "it refuses almost everything"),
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
        ("g", "llm unlearning and model merging", "preprint, first author"),
        ("Forgotten answers back after one merge", "TOFU, five released 1B checkpoints", [("r", (13, 60), "13 to 60%", None)],
         "no data, no training"),
        ("Removed cyber knowledge restored", "WMDP-cyber, RMU, Llama-3.2-3B", [("r", (74, 92), "74 to 92%", None)],
         "MMLU kept"),
    ]
    rh, gh = 64, 56
    top = 112
    H = top + 8 + sum(gh if r[0] == "g" else rh for r in rows) + 76
    s = SVG(W, H, "Fig. 1, what the experiments found. AMR (ICIC 2026): 400 tests recover 50 to 77% of the gain. "
                  "Qur'anic QA (ICIC 2026): Recall@10 0.159 against a ceiling of 0.798; answerability AUC 0.634. "
                  "Skin lesions: 43% fewer unsafe auto-accepts in 12 of 12 configurations. "
                  "LLM unlearning (preprint): one merge restores 74 to 92% of the removed cyber knowledge.")
    sheet(s)
    caption(s, 40, 58, "Fig. 1", "what the experiments found", "every number is from a paper")
    ax0, ax1 = 420, 880
    X = lambda v: ax0 + (ax1 - ax0) * v / 100
    for t in (0, 25, 50, 75, 100):
        s.add(f'<line x1="{X(t)}" y1="{top}" x2="{X(t)}" y2="{H - 70}" stroke="{C["grid"]}" stroke-dasharray="2 4"/>')
        s.text(X(t), top - 12, f"{t}%", "mono", 11.5, C["ink3"], anchor="middle")
    s.css.append(f"@keyframes sw{{0%{{transform:translateX(0)}}100%{{transform:translateX({ax1 - ax0}px)}}}}"
                 ".sw{animation:sw 20s linear infinite}")
    s.use("instri", "τ")
    s.add(f'<g class="sw"><line x1="{ax0}" y1="{top}" x2="{ax0}" y2="{H - 70}" stroke="{C["sig"]}" '
          f'stroke-opacity=".32" stroke-dasharray="6 6"/><text x="{ax0 + 6}" y="{H - 74}" font-family="instri" '
          f'font-size="22" fill="{C["sig"]}" fill-opacity=".75">τ</text></g>')
    y = top + 8
    for r in rows:
        if r[0] == "g":
            s.text(40, y + 36, r[1], "instri", 23)
            s.text(40 + width("instri", r[1], 23) + 18, y + 35, r[2], "mono", 12.5, C["ink3"])
            y += gh; continue
        name, sub, marks, note = r
        mid = y + rh / 2
        s.text(40, mid - 2, name, "sansm", 16)
        s.text(40, mid + 18, sub, "mono", 12.5, C["ink3"])
        s.add(f'<line x1="{ax0}" y1="{mid}" x2="{ax1}" y2="{mid}" stroke="{C["rule"]}"/>')
        for kind, v, lab, pos in marks:
            if kind == "r":
                a, b = v
                s.add(f'<rect x="{X(a)}" y="{mid - 5}" width="{X(b) - X(a)}" height="10" rx="5" fill="{C["sig"]}"/>')
                s.text(X(b) + 12, mid + 5, lab, "monom", 14, C["sig2"])
            elif kind == "ci":
                a, p, b = v
                s.add(f'<line x1="{X(a)}" y1="{mid}" x2="{X(b)}" y2="{mid}" stroke="{C["sig"]}" stroke-width="2.5"/>'
                      f'<line x1="{X(a)}" y1="{mid - 7}" x2="{X(a)}" y2="{mid + 7}" stroke="{C["sig"]}" stroke-width="2"/>'
                      f'<line x1="{X(b)}" y1="{mid - 7}" x2="{X(b)}" y2="{mid + 7}" stroke="{C["sig"]}" stroke-width="2"/>')
                cx = X(p)
                s.add(f'<path d="M{cx} {mid - 8}L{cx + 8} {mid}L{cx} {mid + 8}L{cx - 8} {mid}Z" fill="{C["sig"]}"/>')
                s.text(X(b) + 12, mid + 5, lab, "monom", 14, C["sig2"])
                s.text(X(a), mid + 24, f"{a / 100:.3f}", "mono", 11, C["model"], anchor="middle")
                s.text(X(b), mid + 24, f"{b / 100:.3f}", "mono", 11, C["model"], anchor="middle")
            elif kind == "p":
                cx = X(v)
                s.add(f'<path d="M{cx} {mid - 8}L{cx + 8} {mid}L{cx} {mid + 8}L{cx - 8} {mid}Z" fill="{C["sig"]}"/>')
                if pos == "left": s.text(cx - 14, mid + 5, lab, "monom", 14, C["sig2"], anchor="end")
                else: s.text(cx + 14, mid + 5, lab, "monom", 14, C["sig2"])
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
    s.add(f'<line x1="300" y1="{ly + 1}" x2="330" y2="{ly + 1}" stroke="{C["sig"]}" stroke-width="2.5"/>'
          f'<line x1="300" y1="{ly - 5}" x2="300" y2="{ly + 7}" stroke="{C["sig"]}" stroke-width="2"/>'
          f'<line x1="330" y1="{ly - 5}" x2="330" y2="{ly + 7}" stroke="{C["sig"]}" stroke-width="2"/>')
    s.text(340, ly + 6, "95% interval", "mono", 12.5, C["ink2"])
    s.add(f'<circle cx="460" cy="{ly + 1}" r="5" fill="{C["bg"]}" stroke="{C["model"]}" stroke-width="2"/>')
    s.text(472, ly + 6, "comparison", "mono", 12.5, C["ink2"])
    s.rich(W - 40, ly + 6, [("τ", "instri", C["sig"]), ("  a threshold, sweeping", "mono", C["ink3"])], 13, anchor="end")
    s.save("findings.svg")


# ------------------------------------------------------------------ papers, as a reference list
def ref(fname, n, title, authors, line, status, filled, role, cta="read the code  →"):
    H = 230
    s = SVG(W, H, f"[{n}] {title}. {''.join(authors)}. {line} Status: {status}.")
    sheet(s, grid=False)
    s.text(40, 100, f"[{n}]", "instri", 60, C["sig"])
    room = W - 140 - 40 - (width("monom", status.upper(), 12.5, 2) + 32) - 40
    tsize = 38
    while width("instr", title, tsize) * 1.12 > room and tsize > 24: tsize -= 1
    s.text(140, 80, title, "instr", tsize)
    s.rich(142, 114, [(a, "sansm" if "Asif" in a else "sans", C["ink"] if "Asif" in a else C["ink3"]) for a in authors], 15)
    for k, ln in enumerate(wrap("sans", line, 17, 740)[:2]):
        s.text(142, 156 + k * 26, ln, "sans", 17, C["ink2"])
    pill(s, W - 40, 52, status, filled)
    s.text(W - 40, 114, role, "mono", 13, C["ink3"], anchor="end")
    s.text(W - 40, 194, cta, "mono", 13.5, C["ink2"], anchor="end")
    s.save(fname)


# ------------------------------------------------------------------ Fig. 2: the learning curve
def training_log():
    H = 470
    s = SVG(W, H, "Fig. 2, learning curve: FAST-NUCES from 2024, AI intern 2025, TA and Dean's List 2026, "
                  "research assistant, DenseFusion, two papers accepted at ICIC 2026.")
    sheet(s)
    caption(s, 40, 58, "Fig. 2", "learning curve", "still training")
    x0, x1, yt, yb = 80, 1120, 150, 370
    m0, m1 = 2024 * 12 + 7, 2026 * 12 + 11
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
    s.defs.append('<linearGradient id="lf" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff6a1a" stop-opacity=".16"/>'
                  '<stop offset="1" stop-color="#ff6a1a" stop-opacity="0"/></linearGradient>')
    s.add(f'<path d="{path} L{x1} {yb + 20} L{x0} {yb + 20}Z" fill="url(#lf)"/>')
    s.add(f'<path d="{path}" fill="none" stroke="{C["ink2"]}" stroke-width="2"/>')
    for r, op in [(12, .2), (5, 1)]:
        s.add(f'<circle r="{r}" fill="{C["sig"]}" opacity="{op}"><animateMotion dur="14s" repeatCount="indefinite" path="{path}"/></circle>')
    events = [
        (2024, 8, "BS CS begins", "FAST-NUCES"),
        (2025, 5, "AI intern", "AI GenMat"),
        (2026, 2, "TA, Discrete Structures", "Dean's List that term"),
        (2026, 5, "Research assistant", "Qur'anic RAG"),
        (2026, 6, "ML intern", "DenseFusion"),
        (2026, 10, "Applied AI engineer", "DenseFusion"),
        (2026, 11, "2 papers accepted", "ICIC 2026"),
    ]
    used = {}
    for yy, mm, a, b in events:
        xx = X(yy, mm); cy = ly(xx)
        hot = b.startswith("ICIC")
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


# ------------------------------------------------------------------ contact and the closing ridge
def contact(fname, label, value):
    Wc, H = 592, 100
    s = SVG(Wc, H, f"{label}: {value}")
    sheet(s, grid=False)
    overline(s, 40, 42, label)
    s.text(40, 74, value, "sans", 20)
    s.text(Wc - 40, 74, "→", "sans", 22, C["sig"], anchor="end")
    s.save(fname)


def colophon():
    """The hills again, small, with the last of the aurora behind them."""
    H = 170
    s = SVG(W, H, "Uncertainty is information.")
    s.defs.append('<radialGradient id="cg" cx=".7" cy="1" r=".7"><stop offset="0" stop-color="#ff6a1a" stop-opacity=".35"/>'
                  '<stop offset=".5" stop-color="#ff4d6d" stop-opacity=".08"/><stop offset="1" stop-color="#ff4d6d" stop-opacity="0"/></radialGradient>')
    s.css.append("@keyframes cb{0%,100%{opacity:.7}50%{opacity:1}}.cb{animation:cb 7s ease-in-out infinite}")
    s.add(f'<rect class="cb" width="{W}" height="{H}" fill="url(#cg)"/>')
    rr = random.Random(5); pts = []
    for i in range(0, W + 41, 40):
        u = i / W
        pts.append((i, 150 - 26 * u - 12 * math.sin(u * 7.5 + .6) - 6 * math.sin(u * 19 + 2) + rr.uniform(-2, 2)))
    s.add(f'<path d="M0 {pts[0][1]:.0f} ' + " ".join(f"L{x} {y:.0f}" for x, y in pts) + f' L{W} {H} L0 {H}Z" fill="#0d1117"/>')
    s.add(f'<path d="M0 {pts[0][1]:.0f} ' + " ".join(f"L{x} {y:.0f}" for x, y in pts) +
          '" fill="none" stroke="#ff8a3d" stroke-opacity=".45" stroke-width="1.4"/>')
    s.text(40, 60, "uncertainty is information", "instri", 26, "#a39488")
    s.text(W - 40, 58, "dyen asif · islamabad · 2026", "mono", 12.5, "#6b625b", anchor="end")
    s.save("colophon.svg")


if __name__ == "__main__":
    _fetch_fonts()
    if os.path.isdir(OUT):
        for old in os.listdir(OUT): os.remove(os.path.join(OUT, old))
    hero()
    findings()
    ref("ref-1.svg", 1, "Cost and Safety of Labels for AMR Prediction",
        ["M. D. Asif", ", H. Mastoor, M. Shahbaz"],
        "1,540 retraining simulations on clinical spectra from four hospitals. No acquisition rule beat random, so I measured cost and safety instead.",
        "accepted · icic 2026", True, "first author")
    ref("ref-2.svg", 2, "Retrieval and Grounding in Qur’anic Question Answering",
        ["L. Noor, R. Maryam, ", "M. D. Asif", ", M. A. Saeed, A. Jamil, A. A. Hameed"],
        "An empirical audit of an Arabic RAG pipeline. A verse citation is not proof that the answer is grounded, so we measured each step.",
        "accepted · icic 2026", True, "third author of six")
    ref("ref-3.svg", 3, "Risk-Aware Active Learning for Skin Lesions",
        ["L. Noor, ", "M. D. Asif", ", H. Ramzan, A. Atiq, M. A. Saeed, A. Jamil, A. Din"],
        "A clinician gets the case when the model is unsure, or when a separate risk head says it may be a missed melanoma.",
        "under peer review", False, "second author of seven")
    ref("ref-4.svg", 4, "Model Merging Brings Back Knowledge Removed by LLM Unlearning",
        ["M. D. Asif", ", E. Aslam, H. Mastoor, M. Shahbaz"],
        "One ordinary weight-averaging merge undoes 74 to 92% of what RMU removed on WMDP-cyber. Unlearning should be tested against merging.",
        "preprint · zenodo", False, "first author", "read the preprint  →")
    training_log()
    triage()
    contact("contact-email.svg", "email", "mdyenasif@gmail.com")
    contact("contact-linkedin.svg", "linkedin", "in/dynestein")
    colophon()
