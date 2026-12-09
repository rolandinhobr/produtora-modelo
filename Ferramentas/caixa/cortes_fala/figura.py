"""Figura de uma emenda para quem não ouve: o bruto em volta de cada ponta, com o espectro, a altura da voz, as letras
que o modelo ouviu e o ponto de corte. O que fica fora do plano aparece escurecido.

Só PIL e numpy. Uma imagem por emenda (1500 × 760), pensada para ser lida por um modelo: o que importa é ver se há
letra ou voz do lado escurecido colada no corte.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from sinais import TAXA

LARG, ALT_P, MARG_E, TOPO = 1500, 300, 60, 78
RAIO = 0.7


def _fonte(tam):
    for nome in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
                 "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(nome, tam)
        except Exception:
            pass
    try:
        return ImageFont.load_default(tam)
    except TypeError:
        return ImageFont.load_default()


def _espectrograma(x, larg, alt):
    n, h = 400, 40  # 25 ms, 2,5 ms
    if len(x) < n + h:
        return Image.new("RGB", (larg, alt), (20, 20, 28))
    q = (len(x) - n) // h + 1
    idx = np.arange(q)[:, None] * h + np.arange(n)[None, :]
    S = np.abs(np.fft.rfft(x[idx] * np.hanning(n), 512))[:, :224]  # até 7 kHz
    D = 20 * np.log10(S + 1e-7)
    D = np.clip((D - (D.max() - 70)) / 70, 0, 1) ** 1.2
    g = (D.T[::-1] * 255).astype(np.uint8)
    cor = np.stack([np.clip(g * 1.0, 0, 255), np.clip(g * 0.85, 0, 255), np.clip(60 + g * 0.5, 0, 255)], -1)
    return Image.fromarray(cor.astype(np.uint8), "RGB").resize((larg, alt), Image.BILINEAR)


def _painel(im, dr, y0, lado, titulo, fora_depois):
    """Um painel: bruto de t−RAIO a t+RAIO. `fora_depois`: o lado direito do corte está fora do plano (saída)."""
    c, t = lado.c, lado.t
    a, b = max(0.0, t - RAIO), min(c.dur, t + RAIO)
    larg = LARG - MARG_E - 20
    im.paste(_espectrograma(c.x[int(a * TAXA):int(b * TAXA)], larg, ALT_P), (MARG_E, y0))

    def px(tt):
        return MARG_E + int((tt - a) / (b - a) * larg)

    xc = px(t)
    veu = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dv = ImageDraw.Draw(veu)
    if fora_depois:
        dv.rectangle([xc, y0, MARG_E + larg, y0 + ALT_P], fill=(0, 0, 0, 120))
    else:
        dv.rectangle([MARG_E, y0, xc, y0 + ALT_P], fill=(0, 0, 0, 120))
    im.alpha_composite(veu)
    dr = ImageDraw.Draw(im)
    f_p, f_m, f_g = _fonte(15), _fonte(19), _fonte(26)
    # altura da voz (F0), em verde, escala 60–400 Hz
    J = lado.J
    ant = None
    for k in range(len(J.t)):
        if a <= J.t[k] <= b and np.isfinite(J.f0[k]):
            yy = y0 + ALT_P - int((np.log2(J.f0[k] / 60) / np.log2(400 / 60)) * (ALT_P - 10)) - 5
            p = (px(J.t[k]), yy)
            if ant and p[0] - ant[0] < 8:
                dr.line([ant, p], fill=(80, 255, 120, 255), width=3)
            ant = p
        else:
            ant = None
    # corte
    dr.line([xc, y0 - 6, xc, y0 + ALT_P + 6], fill=(255, 60, 60, 255), width=3)
    dr.text((xc + 6, y0 + ALT_P - 24), f"corte {t:.3f}", font=f_m, fill=(255, 120, 120, 255))
    # letras e fim de palavra
    for ch, tt, _ in lado.esp:
        if a <= tt <= b:
            x = px(tt)
            if ch == "|":
                dr.line([x, y0, x, y0 + 26], fill=(255, 220, 60, 255), width=2)
            else:
                dr.text((x - 6, y0 + 2), ch, font=f_g, fill=(255, 255, 255, 255), stroke_width=2,
                        stroke_fill=(0, 0, 0, 255))
    # régua
    t0 = np.ceil(a * 10) / 10
    for tt in np.arange(t0, b, 0.1):
        x = px(tt)
        dr.line([x, y0 + ALT_P, x, y0 + ALT_P + 6], fill=(200, 200, 200, 255))
        dr.text((x - 18, y0 + ALT_P + 8), f"{tt:.1f}", font=f_p, fill=(200, 200, 200, 255))
    dr.text((MARG_E, y0 - 26), titulo, font=f_m, fill=(235, 235, 235, 255))
    return dr


def emenda(arquivo, la, lb, e):
    alt = TOPO + (ALT_P + 62) * (2 if lb is not None else 1) + 14
    im = Image.new("RGBA", (LARG, alt), (24, 24, 30, 255))
    dr = ImageDraw.Draw(im)
    f_t, f_m = _fonte(24), _fonte(17)
    dr.text((MARG_E, 8), f'Emenda {e.get("emenda")} · planos {e.get("planos")} · {e.get("nivel")}', font=f_t,
            fill=(255, 255, 255, 255))
    y = 40
    for p in e.get("problemas", [])[:2]:
        dr.text((MARG_E, y), f'{p["gravidade"]} ({p["onde"]}): {p["o_que"]}'[:170], font=f_m, fill=(255, 200, 120, 255))
        y += 19
    _painel(im, dr, TOPO + 28, la, "SAÍDA do plano (bruto). À direita do corte, escurecido: ficou fora. Letras = o que "
                                   "o modelo ouve; traço amarelo = fim de palavra; verde = altura da voz.", True)
    if lb is not None:
        _painel(im, dr, TOPO + 28 + ALT_P + 62, lb, "ENTRADA do plano seguinte (bruto). À esquerda do corte, "
                                                    "escurecido: ficou fora.", False)
    im.convert("RGB").save(arquivo, optimize=True)
    return arquivo
