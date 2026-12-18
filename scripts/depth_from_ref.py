"""Stima della profondità da una reference (shape from shading con IA) e estrazione dei dettagli.

Gira con un Python che abbia torch + transformers (vedi requirements-depth.txt):
    python scripts/depth_from_ref.py <reference.png> <out_prefix> [crop x0 y0 x1 y1]

Produce:
  <out>_depth.png    profondità relativa 16 bit (chiaro = vicino alla camera)
  <out>_detail.png   solo il dettaglio fine (rughe, pieghe): grigio 0.5 = neutro, scuro = solco
  <out>_relief.png   rilievo illuminato dalla sola forma stimata (senza colori) per controllo
  <out>_sheet.png    reference | rilievo | dettaglio affiancati
  <out>_meta.json    ritaglio usato e dimensioni della reference (servono per riportare le mappe sul 3D)
Modello: Depth Anything V2 (Apache 2.0 per Small, CC BY-NC 4.0 per Base/Large).
"""
import sys

import numpy as np
import torch
from PIL import Image
from transformers import pipeline

MODEL = "depth-anything/Depth-Anything-V2-Small-hf"


def estimate(img):
    dev = 0 if torch.cuda.is_available() else -1
    pipe = pipeline("depth-estimation", model=MODEL, device=dev)
    # più risoluzione al modello = più dettaglio fine (multipli di 14)
    out = pipe(img)
    pred = out["predicted_depth"]
    if pred.dim() == 2:
        pred = pred[None, None]
    elif pred.dim() == 3:
        pred = pred[None]
    pred = torch.nn.functional.interpolate(pred, size=img.size[::-1], mode="bicubic",
                                           align_corners=False)[0, 0]
    return pred.float().cpu().numpy()


def blur(a, sigma):
    """Sfocatura gaussiana separabile (torch), bordi replicati."""
    k = int(3 * sigma) * 2 + 1
    x = torch.arange(k, dtype=torch.float32) - k // 2
    g = torch.exp(-(x ** 2) / (2 * sigma ** 2))
    g /= g.sum()
    t = torch.from_numpy(a.astype(np.float32))[None, None]
    t = torch.nn.functional.pad(t, (k // 2, k // 2, 0, 0), mode="replicate")
    t = torch.nn.functional.conv2d(t, g.view(1, 1, 1, k))
    t = torch.nn.functional.pad(t, (0, 0, k // 2, k // 2), mode="replicate")
    t = torch.nn.functional.conv2d(t, g.view(1, 1, k, 1))
    return t[0, 0].numpy()


def relief(depth, alpha, light=(-0.5, 0.6, 0.62), strength=6.0):
    d = depth / (np.percentile(depth[alpha > 0.5], 99) + 1e-6)
    gy, gx = np.gradient(d * strength * depth.shape[0] / 100.0)
    n = np.dstack([-gx, gy, np.ones_like(d)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    lv = np.array(light) / np.linalg.norm(light)
    shade = np.clip((n * lv).sum(2), 0, 1) * 0.85 + 0.15
    return shade * (alpha > 0.5)


def to_img(a, lo=None, hi=None):
    lo = np.min(a) if lo is None else lo
    hi = np.max(a) if hi is None else hi
    return Image.fromarray((np.clip((a - lo) / (hi - lo + 1e-9), 0, 1) * 255).astype(np.uint8))


def main(ref, out, crop=None):
    rgba = Image.open(ref).convert("RGBA")
    if crop:
        rgba = rgba.crop(tuple(int(c) for c in crop))
    alpha = np.asarray(rgba.split()[3], dtype=np.float32) / 255.0
    bg = Image.new("RGB", rgba.size, (128, 128, 128))
    bg.paste(rgba, mask=rgba.split()[3])
    depth = estimate(bg)
    depth[alpha < 0.5] = np.min(depth)
    m = depth[alpha > 0.5]
    dn = (depth - m.min()) / (m.max() - m.min() + 1e-9)
    Image.fromarray((np.clip(dn, 0, 1) * 65535).astype(np.uint16)).save(f"{out}_depth.png")

    # dettaglio = profondità meno la sua versione sfocata (alta frequenza), solo dentro la figura
    r = max(2, rgba.size[1] / 160)
    detail = (dn - blur(dn, r)) * (alpha > 0.5)
    s = np.percentile(np.abs(detail[alpha > 0.5]), 98) + 1e-9
    det_img = to_img(np.clip(detail / s, -1, 1), -1, 1)
    det_img.save(f"{out}_detail.png")
    rel_img = to_img(relief(dn, alpha), 0, 1)
    rel_img.save(f"{out}_relief.png")

    w, h = rgba.size
    sheet = Image.new("RGB", (w * 3 + 40, h), (58, 58, 62))
    ref_bg = Image.new("RGB", rgba.size, (58, 58, 62))
    ref_bg.paste(rgba, mask=rgba.split()[3])
    sheet.paste(ref_bg, (0, 0))
    sheet.paste(rel_img.convert("RGB"), (w + 20, 0))
    sheet.paste(det_img.convert("RGB"), (2 * w + 40, 0))
    sheet.save(f"{out}_sheet.png")
    # il ritaglio serve per riportare le mappe sul 3D (face.relief_from_map): salvato accanto
    import json
    full = Image.open(ref).size
    with open(f"{out}_meta.json", "w") as f:
        json.dump({"reference": ref, "reference_size": list(full),
                   "crop": [int(c) for c in crop] if crop else [0, 0, *full],
                   "blur_radius": r}, f, indent=1)
    print("DEPTH OK", out, rgba.size)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], a[1], a[2:6] if len(a) >= 6 else None)
