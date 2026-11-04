#!/usr/bin/env python3
"""Corta uma foto em camadas para a sala 2.5D: o chão (fundo) e os objetos em pé (cartões).

  camadas.py <foto> <profundidade.png> [--nucleo L,A] [--limiar 0.05] [--minimo 0.0015] [--saida PASTA]
  camadas.py <foto> <profundidade.png> --planos planos.json [--saida PASTA]     (silhuetas do segmentar.py)

Com --planos, os objetos vêm das silhuetas do SAM (obj_<nome>.png ao lado do planos.json, feitas pelo segmentar.py
no PC), juntados em planos: [{"nome": "frente", "objetos": [...], "prof": opcional}, ...]. Cada plano vira um
cartão com a figura inteira, na profundidade dos pés de quem está nele (o mais perto do grupo, para ninguém afundar).
Sem --planos, os objetos saem da própria profundidade (mais grosseiro: corta figuras no meio).

O chão é a profundidade sem o que se destaca dela (abertura morfológica com um núcleo de L × A da foto):
uma rampa contínua passa inteira, e o que é mais estreito que L ou mais baixo que A e mais perto que o chão em volta
vira objeto. Cada grupo de objetos vira um cartão (PNG com alfa, recortado na caixa dele) na profundidade dele.
Grava na pasta: cartoes.json, cartao_NN.png, chao_prof.png (16 bits, perto = claro), buraco.png (o que o
preenchimento deve refazer no fundo) e mascara_ver.jpg (para conferir o corte).
O fundo limpo (fundo.png) sai do preencher.py, no PC.
"""
import argparse, json, os
import numpy as np
from PIL import Image
from scipy import ndimage as nd

ap = argparse.ArgumentParser()
ap.add_argument('foto'); ap.add_argument('prof')
ap.add_argument('--nucleo', default='0.3,0.15', help='largura,altura do núcleo do chão, em fração da foto')
ap.add_argument('--limiar', type=float, default=0.05, help='quanto mais perto que o chão um ponto precisa estar')
ap.add_argument('--minimo', type=float, default=0.0015, help='área mínima de um cartão, em fração da foto')
ap.add_argument('--dividir', type=float, default=1.0, help='cartão com profundidade mais espalhada que isso vira dois (1 = nunca)')
ap.add_argument('--longe', type=float, default=0.0, help='objeto mais longe que isso fica no chão (relevo), sem cartão')
ap.add_argument('--pe', type=float, default=0.03, help='o recorte desce até o chão ficar mais perto que o objeto por isso')
ap.add_argument('--planos', help='planos.json com os objetos de cada plano (silhuetas obj_<nome>.png na mesma pasta)')
ap.add_argument('--crescer', type=float, default=0.04, help='o recorte do SAM cresce até isso (fração da largura) pelos vizinhos na mesma profundidade (armas, braços, mãos)')
ap.add_argument('--tolcrescer', type=float, default=0.08, help='quanto mais longe que a figura um vizinho pode estar para entrar no recorte')
ap.add_argument('--folga', type=float, default=0.008, help='folga do buraco em volta dos objetos, em fração da largura')
ap.add_argument('--saida')
a = ap.parse_args()

foto = Image.open(a.foto).convert('RGB'); W, H = foto.size
rgb = np.asarray(foto)
d = np.asarray(Image.open(a.prof)).astype(np.float32)
d = d / (d.max() or 1)
if d.shape != (H, W): d = np.asarray(Image.fromarray(d).resize((W, H), Image.BICUBIC))
saida = a.saida or os.path.splitext(a.foto)[0] + '_camadas'
os.makedirs(saida, exist_ok=True)

# o trabalho pesado numa escala menor (lado maior ~900 px); o recorte final volta à foto inteira
esc = min(1.0, 900 / max(W, H)); w, h = round(W * esc), round(H * esc)
ds = np.asarray(Image.fromarray(d).resize((w, h), Image.BILINEAR))
ds = nd.gaussian_filter(ds, 1.2)
planos = json.load(open(a.planos)) if a.planos else None
if planos:
    pasta = os.path.dirname(os.path.abspath(a.planos))
    sil = {n: np.asarray(Image.open(os.path.join(pasta, f'obj_{n}.png')).convert('L')) > 127 for pl in planos for n in pl['objetos']}
    for n in sil: sil[n] = nd.binary_fill_holes(nd.binary_closing(sil[n], iterations=2))
    uniao = np.zeros((H, W), bool)
    for m in sil.values(): uniao |= m
    # o chão sob os objetos: a profundidade em volta, espalhada para dentro (convolução normalizada)
    u = np.asarray(Image.fromarray(uniao.astype(np.uint8) * 255).resize((w, h), Image.BILINEAR)) > 20
    u = nd.binary_dilation(u, iterations=3)
    val = (~u).astype(np.float32); acc = ds * val; peso = val.copy()
    for sg in (2, 6, 18, 54):
        falta = peso < 0.5
        if not falta.any(): break
        acc = np.where(falta, nd.gaussian_filter(ds * val, sg), acc); peso = np.where(falta, nd.gaussian_filter(val, sg), peso)
    ds_chao = np.where(u, acc / np.maximum(peso, 1e-4), ds)
else:
    ds_chao = ds
L, A = (float(x) for x in a.nucleo.split(','))
kx, ky = max(3, int(L * w) | 1), max(1, int(A * h) | 1)
# borda: estende a rampa para fora (reflexo ímpar), senão o chão achata na margem e a beirada vira objeto
py_, px_ = ky, kx
pad = np.pad(ds_chao, ((py_, py_), (px_, px_)), mode='reflect', reflect_type='odd')
chao = nd.grey_opening(pad, size=(ky, kx))[py_:-py_, px_:-px_]
chao = nd.gaussian_filter(chao, max(2, 0.01 * w))
chao = np.minimum(chao, ds_chao)
obj = (ds - chao) > a.limiar
obj = nd.binary_opening(obj, iterations=1)
obj = nd.binary_closing(obj, iterations=3)
obj = nd.binary_fill_holes(obj)
rot, n = nd.label(nd.binary_dilation(obj, iterations=2))
rot = rot * obj

# crescer pela profundidade: o SAM perde partes finas presas à figura (fuzil, braço estendido, mão, o que pende
# embaixo da mesa); elas estão na mesma profundidade da figura e se destacam do chão, então entram no recorte
if planos and a.crescer > 0:
    r = max(2, round(a.crescer * w))
    baixa = {nm: np.asarray(Image.fromarray(M.astype(np.uint8) * 255).resize((w, h), Image.BILINEAR)) > 127 for nm, M in sil.items()}
    usados = np.zeros((h, w), bool)   # o que já foi pego por um crescimento (cada pixel fica num cartão só)
    for nm, M in sil.items():
        ml = baixa[nm]
        if not ml.any(): continue
        # nunca entra na silhueta de outro objeto: senão o mesmo pedaço aparece em dois cartões (duplicado na paralaxe)
        outros = np.zeros((h, w), bool)
        for o, mo in baixa.items():
            if o != nm: outros |= mo
        outros = nd.binary_dilation(outros, iterations=2) | usados
        dref = float(np.median(ds[ml]))
        cand = (ds > dref - a.tolcrescer) & ((ds - chao) > a.limiar * 0.6) & nd.binary_dilation(ml, iterations=r) & ~outros
        g = nd.binary_propagation(ml, mask=cand | ml) & ~ml; usados |= g
        g = nd.binary_opening(g, iterations=1) if g.sum() > 50 else g
        if g.any():
            G = np.asarray(Image.fromarray(g.astype(np.uint8) * 255).resize((W, H), Image.BILINEAR)) > 127
            sil[nm] = M | G
            print(f'  {nm}: +{G.sum() / max(1, M.sum()):.0%} pela profundidade')
    uniao = np.zeros((H, W), bool)
    for m in sil.values(): uniao |= m

cartoes = []
for pl in planos or []:
    M = np.zeros((H, W), bool)
    for nm in pl['objetos']: M |= sil[nm]
    m = np.asarray(Image.fromarray(M.astype(np.uint8) * 255).resize((w, h), Image.BILINEAR)) > 127
    # profundidade dos pés de cada objeto (o fundo da silhueta), e o plano fica no mais perto deles
    pes = []
    for nm in pl['objetos']:
        ms = np.asarray(Image.fromarray(sil[nm].astype(np.uint8) * 255).resize((w, h), Image.BILINEAR)) > 127
        ys, xs = np.nonzero(ms)
        if not len(ys): continue
        base = ys >= ys.max() - max(2, 0.08 * (ys.max() - ys.min()))
        pes.append(max(float(np.median(ds[ys[base], xs[base]])), float(chao[ys.max(), xs[base]].max()) + 0.01))
    cartoes.append({'mascara': m, 'M': M, 'prof': float(pl.get('prof', max(pes))), 'nome': pl['nome']})
for i in range(1, (0 if planos else n) + 1):
    m = rot == i
    if m.sum() < a.minimo * w * h: continue
    vals = ds[m]
    partes = [m]
    if np.percentile(vals, 90) - np.percentile(vals, 10) > a.dividir:
        corte = (np.percentile(vals, 10) + np.percentile(vals, 90)) / 2
        partes = [p for p in (m & (ds >= corte), m & (ds < corte)) if p.sum() >= a.minimo * w * h * 0.5]
    for p in partes:
        # pé: quem está em pé tem a profundidade do chão onde pisa, então o corte para antes dele; desce cada coluna
        # enquanto o chão não fica mais perto que o objeto (pernas, base de poste)
        po = np.percentile(ds[p], 60)
        ys, xs = np.nonzero(p); alt = ys.max() - ys.min() + 1
        # (cada coluna compara com a profundidade do próprio pé do recorte: num grupo, a média engana)
        for x in np.unique(xs):
            y = ys[xs == x].max() + 1; ref = ds[y - 1, x]
            while y < h and y - ys.max() < 0.6 * alt and ds[y, x] <= ref + a.pe and ds[y, x] >= ref - 3 * a.pe: p[y, x] = True; y += 1
        p = nd.binary_opening(p, iterations=1)
        if np.percentile(ds[p], 60) < a.longe: continue
        ys, xs = np.nonzero(p)
        # profundidade do cartão: a do objeto, nunca atrás do chão onde ele pisa (senão o chão come o pé)
        base = ys.max(); pe = chao[max(0, base - 2):base + 1, xs.min():xs.max() + 1].max()
        prof = float(max(np.percentile(ds[p], 60), pe + 0.01))
        cartoes.append({'mascara': p, 'prof': prof})

cartoes.sort(key=lambda c: c['prof'])
todos = np.zeros((h, w), bool)
info = []
for j, c in enumerate(cartoes):
    m = c['mascara']; todos |= m
    # máscara na foto inteira: borda puxada 1 px para dentro e suavizada (sem auréola do chão)
    if 'M' in c:
        M = nd.gaussian_filter(nd.binary_erosion(c['M'], iterations=1).astype(np.float32), 1.2)
    else:
        M = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)).astype(np.float32) / 255
        M = nd.gaussian_filter(np.clip((M - 0.5) * 2 + 0.5, 0, 1), 0.8)
        M = np.clip((M - 0.15) / 0.85, 0, 1)
    ys, xs = np.nonzero(M > 0.01)
    mg = 4
    x0, x1 = max(0, xs.min() - mg), min(W, xs.max() + 1 + mg); y0, y1 = max(0, ys.min() - mg), min(H, ys.max() + 1 + mg)
    rgba = np.dstack([rgb[y0:y1, x0:x1], (M[y0:y1, x0:x1] * 255).astype(np.uint8)])
    nome = f'cartao_{j:02d}.png'
    Image.fromarray(rgba, 'RGBA').save(os.path.join(saida, nome))
    info.append({'arquivo': nome, 'nome': c.get('nome', nome), 'prof': round(c['prof'], 4), 'caixa': [x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H]})

# buraco para o preenchimento: os objetos, com folga (a borda do objeto não pode sobrar no fundo)
if planos:
    buraco = nd.distance_transform_edt(~uniao) <= max(4, a.folga * W)
    Image.fromarray((buraco * 255).astype(np.uint8)).save(os.path.join(saida, 'buraco.png'))
else:
    buraco = nd.binary_dilation(todos, iterations=max(3, round(a.folga * w)))
    Image.fromarray((buraco * 255).astype(np.uint8)).resize((W, H), Image.NEAREST).save(os.path.join(saida, 'buraco.png'))
Image.fromarray((np.asarray(Image.fromarray(chao).resize((W, H), Image.BICUBIC)).clip(0, 1) * 65535).astype(np.uint16)).save(os.path.join(saida, 'chao_prof.png'))
json.dump({'foto': os.path.abspath(a.foto), 'tamanho': [W, H], 'cartoes': info}, open(os.path.join(saida, 'cartoes.json'), 'w'), indent=1)

# conferência: cada cartão numa cor sobre a foto, mais o chão
ver = (np.asarray(foto.resize((w, h))).astype(np.float32) * 0.55)
cores = np.array([[230, 80, 60], [60, 170, 230], [240, 200, 40], [120, 220, 90], [220, 90, 220], [250, 140, 40], [90, 230, 210]], np.float32)
for j, c in enumerate(cartoes): ver[c['mascara']] = ver[c['mascara']] * 0.4 + cores[j % len(cores)] * 0.6
chao8 = np.dstack([(chao.clip(0, 1) * 255)] * 3)
Image.fromarray(np.vstack([ver, chao8]).astype(np.uint8)).save(os.path.join(saida, 'mascara_ver.jpg'), quality=88)
print(f'{len(info)} cartões em {saida}:', ', '.join(f"{i['nome']} prof {i['prof']}" for i in info))
