"""Affianca reference e render (stessa altezza, sfondo grigio) per il confronto.

    python3 scripts/compare.py <reference.png> <render.png> <output.png>
"""
import sys

from PIL import Image

BG = (58, 58, 62, 255)


def load(path, height):
    im = Image.open(path).convert("RGBA")
    im = im.resize((round(im.width * height / im.height), height), Image.LANCZOS)
    bg = Image.new("RGBA", im.size, BG)
    return Image.alpha_composite(bg, im)


def main(ref, render, out, height=900):
    a, b = load(ref, height), load(render, height)
    sheet = Image.new("RGBA", (a.width + b.width + 20, height), BG)
    sheet.paste(a, (0, 0))
    sheet.paste(b, (a.width + 20, 0))
    sheet.convert("RGB").save(out)
    print("COMPARE:", out)


if __name__ == "__main__":
    main(*sys.argv[1:4])
