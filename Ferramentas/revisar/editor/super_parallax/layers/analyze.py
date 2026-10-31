"""What a camera move does to a scene's layers, from a scene description (super-parallax/scene/1).

All pixel work runs in Pillow at reduced working sizes: the frame at a quarter, each layer at most WORK_LAYER px on its
long edge. That is plenty to find holes, fills the camera shows, doubled content and upscaling, and it keeps a
25-sample analysis of a six-layer scene to a few seconds.

Words used here:
- *seen*: a layer pixel inside the frame and not hidden by a layer in front of it, at some sample time.
- *fill*: layer pixels that sit behind a front layer at rest, where the split layers line up as painted. In a
  painting cut into layers, that part of a back layer was never painted: someone filled it in. *Fill on screen* is
  fill the camera shows. Moving objects (animated layers) have no fill and hide none.
- *plate* and *object*: plates are the pieces of a painting cut into layers; at rest they share the painting's box.
  An object has a box of its own (a balloon, a cloud cutout, a fire). The description can say so (`role`).
- *doubled*: at the first frame, a front layer covers content in a back layer that looks the same (same colours,
  same texture). When the layers slide apart, it shows twice.
"""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

FRAME_DIV = 4          # frame working size = frame / 4 (480 x 270 for 1080p)
WORK_LAYER = 640       # layer working size: long edge at most this
HOLE_MIN = 0.001       # report holes over 0.1 % of the frame
DOUBLE_MIN = 0.0015    # report doubled content over 0.15 % of the frame
UPSCALED = 1.02        # report layers drawn over 1.02× their own pixels in the delivered picture


# ---------------------------------------------------------------------- affine helpers (3x3, row-major)
def css(m):  # CSS matrix(a, b, c, d, e, f): x' = a x + c y + e, y' = b x + d y + f
    a, b, c, d, e, f = m
    return [[a, c, e], [b, d, f], [0.0, 0.0, 1.0]]


def mul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def inv(A):
    (a, b, c), (d, e, f) = A[0], A[1]
    det = a * e - b * d
    if abs(det) < 1e-12:
        raise ValueError("singular layer transform")
    ia, ib, id_, ie = e / det, -b / det, -d / det, a / det
    return [[ia, ib, -(ia * c + ib * f)], [id_, ie, -(id_ * c + ie * f)], [0.0, 0.0, 1.0]]


def scale(sx, sy=None):
    return [[sx, 0.0, 0.0], [0.0, sx if sy is None else sy, 0.0], [0.0, 0.0, 1.0]]


def pil(M):
    """Pillow's AFFINE data: for each OUTPUT pixel, where to sample the INPUT. Give it the output->input map."""
    return (M[0][0], M[0][1], M[0][2], M[1][0], M[1][1], M[1][2])


def warp(img, size, out_to_in, fill=0):
    return img.transform(size, Image.Transform.AFFINE, pil(out_to_in), resample=Image.Resampling.BILINEAR,
                         fillcolor=fill)


def count(mask, thr=128) -> int:
    h = mask.histogram()
    return sum(h[thr:])


def thresh(img, thr=128):
    return img.point(lambda v: 255 if v >= thr else 0)


def bbox_frac(mask, size):
    bb = mask.getbbox()
    if not bb:
        return None
    w, h = size
    return [round(bb[0] / w, 3), round(bb[1] / h, 3), round(bb[2] / w, 3), round(bb[3] / h, 3)]


def from_data_url(url: str):
    head, data = url.split(",", 1)
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGBA")


# ---------------------------------------------------------------------- the analysis
class Layer:
    def __init__(self, i: int, spec: dict, base: Path):
        self.i, self.spec = i, spec
        self.name, self.kind = spec.get("name", f"layer{i}"), spec.get("kind", "image")
        self.z, self.screen = spec.get("z"), bool(spec.get("screen"))
        src = spec.get("src")
        self.src = (base / src).resolve() if src and not Path(src).is_absolute() else (Path(src) if src else None)
        self.img = None  # full-resolution RGBA, loaded on demand (the sheet needs it too)
        self.size = tuple(spec["size"]) if spec.get("size") else None
        if self.kind == "image" and self.src and self.src.exists():
            with Image.open(self.src) as im:
                self.size = im.size
            if spec.get("size") and tuple(spec["size"]) != self.size:
                self.size_note = f"described as {spec['size'][0]}×{spec['size'][1]}, file is {self.size[0]}×{self.size[1]}"
        self.analysed = self.kind == "image" and not self.screen and self.size is not None and bool(spec.get("affine"))
        self.stats: dict = {}
        self.maps: dict = {}

    def full(self):
        if self.img is None and self.src and self.src.exists():
            self.img = Image.open(self.src).convert("RGBA")
        return self.img

    def prepare_work(self):
        w, h = self.size
        self.s = min(1.0, WORK_LAYER / max(w, h))
        self.wsize = (max(1, round(w * self.s)), max(1, round(h * self.s)))
        im = self.full().resize(self.wsize, Image.Resampling.LANCZOS)
        self.work_rgb, self.work_a = im.convert("RGB"), im.getchannel("A")

    def F(self, m, fs):
        """layer working px -> frame working px, for the description's affine m."""
        return mul(scale(1 / fs), mul(css(m), scale(1 / self.s)))


def analyse(desc: dict, base: Path, out_scale: float = 1.0) -> dict:
    """out_scale: delivered px per frame px (2 for a 1920×1080 stage delivered in 4K). A layer drawn larger than its own
    pixels in the delivered picture is flagged as upscaled."""
    fw, fh = desc.get("frame", [1920, 1080])
    fs = FRAME_DIV
    FW, FH = round(fw / fs), round(fh / fs)
    frame_px = FW * FH
    times = desc["times"]
    layers = [Layer(i, l, base) for i, l in enumerate(desc["layers"])]
    for L in layers:
        if L.analysed:
            L.prepare_work()
            L.maps["seen"] = Image.new("L", L.wsize, 0)
        if L.analysed or L.kind == "draw" and L.size and L.spec.get("affine"):
            L.stats["max_scale"], L.stats["max_scale_t"] = 0.0, None
    _roles(layers, fw, fh)
    full = Image.new("L", (FW, FH), 255)
    holes = []          # (t, frac, bbox)
    first = {}          # the first sample, for doubled content and fill behind code-drawn layers

    for n, t in enumerate(times):
        alpha, rgb = {}, {}
        for L in layers:
            if L.screen:
                continue
            if "max_scale" in L.stats and L.kind == "draw":
                # a code-drawn layer that says where it drew its image: its scale. Its canvas is backed at the delivered
                # resolution, so it only limits when a lens push magnifies it (zoom, in delivered px per canvas px)
                m = (L.spec["affine"][n:n + 1] or [None])[0]
                if m:
                    zoom = ((L.spec.get("zooms") or [])[n:n + 1] or [1])[0] or 1
                    sc = abs(m[0] * m[3] - m[1] * m[2]) ** 0.5
                    if zoom > 1:
                        sc = max(sc, zoom / out_scale)
                    if sc > L.stats["max_scale"]:
                        L.stats["max_scale"], L.stats["max_scale_t"] = round(sc, 3), t
            if L.analysed:
                m = L.spec["affine"][n]
                Fi = inv(L.F(m, fs))
                a = warp(L.work_a, (FW, FH), Fi)
                op = (L.spec.get("opacity") or [1] * len(times))[n]
                if op is not None and op < 0.999:
                    a = a.point(lambda v, op=op: round(v * op))
                alpha[L.i] = a
                if n == 0:
                    rgb[L.i] = warp(L.work_rgb, (FW, FH), Fi)
                sc = abs(m[0] * m[3] - m[1] * m[2]) ** 0.5
                if sc > L.stats["max_scale"] and count(a, 8):        # only while it is in the frame and visible
                    L.stats["max_scale"], L.stats["max_scale_t"] = round(sc, 3), t
            elif L.kind == "html" and L.spec.get("opaque") and n < len(L.spec.get("rects") or []):
                # opaque markup (a CSS sky, a veil): its box, at its opacity
                op = (L.spec.get("opacity") or [1] * len(times))[n] or 0
                if op > 0.01:
                    x0, y0, x1, y1 = (v / fs for v in L.spec["rects"][n])
                    a = Image.new("L", (FW, FH), 0)
                    ImageDraw.Draw(a).rectangle([x0, y0, x1 - 1, y1 - 1], fill=round(255 * min(1, op)))
                    alpha[L.i] = a
            elif L.kind == "draw" and n < len(L.spec.get("alpha") or []) and L.spec["alpha"][n]:
                im = from_data_url(L.spec["alpha"][n])
                if im.size != (FW, FH):
                    im = im.resize((FW, FH), Image.Resampling.BILINEAR)
                alpha[L.i] = im.getchannel("A")
                if n == 0:
                    rgb[L.i] = im.convert("RGB")
        # front to back: what is still clear in front of each layer (all layers / code-drawn ones only)
        clear = full
        clear_before = {}
        for L in reversed(layers):
            if L.i not in alpha:
                continue
            clear_before[L.i] = clear
            clear = ImageChops.multiply(clear, ImageChops.invert(alpha[L.i]))
        # holes: frame pixels no layer covers (one-pixel slivers along edges don't count)
        hole = thresh(clear, 13).filter(ImageFilter.MinFilter(3))
        hn = count(hole)
        if hn / frame_px > HOLE_MIN:
            holes.append((t, hn / frame_px, bbox_frac(hole, (FW, FH))))
        # back into each layer: what is seen now (inside the frame, nothing in front)
        for L in layers:
            if not L.analysed or L.i not in clear_before:
                continue
            F = L.F(L.spec["affine"][n], fs)
            L.maps["seen"] = ImageChops.lighter(L.maps["seen"], warp(clear_before[L.i], L.wsize, F, fill=0))
            if n == 0:
                L.maps["F0"] = F
        if n == 0:
            first = {"alpha": alpha, "rgb": rgb}

    rest_fill = _rest_occlusion(layers, fs, FW, FH)
    out_layers, warnings = [], []
    for L in layers:
        row = {"i": L.i, "name": L.name, "kind": L.kind, "z": L.z, "size": list(L.size) if L.size else None,
               "screen": L.screen, "animated": bool(L.spec.get("animated")), "role": getattr(L, "role", None),
               "masked": bool(L.spec.get("masked")), "analysed": L.analysed, "src": str(L.src) if L.src else None}
        if "max_scale" in L.stats and not L.analysed:
            row.update(max_scale=L.stats["max_scale"], max_scale_t=L.stats["max_scale_t"])
        rest, blurs = L.spec.get("rest"), [b for b in (L.spec.get("blurs") or []) if b is not None]
        if rest and blurs and min(blurs) > 0:
            # the CSS blur in the layer's own pixels: from 1 px up, the blur is softer than any upscale of it would be
            row["blur_px"] = round(min(blurs) / ((abs(rest[0] * rest[3] - rest[1] * rest[2]) ** 0.5) or 1), 2)
        if L.analysed:
            opaque = thresh(L.work_a)
            on = ImageChops.multiply(thresh(L.maps["seen"]), opaque)
            L.maps["on"] = on
            k = 1 / (L.s * L.s)
            n_op = count(opaque)
            row.update(seen_frac=round(count(on) / n_op, 4) if n_op else 0.0, seen_px=round(count(on) * k),
                       max_scale=L.stats["max_scale"], max_scale_t=L.stats["max_scale_t"])
            if L.role == "plate" and not L.spec.get("masked"):  # fill belongs to plates; a CSS-masked one is unknown
                fill = rest_fill.get(L.i) or Image.new("L", L.wsize, 0)
                fill_on = ImageChops.multiply(fill, on).filter(ImageFilter.MinFilter(3))
                L.maps["fill_on"] = fill_on
                row.update(fill_on_px=round(count(fill_on) * k), fill_on_bbox=bbox_frac(fill_on, L.wsize))
            if getattr(L, "size_note", None):
                row["note"] = L.size_note
            if L.spec.get("approx"):   # the reason (older descriptions say only true: a rotation)
                why = L.spec["approx"] if isinstance(L.spec["approx"], str) else "rotated in the scene"
                row["note"] = f"{why}: placement approximate"
            if L.spec.get("masked"):
                row["note"] = "shaped by a CSS mask: its own alpha is used, so cover is approximate"
        out_layers.append(row)

    # holes, as runs of consecutive samples
    if holes:
        idx = {t: i for i, t in enumerate(times)}
        runs, cur = [], [holes[0]]
        for h in holes[1:]:
            if idx[h[0]] == idx[cur[-1][0]] + 1:
                cur.append(h)
            else:
                runs.append(cur)
                cur = [h]
        runs.append(cur)
        for r in runs:
            worst = max(r, key=lambda h: h[1])
            warnings.append({"kind": "hole", "t0": r[0][0], "t1": r[-1][0], "frac": round(worst[1], 4),
                             "bbox": worst[2], "worst_t": worst[0]})

    # doubled content: at the first frame a front layer covers, in a back layer, the same picture (same colours AND
    # the same fine detail); it shows twice if the camera ever uncovers that part of the back layer
    al, rg = first.get("alpha", {}), first.get("rgb", {})
    order = [L for L in layers if L.i in al and L.i in rg]
    hp = {}
    for L in order:
        g = rg[L.i].convert("L")
        hp[L.i] = ImageChops.subtract(g, g.filter(ImageFilter.GaussianBlur(2)), 1, 128)
    flat = Image.new("L", (FW, FH), 128)
    for a_i, A in enumerate(order):
        for B in order[a_i + 1:]:
            both = ImageChops.multiply(thresh(al[A.i]), thresh(al[B.i]))
            if not count(both):
                continue
            colour = ImageChops.difference(rg[A.i], rg[B.i]).convert("L").point(lambda v: 255 if v < 16 else 0)
            detail = ImageChops.difference(hp[A.i], hp[B.i]).point(lambda v: 255 if v < 6 else 0)
            texture = ImageChops.difference(hp[B.i], flat).point(lambda v: 255 if v > 7 else 0)
            dbl = ImageChops.multiply(ImageChops.multiply(both, colour), ImageChops.multiply(detail, texture))
            dbl = dbl.filter(ImageFilter.MinFilter(3))
            if A.analysed:  # only what the camera ever shows of the back copy
                shown = warp(A.maps["on"], (FW, FH), inv(A.maps["F0"]))
                dbl = ImageChops.multiply(dbl, thresh(shown))
            dn = count(dbl)
            if dn / frame_px > DOUBLE_MIN:
                warnings.append({"kind": "doubled", "back": A.name, "front": B.name, "frac": round(dn / frame_px, 4),
                                 "bbox": bbox_frac(dbl, (FW, FH))})

    for row in out_layers:
        if row.get("analysed") and row["seen_frac"] < 0.03:
            warnings.append({"kind": "unseen", "layer": row["name"], "frac": row["seen_frac"], "px": row["seen_px"],
                             "role": row.get("role")})
        if row.get("max_scale_t") is not None:
            row["max_scale_out"] = round(row["max_scale"] * out_scale, 3)
            if row["max_scale_out"] > UPSCALED and row.get("seen_frac", 1) > 0 and row.get("blur_px", 0) < 1:
                warnings.append({"kind": "upscaled", "layer": row["name"], "scale": row["max_scale"],
                                 "scale_out": row["max_scale_out"], "t": row["max_scale_t"]})
    return {"scene": desc.get("scene"), "query": desc.get("query", ""), "frame": [fw, fh], "out_scale": out_scale,
            "background": desc.get("background"),
            "duration": desc.get("duration"), "times": times, "layers": out_layers, "warnings": warnings,
            "_objects": layers}


def _roles(layers, fw, fh) -> None:
    """plate or object: the description's `role`, else plates share their box at rest with another layer (the
    pieces of one painting) or fill most of the frame; everything else is an object."""
    boxes = {}
    for L in layers:
        if L.analysed and L.spec.get("rest"):
            M = css(L.spec["rest"])
            w, h = L.size
            xs = [M[0][0] * x + M[0][1] * y + M[0][2] for x, y in ((0, 0), (w, h))]
            ys = [M[1][0] * x + M[1][1] * y + M[1][2] for x, y in ((0, 0), (w, h))]
            L.rest_box = tuple(round(v / 8) for v in (min(xs), min(ys), max(xs), max(ys)))
            boxes[L.rest_box] = boxes.get(L.rest_box, 0) + 1
    for L in layers:
        if L.spec.get("role") in ("plate", "object"):
            L.role = L.spec["role"]
        elif L.kind == "draw":
            L.role = "plate" if L.spec.get("rest_alpha") else None
        elif hasattr(L, "rest_box"):
            x0, y0, x1, y1 = (v * 8 for v in L.rest_box)
            covers = max(0, min(x1, fw) - max(x0, 0)) * max(0, min(y1, fh) - max(y0, 0)) >= 0.9 * fw * fh
            L.role = "plate" if boxes[L.rest_box] >= 2 or covers else "object"
        else:
            L.role = None


def _rest_occlusion(layers, fs, FW, FH) -> dict:
    """Per plate: the part covered by the plates in front of it at rest (as painted), in its working px. Objects
    are neither plates nor occluders here. A code-drawn plate counts only if the description gives its frame-space
    alpha at rest (`rest_alpha`)."""
    out = {}
    plates = [L for L in layers if not L.screen and getattr(L, "role", None) == "plate" and not L.spec.get("masked") and
              ((L.analysed and L.spec.get("rest")) or (L.kind == "draw" and L.spec.get("rest_alpha")))]
    for k, L in enumerate(plates):
        fronts = plates[k + 1:]
        if not L.analysed or not fronts:
            continue
        Fl = L.F(L.spec["rest"], fs)                       # L working px -> frame working px
        cover = Image.new("L", L.wsize, 0)
        for B in fronts:
            if B.analysed:   # B's alpha drawn into L's working space: L px -> frame -> B px
                a = warp(B.work_a, L.wsize, mul(inv(B.F(B.spec["rest"], fs)), Fl))
            else:            # a code-drawn plate's alpha at rest, in frame px at its own size
                im = from_data_url(B.spec["rest_alpha"]).getchannel("A")
                a = warp(im, L.wsize, mul(scale(im.size[0] / FW, im.size[1] / FH), Fl))
            cover = ImageChops.lighter(cover, a)
        out[L.i] = thresh(cover)
    return out


def load_description(path: Path) -> dict:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if d.get("schema") != "super-parallax/scene/1":
        raise SystemExit(f"super-parallax: {path} is not a scene description (schema super-parallax/scene/1)")
    return d
