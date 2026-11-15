"""Builds every SVG on the DyneStein profile from one set of brand tokens.

Run:  python brand/build.py      (needs fonttools + brotli; fonts are downloaded on first run)
Out:  assets/*.svg

Brand: ember on charcoal. A live pixel fire band, a handwritten name, mono labels,
Inter for reading. Fonts are subset and embedded so GitHub renders them exactly.
"""
import base64, functools, io, math, os, random
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT, "brand", "fonts")
OUT = os.path.join(ROOT, "assets")

# ---------------------------------------------------------------- tokens
C = dict(
    card="#111112", panel="#0b0b0c", line="#26252a", hair="#1d1c21",
    ink="#efe9e1", ink2="#a7a09a", ink3="#6f6a65",
    ember="#ff7a1a", ember2="#ffb066", btn_ink="#1a0b03",
)
# fire ramp, cold to hot. index 0 unused
RAMP = ["#000000", "#2a0d05", "#4a1606", "#7a2307", "#ad3609", "#dc4f0c",
        "#f7711a", "#ff9a3c", "#ffc27a", "#ffe6c2"]

FONTS = {
    "hand":  ("Caveat.ttf", {"wght": 700}),
    "mono":  ("JetBrainsMono.ttf", {"wght": 400}),
    "monob": ("JetBrainsMono.ttf", {"wght": 600}),
    "sans":  ("Inter.ttf", {"opsz": 16, "wght": 400}),
    "sansb": ("Inter.ttf", {"opsz": 32, "wght": 600}),
}


FONT_URLS = {  # Google Fonts, SIL Open Font License
    "Caveat.ttf": "caveat/Caveat%5Bwght%5D.ttf",
    "JetBrainsMono.ttf": "jetbrainsmono/JetBrainsMono%5Bwght%5D.ttf",
    "Inter.ttf": "inter/Inter%5Bopsz,wght%5D.ttf",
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
    instancer.instantiateVariableFont(f, axes, inplace=True)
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
    opts = subset.Options(); opts.flavor = "woff2"; opts.layout_features = ["kern", "liga", "calt"]
    s = subset.Subsetter(opts); s.populate(text="".join(sorted(set(chars + " ")))); s.subset(f)
    buf = io.BytesIO(); f.flavor = "woff2"; f.save(buf)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:'{key}';src:url(data:font/woff2;base64,{b64}) format('woff2')}}"


def wrap(key, text, size, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if width(key, t, size) <= maxw: cur = t
        else: lines.append(cur); cur = w
    return lines + [cur]


# ---------------------------------------------------------------- svg canvas
class SVG:
    def __init__(self, w, h, title):
        self.w, self.h, self.title = w, h, title
        self.body, self.css, self.used, self.defs = [], [], {}, []
        self._fire_shared = False

    def add(self, s): self.body.append(s)

    def text(self, x, y, s, key="sans", size=16, fill=None, ls=0, anchor="start", extra=""):
        self.used[key] = self.used.get(key, "") + s
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        l = f' letter-spacing="{ls}"' if ls else ""
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{key}" font-size="{size}" '
                 f'fill="{fill or C["ink"]}"{a}{l}{extra}>{escape(s)}</text>')

    def spans(self, x, y, parts, key="mono", size=15):
        """parts: list of (text, colour). One line of syntax-coloured code."""
        out = []
        for s, col in parts:
            self.used[key] = self.used.get(key, "") + s
            out.append(f'<tspan fill="{col}">{escape(s)}</tspan>')
        self.add(f'<text x="{x}" y="{y}" font-family="{key}" font-size="{size}" xml:space="preserve">{"".join(out)}</text>')

    def render(self):
        fonts = "".join(face(k, v) for k, v in self.used.items())
        css = fonts + "".join(self.css)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.title)}">'
                f'<title>{escape(self.title)}</title><style>{css}</style>'
                f'<defs>{"".join(self.defs)}</defs>{"".join(self.body)}</svg>')

    def save(self, name):
        os.makedirs(OUT, exist_ok=True)
        p = os.path.join(OUT, name)
        with open(p, "w") as fh: fh.write(self.render())
        print(f"{name:28s} {os.path.getsize(p)/1024:6.1f} KB")


# ---------------------------------------------------------------- the fire
def fire_css(svg):
    if svg._fire_shared: return
    svg._fire_shared = True
    # each heat level flickers one step hotter and one step cooler, in hard pixel steps
    for L in range(1, 10):
        a, b, c = RAMP[max(L - 1, 1)], RAMP[L], RAMP[min(L + 1, 9)]
        svg.css.append(f"@keyframes k{L}{{0%{{fill:{b}}}30%{{fill:{c}}}55%{{fill:{b}}}80%{{fill:{a}}}100%{{fill:{b}}}}}"
                       f".l{L}{{fill:{b};animation:k{L} 3.6s steps(1,end) infinite}}")
    for p in range(16):
        svg.css.append(f".d{p}{{animation-delay:-{p * 3.6 / 16:.3f}s}}")
    svg.css.append("@media (prefers-reduced-motion:reduce){*{animation:none!important}}")


def fire(svg, gid, x, y, w, h, cell, seed, mode="band", scroll=True, period_s=48, gap=0, strength=1.0):
    """Pixel heat field. mode='band': a drifting ribbon of flame (hero).
    mode='floor': flames rising from the bottom edge (cards, footer).
    Field is periodic in x, drawn twice and scrolled one cell per step, so it loops forever."""
    fire_css(svg)
    rng = random.Random(seed)
    cols, rows = int(w // cell), int(h // cell)
    TAU = 2 * math.pi
    ph = [rng.uniform(0, TAU) for _ in range(8)]
    hot = [(rng.uniform(0, cols), rng.uniform(rows * .3, rows * .7), rng.uniform(4, 9)) for _ in range(4)]

    def heat(i, j):
        u = i / cols
        if mode == "band":
            c = rows * .52 + rows * .16 * math.sin(TAU * 2 * u + ph[0]) + rows * .08 * math.sin(TAU * 5 * u + ph[1])
            t = rows * (.22 + .07 * math.sin(TAU * 3 * u + ph[2]))
            v = 1 - abs(j - c) / t
            for hi, hj, hw in hot:
                di = min(abs(i - hi), cols - abs(i - hi))
                v += .55 * math.exp(-(di / hw) ** 2 - ((j - c) / 1.3) ** 2)
        else:
            top = rows * (.50 + .22 * math.sin(TAU * 3 * u + ph[0]) + .14 * math.sin(TAU * 7 * u + ph[1]) + .08 * math.sin(TAU * 13 * u + ph[2]))
            top = max(top, rows * .12)
            d = (j - (rows - top)) / top            # 0 at the flame tip, 1 at the floor
            v = d * 1.15 if d > 0 else d * 3
        return v * strength + rng.uniform(-.18, .18)

    rects = []
    for i in range(cols):
        for j in range(rows):
            v = heat(i, j)
            if v < .06:
                if v > -.25 and rng.random() < .10: L = 1          # loose sparks above the edge
                else: continue
            else:
                L = max(1, min(9, int(1 + v * 8.2)))
            p = int((i * .9 + j * 1.7 + rng.uniform(0, 3)) % 16)
            rects.append((i, j, L, p))

    s = cell - gap
    def tile(dx):
        return "".join(f'<rect x="{dx + i * cell:.0f}" y="{j * cell:.0f}" width="{s}" height="{s}" class="l{L} d{p}"/>'
                       for i, j, L, p in rects)
    svg.defs.append(f'<clipPath id="{gid}c"><rect x="{x}" y="{y}" width="{w}" height="{h}"/></clipPath>')
    mv = ""
    if scroll:
        span = cols * cell
        svg.css.append(f"@keyframes {gid}m{{from{{transform:translateX(0)}}to{{transform:translateX(-{span}px)}}}}"
                       f".{gid}m{{animation:{gid}m {period_s}s steps({cols},end) infinite}}")
        mv = f' class="{gid}m"'
        inner = tile(0) + tile(span)
    else:
        inner = tile(0)
    svg.add(f'<g clip-path="url(#{gid}c)"><g transform="translate({x} {y})"><g{mv}>{inner}</g></g></g>')


def status_icon(svg, x, y, sz=5, gap=2):
    """Four ember pixels that take turns lighting, like a pilot light."""
    svg.css.append("@keyframes st{0%,100%{opacity:1}50%{opacity:.18}}"
                   ".st{animation:st 1.6s steps(2,jump-none) infinite}")
    cells = [(0, 0, 0), (1, 0, .4), (0, 1, 1.2), (1, 1, .8)]
    for cx, cy, d in cells:
        col = C["ember"] if (cx + cy) % 2 == 0 else C["ember2"]
        svg.add(f'<rect class="st" style="animation-delay:-{d}s" x="{x + cx * (sz + gap)}" y="{y + cy * (sz + gap)}" '
                f'width="{sz}" height="{sz}" fill="{col}"/>')


def frame(svg, x=0.5, y=0.5, w=None, h=None, r=16):
    w = w or svg.w - 1; h = h or svg.h - 1
    svg.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{C["card"]}" stroke="{C["line"]}"/>')


def hline(svg, y, x0=0, x1=None):
    svg.add(f'<line x1="{x0}" y1="{y}" x2="{x1 or svg.w}" y2="{y}" stroke="{C["line"]}"/>')


def vline(svg, x, y0, y1):
    svg.add(f'<line x1="{x}" y1="{y0}" x2="{x}" y2="{y1}" stroke="{C["line"]}"/>')


def label(svg, x, y, s, size=12.5, fill=None, anchor="start"):
    svg.text(x, y, s.upper(), "mono", size, fill or C["ink3"], ls=2.2, anchor=anchor)


# ---------------------------------------------------------------- hero
def hero():
    W, H = 1200, 660
    s = SVG(W, H, "Dyen Asif: undergraduate researcher in trustworthy machine learning")
    frame(s)
    # top bar
    s.text(36, 41, "dynestein", "monob", 17)
    status_icon(s, 166, 28)
    label(s, 186, 41, "researching", 14, C["ink"])
    s.text(W - 36, 41, "linkedin.com/in/dynestein", "mono", 15, C["ink3"], anchor="end")
    hline(s, 66)
    # fire
    s.add(f'<rect x="1" y="67" width="{W-2}" height="250" fill="{C["panel"]}"/>')
    fire(s, "hf", 1, 67, W - 2, 250, 12, seed=7, mode="band", period_s=60, strength=.86)
    hline(s, 317)
    # identity
    s.text(40, 410, "dyen asif", "hand", 92)
    s.text(44, 456, "I research machine learning that knows when it is wrong:", "sans", 20, C["ink2"])
    s.text(44, 484, "uncertainty, calibration, and when to hand a case to a human.", "sans", 20, C["ink2"])
    rows = [("now", "geospatial ml @ densefusion"), ("focus", "uncertainty + human in the loop"),
            ("based", "islamabad, pakistan")]
    for k, (a, b) in enumerate(rows):
        yy = 548 + k * 36
        label(s, 44, yy, a, 13.5)
        s.text(160, yy, b, "mono", 16.5)
    # stat tiles
    x0 = 700; tw = (W - x0) / 2; th = (H - 317) / 2
    vline(s, x0, 317, H - 1); vline(s, x0 + tw, 317, H - 1); hline(s, 317 + th, x0, W - 1)
    tiles = [("icic 2026", "accepted", "first author, AMR model"),
             ("unsafe accepts", "−43%", "12 of 12 configs, p = 0.003"),
             ("dean's list", "spring '26", "same term I was a TA"),
             ("simulations", "1,540", "retraining runs, 4 sites")]
    for k, (lab, val, sub) in enumerate(tiles):
        tx = x0 + 28 + (k % 2) * tw; ty = 317 + (k // 2) * th
        label(s, tx, ty + 44, lab, 12.5)
        s.text(tx, ty + 92, val, "mono", 32, C["ink"])
        s.text(tx, ty + 126, sub, "sans", 15.5, C["ink2"])
    # a single ember pixel in the corner, the signature
    s.add(f'<rect x="{W-22}" y="{H-22}" width="6" height="6" fill="{C["ember"]}" class="st"/>')
    s.save("hero.svg")


# ---------------------------------------------------------------- cards
def card(name, tag, title, desc, stats, foot, cta, art, fname, seed):
    W, H = 600, 680
    s = SVG(W, H, f"{name}: {desc}")
    frame(s)
    s.text(30, 41, name, "monob", 16.5)
    label(s, W - 30, 41, tag, 12.5, anchor="end")
    hline(s, 64)
    # art panel
    px, py, pw, ph = 16, 80, W - 32, 236
    s.defs.append(f'<clipPath id="pc{seed}"><rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="12"/></clipPath>')
    s.add(f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="12" fill="{C["panel"]}" stroke="{C["hair"]}"/>')
    s.add(f'<g clip-path="url(#pc{seed})">')
    art(s, px, py, pw, ph, seed)
    s.add("</g>")
    # words
    s.text(30, 378, title, "sansb", 34)
    for k, ln in enumerate(wrap("sans", desc, 17.5, W - 60)[:3]):
        s.text(30, 414 + k * 27, ln, "sans", 17.5, C["ink2"])
    # stats
    y0 = 506; hline(s, y0); cw = W / 3
    for k, (lab, val) in enumerate(stats):
        if k: vline(s, k * cw, y0, y0 + 92)
        label(s, k * cw + 26, y0 + 34, lab, 12)
        s.text(k * cw + 26, y0 + 70, val, "mono", 21)
    hline(s, y0 + 92)
    # footer
    s.text(30, H - 44, foot, "mono", 14, C["ink3"])
    bw = width("monob", cta.upper() + " ↗", 13.5, 2.2) + 40
    bx = W - 26 - bw
    s.add(f'<rect x="{bx:.1f}" y="{H-72}" width="{bw:.1f}" height="44" rx="9" fill="{C["ember"]}"/>')
    s.text(bx + bw / 2, H - 45, cta.upper() + " ↗", "monob", 13.5, C["btn_ink"], ls=2.2, anchor="middle")
    s.save(fname)


def code_window(s, x, y, w, h, lines, title=None):
    s.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#0e0e10" stroke="{C["line"]}"/>')
    for k, col in enumerate(["#3a3a40"] * 3):
        s.add(f'<circle cx="{x + 18 + k*15}" cy="{y + 17}" r="4.2" fill="{col}"/>')
    if title: s.text(x + w - 16, y + 21, title, "mono", 12, C["ink3"], anchor="end")
    s.add(f'<line x1="{x}" y1="{y+34}" x2="{x+w}" y2="{y+34}" stroke="{C["hair"]}"/>')
    for k, parts in enumerate(lines):
        s.spans(x + 20, y + 64 + k * 26, parts, "mono", 14.5)


KW, ID, NUM, CM, STR = "#ff9a3c", "#efe9e1", "#ffc27a", "#6f6a65", "#e8b48a"


def art_riskaware(s, x, y, w, h, seed):
    fire(s, f"a{seed}", x, y + h * .45, w, h * .55, 10, seed, mode="floor", period_s=70, gap=1, strength=.85)
    code_window(s, x + 34, y + 30, w - 68, 168, [
        [("route", ID), (" = ", CM), ("clinician", KW), (" if ", CM), ("(", ID)],
        [("    uncertainty", ID), (" > ", CM), ("τu", NUM), ("  or  ", KW), ("risk", ID), (" > ", CM), ("τr", NUM), (")", ID)],
        [("# unsafe auto-accepts  ", CM), ("−43%", NUM), ("   12 / 12", CM)],
        [("# rescued false negatives  ", CM), ("5.57%", NUM), (" vs 0.62%", CM)],
    ], "escalation.py")


def art_amr(s, x, y, w, h, seed):
    fire(s, f"a{seed}", x, y + h * .5, w, h * .5, 10, seed, mode="floor", period_s=80, gap=1, strength=.8)
    code_window(s, x + 34, y + 30, w - 68, 168, [
        [("$ ", KW), ("python -m amr_al.run E1_temporal", ID)],
        [("  1,540 runs", NUM), ("  ·  3 species  ·  4 hospitals", CM)],
        [("  no rule beat random", ID), ("   165 pairs", CM)],
        [("  400 tests recover ", CM), ("50 to 77%", NUM), (" of the gain", CM)],
    ], "terminal")


def keycap(s, x, y, txt, w=None):
    w = w or max(46, width("monob", txt, 16) + 26)
    s.add(f'<rect x="{x}" y="{y+4}" width="{w}" height="44" rx="8" fill="#060607"/>')
    s.add(f'<rect x="{x}" y="{y}" width="{w}" height="44" rx="8" fill="#1a191d" stroke="#34323a"/>')
    s.text(x + w / 2, y + 28, txt, "monob", 16, C["ink"], anchor="middle")
    return w


def art_casrion(s, x, y, w, h, seed):
    fire(s, f"a{seed}", x, y + h * .62, w, h * .38, 10, seed, mode="floor", period_s=90, gap=1, strength=.7)
    # a page of text with one phrase selected
    s.add(f'<rect x="{x+34}" y="{y+26}" width="{w-68}" height="98" rx="8" fill="#0e0e10" stroke="{C["line"]}"/>')
    for k, ww in enumerate([.82, .9, .55]):
        s.add(f'<rect x="{x+54}" y="{y+48+k*24}" width="{(w-108)*ww:.0f}" height="8" rx="2" fill="#2a292f"/>')
    s.add(f'<rect x="{x+54+ (w-108)*.18:.0f}" y="{y+68}" width="{(w-108)*.5:.0f}" height="16" rx="3" fill="#ff7a1a" opacity=".28"/>')
    s.add(f'<rect x="{x+54+ (w-108)*.18:.0f}" y="{y+72}" width="{(w-108)*.5:.0f}" height="8" rx="2" fill="#ffb066"/>')
    # keys
    kx = x + 34; ky = y + 146
    for t in ["Cmd", "Shift", "C"]:
        kx += keycap(s, kx, ky, t) + 10
    s.text(kx + 6, ky + 28, "→  notes/2026-11-16.md", "mono", 14.5, C["ember2"])


def art_labwala(s, x, y, w, h, seed):
    fire(s, f"a{seed}", x, y + h * .66, w, h * .34, 10, seed, mode="floor", period_s=75, gap=1, strength=.7)
    s.add(f'<rect x="{x+34}" y="{y+22}" width="{w-68}" height="170" rx="10" fill="#0e0e10" stroke="{C["line"]}"/>')
    label(s, x + 54, y + 50, "lab report", 11.5)
    for k, lang in enumerate(["EN", "UR", "PA"]):
        bx = x + w - 54 - (3 - k) * 44
        on = k == 1
        s.add(f'<rect x="{bx}" y="{y+36}" width="38" height="22" rx="5" fill="{"#ff7a1a" if on else "#1a191d"}" stroke="{"none" if on else "#34323a"}"/>')
        s.text(bx + 19, y + 51, lang, "monob", 11.5, C["btn_ink"] if on else C["ink2"], anchor="middle")
    rows = [("Haemoglobin", "11.2", .22, True), ("WBC", "7.4", .55, False), ("Platelets", "260", .48, False)]
    for k, (n, v, pos, low) in enumerate(rows):
        yy = y + 92 + k * 32
        s.text(x + 54, yy, n, "sans", 14.5, C["ink"])
        s.text(x + 230, yy, v, "mono", 14.5, C["ember2"] if low else C["ink2"])
        bx0, bw = x + 300, w - 68 - 300 + 34 - 20
        s.add(f'<rect x="{bx0}" y="{yy-6}" width="{bw}" height="4" rx="2" fill="#2a292f"/>')
        s.add(f'<rect x="{bx0 + bw*.3:.0f}" y="{yy-6}" width="{bw*.4:.0f}" height="4" rx="2" fill="#3d3a42"/>')
        s.add(f'<rect x="{bx0 + bw*pos - 4:.0f}" y="{yy-10}" width="8" height="12" rx="2" fill="{C["ember"] if low else C["ink2"]}"/>')


# ---------------------------------------------------------------- tables
def table(fname, title, right, head, rows, colx, wrapw):
    W = 1200
    lines = [wrap("sans", r[-1], 17, wrapw) for r in rows]
    rh = [max(76, 34 + 26 * len(l)) for l in lines]
    H = 64 + 56 + sum(rh) + 8
    s = SVG(W, H, title + ": " + "; ".join(r[0] for r in rows))
    frame(s)
    s.text(32, 41, title, "monob", 17)
    s.text(W - 32, 41, right, "mono", 14, C["ink3"], anchor="end")
    hline(s, 64)
    for k, hd in enumerate(head):
        label(s, colx[k], 98, hd, 12.5)
    hline(s, 120)
    y = 120
    for (r, ls, h) in zip(rows, lines, rh):
        mid = y + h / 2
        # ember pixel bullet
        s.add(f'<rect x="32" y="{mid-12:.0f}" width="5" height="5" fill="{C["ember"]}"/>'
              f'<rect x="39" y="{mid-12:.0f}" width="5" height="5" fill="{C["ember2"]}" opacity=".6"/>'
              f'<rect x="32" y="{mid-5:.0f}" width="5" height="5" fill="{C["ember2"]}" opacity=".6"/>')
        s.text(colx[0], mid + 7, r[0], "sansb", 19)
        s.text(colx[1], mid + 6, r[1], "mono", 16, C["ember2"])
        y0 = mid - (len(ls) - 1) * 13 + 6
        for k, ln in enumerate(ls):
            s.text(colx[2], y0 + k * 26, ln, "sans", 17, C["ink2"])
        y += h
        if y < H - 20: hline(s, y, 1, W - 1)
    s.save(fname)


def builds_list():
    W = 1200
    items = [("C++", "ISBGlyph", "Islamabad as a smart city, every data structure by hand. Zero STL."),
             ("ASM", "Four-level platformer", "Pure x86 Assembly: own memory, collisions and sound."),
             ("PY", "PBSVertex", "Pakistan's CPI across 17 cities as a price-similarity network."),
             ("TS", "AwaazSaathi", "Voice-first farm helpline in Punjabi and Urdu, experts on risky answers."),
             ("TS", "Valkry", "Head-to-head competitive programming with a step-through visualiser.")]
    H = 64 + len(items) * 70 + 4
    s = SVG(W, H, "Also built: " + ", ".join(i[1] for i in items))
    frame(s)
    s.text(32, 41, "also built", "monob", 17)
    s.text(W - 32, 41, "github.com/DyneStein", "mono", 14, C["ink3"], anchor="end")
    hline(s, 64)
    for k, (tag, name, note) in enumerate(items):
        y = 64 + k * 70
        tw = width("monob", tag, 12.5, 1.5) + 22
        s.add(f'<rect x="32" y="{y+22}" width="{tw:.0f}" height="26" rx="5" fill="#2a1406" stroke="#4a2410"/>')
        s.text(32 + tw / 2, y + 40, tag, "monob", 12.5, C["ember2"], ls=1.5, anchor="middle")
        s.text(110, y + 42, name, "sansb", 19)
        s.text(W - 32, y + 42, note, "sans", 16, C["ink3"], anchor="end")
        if k < len(items) - 1: hline(s, y + 70, 1, W - 1)
    s.save("also-built.svg")


def button(fname, txt):
    W, H = 384, 76
    s = SVG(W, H, txt)
    frame(s, r=12)
    word = txt.upper()
    ww = width("monob", word, 16, 3); aw = width("monob", "↗", 16)
    x0 = (W - (ww + 14 + aw)) / 2
    s.text(x0, 46, word, "monob", 16, C["ink"], ls=3)
    s.text(x0 + ww + 14, 46, "↗", "monob", 16, C["ember"])
    s.save(fname)


def footer():
    W, H = 1200, 170
    s = SVG(W, H, "Dyen Asif, Islamabad, 2026")
    s.text(32, 46, "dyen · islamabad · 2026", "hand", 30, C["ink2"])
    s.text(W - 32, 44, "uncertainty is information", "mono", 14, C["ink3"], anchor="end")
    fire(s, "ft", 0, 70, W, 100, 10, seed=21, mode="floor", period_s=55, gap=2, strength=.9)
    s.save("footer.svg")


if __name__ == "__main__":
    _fetch_fonts()
    hero()
    card("RiskAware-ActiveLearning", "paper · under review",
         "Risk-aware escalation",
         "Active learning for skin lesions that sends a case to a clinician when the model is unsure, or sure and possibly wrong about a melanoma.",
         [("experiments", "24"), ("unsafe accepts", "−43%"), ("ood images", "14,885")],
         "second author of seven", "view code", art_riskaware, "card-riskaware.svg", 3)
    card("amr-active-learning", "paper · icic 2026",
         "Which isolates to test?",
         "A lab can only pay for so many resistance tests. Across 165 paired comparisons no clever rule beat random, so I measured cost and safety instead.",
         [("simulations", "1,540"), ("hospitals", "4"), ("status", "accepted")],
         "first author", "view code", art_amr, "card-amr.svg", 5)
    card("Casrion", "desktop app",
         "Casrion",
         "Take notes without leaving what you are reading. Select text in any app, press one key, and it lands in a timestamped Markdown file.",
         [("releases", "9"), ("runs on", "win · mac"), ("telemetry", "none")],
         "GPL-3.0 · no account", "download", art_casrion, "card-casrion.svg", 9)
    card("LabWala", "health · hackathon",
         "LabWala",
         "Scan a lab report and get each value explained in English, Urdu or Punjabi, by text or voice, against your own lab's ranges. It explains, it never diagnoses.",
         [("languages", "3"), ("output", "text + voice"), ("setup", "one command")],
         "needs only docker", "view code", art_labwala, "card-labwala.svg", 11)
    table("experience.svg", "work and research", "2025 to now", ["where", "when", "what i did"], [
        ("DenseFusion", "oct 2026 –", "Applied AI engineer, geospatial. Drone video in, georeferenced map and hand-checked tree counts out, on an 8 GB laptop."),
        ("DenseFusion", "summer 2026", "Rebuilt a land-cover classifier: F1 0.74 to 0.91, container from 15 GB to under 3 GB. YOLO11n on Jetson for drones."),
        ("FAST-NUCES", "may 2026 –", "Research assistant. The full evaluation framework for a Classical Arabic RAG system: eight ablations, a knowledge-graph guardrail."),
        ("OpenDroneMap", "2026", "Traced an orientation bug in the photogrammetry pipeline and submitted the fix. Open pull request #2078."),
        ("FAST-NUCES", "spring 2026", "Teaching assistant, Discrete Structures. Made the Dean's List the same term."),
    ], [62, 300, 470], 690)
    table("beyond.svg", "beyond the code", "honours · service", ["what", "where", "detail"], [
        ("Agentic AI Bootcamp", "AISkillBridge", "Top 100 of 10,000 applicants for Pakistan's fully funded programme."),
        ("Wall of Hope", "FAST chapter", "Head of operations, April 2025 to February 2026, leading a team of ten across outreach and fundraising."),
        ("Build with AI", "Kuala Lumpur", "At Google's office, 2026."),
        ("Komatsu scholarship", "university", "Fully funded on academic merit and an interview."),
    ], [62, 330, 520], 640)
    builds_list()
    button("btn-linkedin.svg", "linkedin")
    button("btn-email.svg", "email")
    button("btn-research.svg", "research code")
    footer()
