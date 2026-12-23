"""Draws sample posters and "photos" for Development. Every picture says it is a sample.

Usage: python make_images.py OUTPUT_FOLDER
"""
import io, json, math, random, sys, zipfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "C:/Windows/Fonts/bahnschrift.ttf"
W, H = 1920, 1080


def font(size, style="Bold"):
    f = ImageFont.truetype(FONT, size)
    f.set_variation_by_name(style)
    return f


def gradient(a, b, c):
    small = Image.new("RGB", (64, 36))
    for y in range(36):
        for x in range(64):
            t = (x / 63 + y / 35) / 2
            p, q, u = (a, b, t * 2) if t < .5 else (b, c, t * 2 - 1)
            small.putpixel((x, y), tuple(int(m + (n - m) * u) for m, n in zip(p, q)))
    return small.resize((W, H), Image.Resampling.BICUBIC)


def glow(img, x, y, r, colour, strength=150):
    layer = Image.new("L", (W // 4, H // 4), 0)
    ImageDraw.Draw(layer).ellipse([(x - r) / 4, (y - r) / 4, (x + r) / 4, (y + r) / 4], fill=strength)
    img.paste(Image.new("RGB", (W, H), colour), (0, 0), layer.filter(ImageFilter.GaussianBlur(r / 9)).resize((W, H)))


def art(d, kind, c, rng):
    cx, cy = 1430, 520
    line = c + (255,)
    soft = c + (90,)
    if kind == "circuit":
        for i in range(26):
            x, y = rng.randint(1000, 1880), rng.randint(60, 1000)
            dx = rng.choice([-1, 1]) * rng.randint(80, 260)
            d.line([x, y, x + dx, y, x + dx + 70, y + 70], fill=soft, width=5)
            d.ellipse([x - 10, y - 10, x + 10, y + 10], fill=line)
        d.rounded_rectangle([cx - 190, cy - 190, cx + 190, cy + 190], 28, fill=(8, 16, 36, 255), outline=line, width=8)
        for k in range(-3, 4):
            for a, b in ((cx - 250, cx - 190), (cx + 190, cx + 250)):
                d.line([a, cy + k * 48, b, cy + k * 48], fill=line, width=10)
                d.line([cx + k * 48, cy + a - cx, cx + k * 48, cy + b - cx], fill=line, width=10)
        d.rounded_rectangle([cx - 90, cy - 90, cx + 90, cy + 90], 14, outline=line, width=6)
    elif kind == "network":
        pts = [(cx + math.cos(i * 2.4) * (40 + i * 17), cy + math.sin(i * 2.4) * (40 + i * 17)) for i in range(24)]
        for i, p in enumerate(pts):
            for q in pts[i + 1:]:
                if math.dist(p, q) < 230:
                    d.line([p, q], fill=soft, width=4)
        for i, (x, y) in enumerate(pts):
            r = 12 + i % 4 * 7
            d.ellipse([x - r, y - r, x + r, y + r], fill=line)
    elif kind == "code":
        d.rounded_rectangle([1010, 200, 1810, 850], 30, fill=(8, 14, 32, 235), outline=soft, width=4)
        for i, col in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
            d.ellipse([1050 + i * 46, 236, 1076 + i * 46, 262], fill=col + (255,))
        for row in range(9):
            x = 1060 + [0, 50, 100, 100, 150, 100, 50, 50, 0][row]
            for _ in range(rng.randint(2, 4)):
                w = rng.randint(50, 170)
                d.rounded_rectangle([x, 320 + row * 56, x + w, 342 + row * 56], 11, fill=rng.choice([line, soft, (255, 255, 255, 150)]))
                x += w + 24
                if x > 1640: break
    elif kind == "shield":
        d.polygon([(cx, cy - 330), (cx + 270, cy - 220), (cx + 240, cy + 110), (cx, cy + 330), (cx - 240, cy + 110), (cx - 270, cy - 220)],
                  fill=(8, 16, 36, 230), outline=line, width=10)
        d.arc([cx - 80, cy - 150, cx + 80, cy + 10], 180, 360, fill=line, width=26)
        d.rounded_rectangle([cx - 115, cy - 70, cx + 115, cy + 120], 22, fill=line)
        d.ellipse([cx - 24, cy - 10, cx + 24, cy + 38], fill=(8, 16, 36, 255))
    elif kind == "waves":
        for k in range(11):
            pts = [(x, cy + math.sin(x / 95 + k * .5) * (30 + k * 22) * math.sin((x - 960) / 306)) for x in range(960, 1921, 8)]
            d.line(pts, fill=c + (60 + k * 17,), width=5, joint="curve")
    else:  # rocket / ideas: rings and rays
        for r in range(60, 420, 60):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=c + (max(40, 240 - r // 2),), width=8)
        for i in range(16):
            a = i * math.pi / 8
            d.line([cx + math.cos(a) * 400, cy + math.sin(a) * 400, cx + math.cos(a) * 470, cy + math.sin(a) * 470], fill=line, width=10)


def wrap(d, text, f, width):
    lines, now = [], ""
    for word in text.split():
        if d.textlength(f"{now} {word}".strip(), font=f) > width and now:
            lines.append(now); now = word
        else:
            now = f"{now} {word}".strip()
    return lines + [now]


def poster(e, rng):
    a, b, c, accent = PALETTES[e["palette"]]
    img = gradient(a, b, c)
    glow(img, 1450, 500, 520, accent, 110)
    layer = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(layer)
    art(d, e["art"], accent, rng)
    d.rounded_rectangle([110, 110, 110 + d.textlength(e["dept"], font=font(40)) + 56, 178], 34, fill=accent + (255,))
    d.text((138, 144), e["dept"], font=font(40), fill=(6, 12, 28), anchor="lm")
    f = font(118)
    y = 270
    for text in wrap(d, e["name"], f, 860):
        d.text((110, y), text, font=f, fill="white"); y += 128
    d.text((114, y + 34), e["line"], font=font(44, "SemiLight"), fill=(214, 226, 250))
    d.text((114, 938), "SAMPLE EVENT  ·  NOT A REAL COLLEGE EVENT", font=font(34, "SemiBold"), fill=accent + (255,))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def photo(e, i, rng):
    """An illustrated hall: stage light, screen and an audience in silhouette. No real people."""
    a, b, c, accent = PALETTES[e["palette"]]
    img = gradient(c, b, a)
    for k in range(4):
        glow(img, rng.randint(200, 1720), rng.randint(0, 260), rng.randint(220, 420), rng.choice([accent, (255, 214, 150), (150, 190, 255)]), 130)
    layer = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(layer)
    for k in range(5):
        x = 200 + k * 380 + rng.randint(-60, 60)
        d.polygon([(x - 14, 0), (x + 14, 0), (x + rng.randint(60, 300), 760), (x - rng.randint(60, 300), 760)], fill=(255, 255, 255, 20))
    sx = 460 + i * 130
    d.rounded_rectangle([sx, 170, sx + 900, 640], 16, fill=(240, 246, 255, 235))
    f = font(64)
    for n, text in enumerate(wrap(d, e["name"], f, 780)[:3]):
        d.text((sx + 450, 300 + n * 78), text, font=f, fill=b, anchor="mm")
    d.text((sx + 450, 580), f"Sample photo {i + 1}", font=font(36, "SemiBold"), fill=a, anchor="mm")
    d.rectangle([0, 700, W, 730], fill=a + (255,))
    for row in range(3):
        shade = tuple(max(0, v // (2 + row)) for v in a) + (255,)
        y, r = 800 + row * 100, 40 + row * 13
        for x in range(-40 + row * 55, W + 80, 130 + row * 24):
            x += rng.randint(-18, 18); dy = rng.randint(-14, 14)
            d.ellipse([x - r, y + dy - r, x + r, y + dy + r], fill=shade)
            d.rounded_rectangle([x - r * 1.7, y + dy + r * .8, x + r * 1.7, H + 80], int(r), fill=shade)
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


PALETTES = {
    "blue": ((5, 12, 34), (16, 48, 130), (10, 90, 160), (70, 200, 255)),
    "violet": ((16, 8, 40), (66, 30, 140), (30, 60, 170), (190, 150, 255)),
    "teal": ((4, 24, 34), (6, 84, 100), (14, 60, 120), (80, 240, 210)),
    "amber": ((32, 12, 20), (130, 44, 40), (90, 30, 90), (255, 190, 90)),
    "green": ((6, 26, 24), (16, 92, 70), (14, 60, 90), (150, 245, 140)),
    "rose": ((32, 8, 30), (132, 24, 84), (60, 30, 130), (255, 140, 180)),
}

if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    events = json.loads((Path(__file__).parent / "events.json").read_text(encoding="utf-8"))
    sizes = {}
    with zipfile.ZipFile(out / "samples.zip", "w") as z:
        for e in events:
            rng = random.Random(e["key"])
            pictures = {"poster": poster(e, rng)} | {f"photo{i + 1}": photo(e, i, rng) for i in range(e.get("photos", 0))}
            for name, img in pictures.items():
                for variant, edge in (("display", 1920), ("thumb", 480)):
                    copy = img.copy(); copy.thumbnail((edge, edge), Image.Resampling.LANCZOS)
                    buf = io.BytesIO(); copy.save(buf, "WEBP", quality=82)
                    z.writestr(f"{e['key']}-{name}-{variant}.webp", buf.getvalue())
                    if variant == "thumb": copy.save(out / f"{e['key']}-{name}.png")
    print((out / "samples.zip").stat().st_size // 1024, "KB")
