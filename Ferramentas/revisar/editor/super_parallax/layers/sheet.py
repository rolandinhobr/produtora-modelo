"""The layer sheet: every layer of a scene alone, back to front, on one image the director can mark.

Each layer sits on a checkerboard (so its cut outline shows), under a labelled grid (columns A, B, C…, rows 1, 2,
3…: square cells, about eight across), with a header: number, name, depth, size, share on screen.
Overlays, for layers the analysis could map:
- darker where the camera never looks during the shot;
- magenta, outlined, where the camera shows fill (what sat behind a front layer as painted).
The sheet's panels (one per layer) go into a Gradient Review context, so a mark comes back in that layer's own
fractions; multiply by the layer's size for its pixels.
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

CELL = 860             # the longest side of a layer on the sheet
HEAD = 58              # header strip above each layer
MARGIN = 30            # grid labels left and above each layer
GAP = 26
BG = (20, 20, 22)
FONTS = ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf")


def font(size: int):
    for f in FONTS:
        if Path(f).exists():
            try:
                return ImageFont.truetype(f, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size)
    except TypeError:  # Pillow < 10
        return ImageFont.load_default()


def col_name(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def grid_for(w: int, h: int, across: int = 8) -> tuple[int, int]:
    """(columns, rows) of roughly square cells, about `across` along the longer side."""
    if w >= h:
        return across, max(1, round(across * h / w))
    return max(1, round(across * w / h)), across


def checker(size, step=16):
    w, h = size
    im = Image.new("RGB", size, (58, 58, 62))
    d = ImageDraw.Draw(im)
    for y in range(0, h, step):
        for x in range((y // step) % 2 * step, w, 2 * step):
            d.rectangle([x, y, x + step - 1, y + step - 1], fill=(74, 74, 79))
    return im


def layer_tile(L, row: dict, size):
    """The layer at `size` on a checkerboard, with the overlays."""
    img = L.full()
    if img is None:
        tile = Image.new("RGB", size, (40, 40, 44))
        ImageDraw.Draw(tile).text((20, 20), "no image", fill=(200, 200, 200), font=font(22))
        return tile
    im = img.resize(size, Image.Resampling.LANCZOS)
    tile = checker(size)
    tile.paste(im.convert("RGB"), (0, 0), im.getchannel("A"))
    a = im.getchannel("A").point(lambda v: 255 if v >= 128 else 0)
    if "on" in L.maps:
        never = ImageChops.multiply(ImageChops.invert(L.maps["on"].resize(size, Image.Resampling.BILINEAR)), a)
        dark = Image.new("RGB", size, (0, 0, 0))
        tile = Image.composite(dark, tile, never.point(lambda v: round(v * 0.62)))
    if L.maps.get("fill_on") is not None and L.maps["fill_on"].getbbox():
        fo = L.maps["fill_on"].resize(size, Image.Resampling.BILINEAR).point(lambda v: 255 if v >= 128 else 0)
        tile = Image.composite(Image.new("RGB", size, (255, 0, 200)), tile, fo.point(lambda v: round(v * 0.38)))
        edge = ImageChops.subtract(fo.filter(ImageFilter.MaxFilter(5)), fo)
        tile = Image.composite(Image.new("RGB", size, (255, 60, 220)), tile, edge)
    return tile


def make_sheet(result: dict, out: Path) -> dict:
    """Write the sheet; return the Gradient Review context (panels, about) and the grid of each layer."""
    layers = [L for L in result["_objects"] if L.kind in ("image", "draw") and (L.full() is not None)]
    rows_by_name = {r["name"]: r for r in result["layers"]}
    n = len(layers)
    cols = 1 if n == 1 else 2 if n <= 4 else 3
    # every layer fits a CELL x CELL box at its own aspect
    fits = []
    for L in layers:
        w, h = L.size
        k = CELL / max(w, h)
        fits.append((max(1, round(w * k)), max(1, round(h * k))))
    col_w = [max(fits[i][0] for i in range(c, n, cols)) for c in range(cols)]
    row_h = [max(fits[i][1] for i in range(r * cols, min(n, (r + 1) * cols))) for r in range(math.ceil(n / cols))]
    W = GAP + sum(MARGIN + cw + GAP for cw in col_w)
    H = GAP + sum(HEAD + MARGIN + rh + GAP for rh in row_h)
    sheet = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(sheet)
    lines = Image.new("RGBA", (W, H), (0, 0, 0, 0))   # the grid, half transparent, laid over at the end
    g = ImageDraw.Draw(lines)
    f_head, f_sub, f_grid = font(24), font(17), font(14)
    panels, grids = [], {}
    for k, L in enumerate(layers):
        c, r = k % cols, k // cols
        x0 = GAP + sum(MARGIN + cw + GAP for cw in col_w[:c])
        y0 = GAP + sum(HEAD + MARGIN + rh + GAP for rh in row_h[:r])
        tw, th = fits[k]
        ix, iy = x0 + MARGIN, y0 + HEAD + MARGIN
        sheet.paste(layer_tile(L, rows_by_name.get(L.name, {}), (tw, th)), (ix, iy))
        row = rows_by_name.get(L.name, {})
        title = f"{k + 1} · {L.name}"
        bits = [f"z {L.z:g}" if isinstance(L.z, (int, float)) else None, f"{L.size[0]}×{L.size[1]} px"]
        if row.get("analysed"):
            f = row["seen_frac"] * 100
            bits.append(f"on screen {f:.0f}%" if f >= 1 or f == 0 else f"on screen {f:.2f}%")
        elif L.kind == "draw":
            bits.append("drawn by code")
        if row.get("animated"):
            bits.append("moves")
        d.text((x0 + MARGIN, y0 + 4), title, fill=(236, 236, 240), font=f_head)
        d.text((x0 + MARGIN, y0 + 32), "  ·  ".join(b for b in bits if b), fill=(150, 150, 160), font=f_sub)
        gc, gr = grid_for(*L.size)
        grids[L.name] = {"cols": gc, "rows": gr}
        for i in range(gc + 1):
            x = ix + round(i * tw / gc)
            g.line([(x + 1, iy), (x + 1, iy + th)], fill=(0, 0, 0, 70), width=1)
            g.line([(x, iy), (x, iy + th)], fill=(255, 255, 255, 105), width=1)
            if i < gc:
                cx = ix + round((i + 0.5) * tw / gc)
                d.text((cx, iy - MARGIN / 2), col_name(i), fill=(190, 190, 200), font=f_grid, anchor="mm")
        for j in range(gr + 1):
            y = iy + round(j * th / gr)
            g.line([(ix, y + 1), (ix + tw, y + 1)], fill=(0, 0, 0, 70), width=1)
            g.line([(ix, y), (ix + tw, y)], fill=(255, 255, 255, 105), width=1)
            if j < gr:
                cy = iy + round((j + 0.5) * th / gr)
                d.text((ix - MARGIN / 2, cy), str(j + 1), fill=(190, 190, 200), font=f_grid, anchor="mm")
        d.rectangle([ix - 1, iy - 1, ix + tw, iy + th], outline=(110, 110, 120))
        panels.append({"name": L.name, "rect": [round(ix / W, 5), round(iy / H, 5), round((ix + tw) / W, 5),
                                                round((iy + th) / H, 5)],
                       "meaning": f"layer {k + 1} '{L.name}', {L.size[0]}×{L.size[1]} px; grid {col_name(0)}–"
                                  f"{col_name(gc - 1)} × 1–{gr}; panel fractions × the layer's size = its pixels"})
    sheet = Image.alpha_composite(sheet.convert("RGBA"), lines).convert("RGB")
    sheet.save(out, quality=88)
    about = ("Every layer of the scene alone, back to front, on a grid (columns A, B…, rows 1, 2…). Darker = the camera "
             "never shows it during the shot. Magenta outline = fill the camera does show (what sat behind a front layer "
             "as painted): check it looks painted. Draw on any layer, or name cells in a note (\"mid C4–D5: move to the "
             "front layer\").")
    return {"about": about, "panels": panels, "grids": grids}
