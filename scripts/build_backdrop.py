#!/usr/bin/env python3
"""Prepares the card's backdrop: the Lung Moth, recoloured and dimmed so it sits behind the data.

  python scripts/build_backdrop.py     reads assets/lung-moth.webp (transparent), writes data/moth-backdrop.webp
                                       and data/moth-backdrop.json (where build_card.py places it)

Run it only when the art changes; build_card.py stays stdlib-only and just embeds the result.
Colour: a gradient map on luminance, dark -> warm grey -> muted amber, so the bright veins and wing edges carry a
quiet warm glow. Wings are dimmed further than the body, which stays a pale paper tone and reads as a rolled joint
running down the card's centre gutter, with a tan crutch at the abdomen tip. The lit end is drawn in the SVG.
"""
import json, pathlib

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "lung-moth.webp"
OUT_IMG, OUT_JSON = ROOT / "data" / "moth-backdrop.webp", ROOT / "data" / "moth-backdrop.json"

SCALE = 0.84          # source px -> card px: wings span ~700 of the card's 830 px, the body (~59 px) fills the gutter
DENSITY = 1.35        # embedded pixels per card pixel: sharp enough on retina, small enough for the 400 KB card budget
HEAD = (578, 289)     # top of the head in the 1160 px source: the ember
BODY_X = (538, 618)   # abdomen column in the source
TIP_Y = (720, 800)    # last stretch of the abdomen: the crutch
WING_STOPS = [(0.0, (10, 10, 10)), (0.4, (38, 36, 33)), (0.66, (70, 66, 60)), (0.82, (108, 96, 82)), (0.92, (166, 130, 94)), (1.0, (210, 162, 112))]
BODY_STOPS = [(0.0, (10, 10, 10)), (0.4, (88, 84, 78)), (0.7, (176, 170, 158)), (1.0, (232, 226, 212))]
TIP_STOPS = [(0.0, (10, 10, 10)), (0.4, (92, 74, 54)), (0.75, (160, 124, 86)), (1.0, (202, 160, 112))]


def gradient_map(lum, stops):
    lut = []
    for c in range(3):
        for v in range(256):
            t = v / 255
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t <= t1:
                    u = (t - t0) / (t1 - t0) if t1 > t0 else 0
                    lut.append(round(c0[c] + (c1[c] - c0[c]) * u))
                    break
    return Image.merge("RGB", [lum] * 3).point(lut)


def column_mask(size, x0, x1, y0, y1, feather):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle((x0, y0, x1, y1), radius=(x1 - x0) // 2, fill=255)
    return m.filter(ImageFilter.GaussianBlur(feather))


def main():
    im = Image.open(SRC).convert("RGBA")
    alpha = im.split()[3]
    box = alpha.point(lambda a: 255 if a > 8 else 0).getbbox()
    im = im.crop(box)
    w, h = round(im.width * SCALE * DENSITY), round(im.height * SCALE * DENSITY)
    im = im.resize((w, h), Image.LANCZOS)
    lum, alpha = im.convert("L"), im.split()[3]
    k = SCALE * DENSITY
    to = lambda x, y: ((x - box[0]) * k, (y - box[1]) * k)

    wings = gradient_map(lum, WING_STOPS)
    body = gradient_map(lum, BODY_STOPS)
    tip = gradient_map(lum, TIP_STOPS)
    (bx0, by0), (bx1, _) = to(BODY_X[0], HEAD[1] + 10), to(BODY_X[1], 0)
    _, by1 = to(0, TIP_Y[1])
    body_m = column_mask(im.size, round(bx0), round(bx1), round(by0), round(by1), 6 * DENSITY)
    _, ty0 = to(0, TIP_Y[0])
    tip_m = ImageChops.multiply(body_m, column_mask(im.size, round(bx0) - 20, round(bx1) + 20, round(ty0), h, 5 * DENSITY))
    rgb = Image.composite(body, wings, body_m)
    rgb = Image.composite(tip, rgb, tip_m)

    # wings fade toward their outer edges and the bottom so the outer panels sit on quiet ground
    fade = Image.new("L", im.size, 0)
    ImageDraw.Draw(fade).ellipse((-w * 0.08, -h * 0.25, w * 1.08, h * 1.02), fill=255)
    fade = fade.filter(ImageFilter.GaussianBlur(60 * DENSITY))
    fade = ImageChops.lighter(fade, body_m)
    out = rgb.convert("RGBA")
    out.putalpha(ImageChops.multiply(alpha, fade.point(lambda v: 90 + v * 165 // 255)))
    out.save(OUT_IMG, "WEBP", quality=62, method=6)

    hx, hy = to(*HEAD)
    _, tip_y = to(0, TIP_Y[1])
    geo = {"width": round(w / DENSITY, 2), "height": round(h / DENSITY, 2), "head": [round(hx / DENSITY, 2), round(hy / DENSITY, 2)],
           "tip_y": round(tip_y / DENSITY, 2), "body_w": round((BODY_X[1] - BODY_X[0]) * SCALE, 2)}
    OUT_JSON.write_text(json.dumps(geo, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {OUT_IMG.name} ({OUT_IMG.stat().st_size:,} bytes, {w}x{h}) and {OUT_JSON.name}: {geo}")


if __name__ == "__main__":
    main()
