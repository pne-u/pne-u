#!/usr/bin/env python3
"""Draws assets/header.svg: the Lung Moth, lit at the head with a thin curl of smoke, beside the PNEU wordmark.

  python scripts/build_header.py            reads assets/lung-moth.webp (transparent), writes assets/header.svg

Static: rebuild only when the design or the wording changes (the daily stats live in the card, not here).
Stdlib + Pillow. Like the card, the SVG has its own #0A0A0A background, no scripts and no external requests: the moth
is embedded as WebP, the wordmark is drawn from glyph outlines (data/title-glyphs.json). Motion is CSS (ember flicker,
rising smoke on the card's 12 s breath loop) and is off under prefers-reduced-motion.
"""
import base64, io, json, pathlib
from xml.sax.saxutils import escape

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "lung-moth.webp"
OUT = ROOT / "assets" / "header.svg"

W, H = 830, 300
BG, INK, SEC = "#0A0A0A", "#EFEBE0", "#CDC9BE"
EMBER, EMBER_HOT, EMBER_CORE = "#EE9A5C", "#F6B26B", "#FFE2B8"
SANS = "system-ui,'Segoe UI',Helvetica,Arial,sans-serif"

MOTH_H = 252                 # rendered height of the moth on the page; embedded at 2x for sharp retina display
MOTH_X, MOTH_Y = 118, 34
HEAD = (578, 289)            # top of the moth's head in the 1160 px source: where the ember sits
TEXT_X = 430                 # left edge of the wordmark block
LOOP = 12.0                  # same breath loop as the card: 4 s in, 2 s hold, 6 s out

PROFILE = json.loads((ROOT / "data" / "profile.json").read_text(encoding="utf-8"))


def moth():
    """(data URI, x, y, w, h, head_x, head_y) of the cropped moth placed on the header."""
    im = Image.open(SRC).convert("RGBA")
    box = im.split()[3].point(lambda a: 255 if a > 8 else 0).getbbox()
    crop = im.crop(box)
    k = MOTH_H / crop.height
    w, h = round(crop.width * k), MOTH_H
    buf = io.BytesIO()
    crop.resize((w * 2, h * 2), Image.LANCZOS).save(buf, "WEBP", quality=86, method=6)
    uri = "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    hx, hy = MOTH_X + (HEAD[0] - box[0]) * k, MOTH_Y + (HEAD[1] - box[1]) * k
    return uri, MOTH_X, MOTH_Y, w, h, hx, hy


def wordmark(x, baseline, size):
    """PNEU from glyph outlines, natural spacing. Returns (svg, ink width)."""
    gl = json.loads((ROOT / "data" / "title-glyphs.json").read_text(encoding="utf-8"))
    k, pen, parts, ink_l, ink_r = size / gl["upem"], 0.0, [], None, 0.0
    for ch in PROFILE["name"].upper():
        g = gl["glyphs"][ch]
        if ink_l is None:
            ink_l = g["bbox"][0] * k
        parts.append(f'<path d="{g["d"]}" transform="translate({x - ink_l + pen:.2f} {baseline:.2f}) scale({k:.5f} {-k:.5f})"/>')
        ink_r = pen + g["bbox"][2] * k
        pen += g["adv"] * k
    label = escape(PROFILE["name"])
    return f'<g id="wordmark" role="img" aria-label="{label}" fill="{INK}">' + "".join(parts) + "</g>", ink_r - ink_l


def smoke(hx, hy):
    """Three thin wisps rising from the lit tip, drifting apart; staggered so one is always visible."""
    wisps = [
        f"M{hx:.1f} {hy - 10:.1f} c-5 -8 6 -14 0 -22 s-7 -12 1 -22 s6 -9 -2 -16",
        f"M{hx + 1:.1f} {hy - 11:.1f} c6 -7 -3 -15 4 -23 s7 -11 -1 -20 s-5 -8 3 -14",
        f"M{hx - 1:.1f} {hy - 11:.1f} c-4 -6 3 -11 -3 -18 s-6 -10 2 -18 s5 -7 -1 -12",
    ]
    return "".join(f'<path class="wisp w{i}" d="{d}" fill="none" stroke="{INK}" stroke-width="{1.9 - i * 0.25:.2f}" '
                   f'stroke-linecap="round" filter="url(#soft)"/>' for i, d in enumerate(wisps))


def ember(hx, hy):
    """A small flame on the head: soft glow, a teardrop flame, a hot core. Sized to stay legible at 1x."""
    flame = (f"M{hx:.2f} {hy - 12.5:.2f} C{hx + 2.6:.2f} {hy - 8.5:.2f} {hx + 4.2:.2f} {hy - 4.6:.2f} {hx + 3.2:.2f} {hy - 2.2:.2f} "
             f"C{hx + 2.4:.2f} {hy - 0.2:.2f} {hx - 2.4:.2f} {hy - 0.2:.2f} {hx - 3.2:.2f} {hy - 2.2:.2f} "
             f"C{hx - 4.2:.2f} {hy - 4.6:.2f} {hx - 2.6:.2f} {hy - 8.5:.2f} {hx:.2f} {hy - 12.5:.2f}Z")
    return (f'<circle class="glow" cx="{hx:.2f}" cy="{hy - 3:.2f}" r="17" fill="url(#glow)"/>'
            f'<g class="flame"><path d="{flame}" fill="url(#flame)"/>'
            f'<ellipse cx="{hx:.2f}" cy="{hy - 3.4:.2f}" rx="1.5" ry="2.3" fill="{EMBER_CORE}"/></g>'
            f'<ellipse cx="{hx:.2f}" cy="{hy + 0.6:.2f}" rx="4.4" ry="1.5" fill="{EMBER}" opacity=".85"/>')


def build():
    uri, mx, my, mw, mh, hx, hy = moth()
    size, base = 64, 150
    mark, mark_w = wordmark(TEXT_X, base, size)
    tag = escape(PROFILE.get("tagline", ""))
    css = (
        f".glow{{transform-box:fill-box;transform-origin:50% 60%;animation:glow {LOOP:g}s ease-in-out infinite}}"
        "@keyframes glow{0%,100%{opacity:.55;transform:scale(.9)}33%,50%{opacity:1;transform:scale(1.08)}}"
        ".flame{transform-box:fill-box;transform-origin:50% 100%;animation:flick 1.7s ease-in-out infinite alternate}"
        "@keyframes flick{0%{transform:scaleY(.92) skewX(-2deg)}50%{transform:scaleY(1.06)}100%{transform:scaleY(.97) skewX(2deg)}}"
        ".wisp{stroke-dasharray:30 90;opacity:0;animation:rise 6s linear infinite}"
        ".w1{animation-delay:-2s}.w2{animation-delay:-4s}"
        "@keyframes rise{0%{stroke-dashoffset:30;opacity:0}18%{opacity:.85}100%{stroke-dashoffset:-90;opacity:0}}"
        "@media (prefers-reduced-motion:reduce){.glow,.flame,.wisp{animation:none}.wisp{opacity:.45;stroke-dasharray:none}}"
    )
    defs = (
        f'<radialGradient id="glow"><stop offset="0" stop-color="{EMBER_HOT}" stop-opacity=".55"/>'
        f'<stop offset=".45" stop-color="{EMBER}" stop-opacity=".18"/><stop offset="1" stop-color="{EMBER}" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="flame" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{EMBER_CORE}"/>'
        f'<stop offset=".45" stop-color="{EMBER_HOT}"/><stop offset="1" stop-color="{EMBER}" stop-opacity=".9"/></linearGradient>'
        '<filter id="soft" x="-50%" y="-20%" width="200%" height="140%"><feGaussianBlur stdDeviation=".9"/></filter>'
    )
    desc = f"{PROFILE['name']}: a lung-winged moth, lit at the head, breathing out smoke. {PROFILE.get('tagline', '')}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(desc)}">'
        f'<title>{escape(desc)}</title><style>{css}</style><defs>{defs}</defs>'
        f'<rect width="{W}" height="{H}" rx="16" fill="{BG}"/>'
        f'<image href="{uri}" x="{mx}" y="{my}" width="{mw}" height="{mh}"/>'
        + smoke(hx, hy) + ember(hx, hy) + mark
        + f'<text x="{TEXT_X}" y="{base + 42}" font-family="{SANS}" font-size="20" fill="{SEC}">{tag}</text>'
        + f'<line x1="{TEXT_X}" y1="{base + 70}" x2="{TEXT_X + 28}" y2="{base + 70}" stroke="{EMBER}" stroke-width="2" stroke-linecap="round"/>'
        + f'<text x="{TEXT_X + 40}" y="{base + 75}" font-family="{SANS}" font-size="16" fill="{SEC}">{escape(PROFILE.get("work", ""))}</text>'
        + "</svg>\n"
    )


if __name__ == "__main__":
    svg = build()
    OUT.write_text(svg, encoding="utf-8", newline="\n")
    print(f"wrote {OUT} ({len(svg.encode()):,} bytes)")
