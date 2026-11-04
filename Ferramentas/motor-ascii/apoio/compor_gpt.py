#!/usr/bin/env python3
# Junta às camadas de uma foto o que o GPT Image gerou, sem tocar no que existe de verdade na foto.
#   compor_gpt.py <pasta da camada> --limpa limpa.png [--fig meio=meio.png --fig fundo=fundo.png]
# limpa.png: a mesma foto sem as pessoas. Entra só no buraco das camadas, no lugar do preenchimento da LaMa.
# --fig plano=imagem: as figuras de um plano só, completas, sobre magenta chapado (um plano por imagem: num plano mais à frente
# junto, o gerador desenha quem está na frente no lugar da parte escondida de quem está atrás). Entra só onde a figura estava
# escondida por um plano mais à frente, ou em buraco pequeno dentro dela. Rosto e tudo o que aparece na foto seguem com o pixel original.
# As duas imagens são alinhadas à foto (ECC afim) e têm o tom acertado pela área em comum; depois ganham o grão da foto.
# Grava fundo.png e regrava os cartões e cartoes.json na própria pasta (a primeira rodada guarda os recortes em _sam/).
import argparse, json, os, shutil
import cv2, numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument('pasta'); ap.add_argument('--limpa', required=True); ap.add_argument('--fig', action='append', default=[])
ap.add_argument('--restos', type=float, default=0, help='limiar (0,25 a 0,35) para tirar do fundo os restos finos de figura colados no buraco: bengala, fuzil, barra de calça. 0 desliga; não use em multidão')
ap.add_argument('--bom', type=float, default=0.3, help='distância ao magenta (0 a 1) a partir da qual o pixel gerado vale como cor da figura; o original usa 0,5, que troca por borrão o bege claro')
ap.add_argument('--oc', type=float, default=0.006, help='margem (fração da largura) em volta do plano da frente onde o gerado pode entrar; o original usa 0,006, que em figura pequena deixa um halo claro em volta')
ap.add_argument('--restos-teto', type=float, default=0.004, help='área máxima de um resto, em fração da foto (original: 0,004)')
ap.add_argument('--restos-perto', type=float, default=0.012, help='distância máxima do buraco, em fração da largura (original: 0,012)')
ap.add_argument('--tom', type=float, default=0.05, help='raio (fração da largura) do ajuste de tom do fundo limpo à foto; menor = acompanha mais o entorno (original: 0,05)')
a = ap.parse_args()
BOM_DIST = a.bom
os.chdir(a.pasta)

def le(p): return np.asarray(Image.open(p).convert('RGB')).astype(np.float32) / 255
def cinza(x): return cv2.cvtColor((x * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255

foto = le('foto.jpg'); H, W = foto.shape[:2]
d = json.load(open('cartoes.json'))
os.makedirs('_sam', exist_ok=True)
for c in d['cartoes']:
    if not os.path.exists('_sam/' + c['arquivo']): shutil.copy(c['arquivo'], '_sam/' + c['arquivo'])
if not os.path.exists('_sam/cartoes.json'): shutil.copy('cartoes.json', '_sam/cartoes.json')
d = json.load(open('_sam/cartoes.json'))

def alinha(src, ref, masc, larg=1536):
    """src (no tamanho de W x H) levada à foto, medindo só onde as duas mostram a mesma coisa"""
    e = larg / W; tam = (larg, round(H * e))
    s, r = cv2.resize(cinza(src), tam, interpolation=cv2.INTER_AREA), cv2.resize(cinza(ref), tam, interpolation=cv2.INTER_AREA)
    m = cv2.resize(masc.astype(np.uint8) * 255, tam, interpolation=cv2.INTER_NEAREST)
    warp = np.eye(2, 3, dtype=np.float32)
    try:
        ret, warp = cv2.findTransformECC(r, s, warp, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 300, 1e-6), m, 5)
    except cv2.error as err:
        print('ECC não convergiu, sem alinhar:', str(err)[:90]); return src
    print(f'  alinhamento: correlação {ret:.3f}, desvio {warp[0, 2] / e:.1f}, {warp[1, 2] / e:.1f} px, escala {warp[0, 0]:.4f}, {warp[1, 1]:.4f}')
    warp = warp.copy(); warp[:, 2] /= e
    return cv2.warpAffine(src, warp, (W, H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)

def acerta_tom(src, ref, masc, sig):
    """soma a src a diferença de baixa frequência para a ref, medida só na máscara e espalhada pelo resto"""
    e = 0.25; p = lambda x: cv2.resize(x, None, fx=e, fy=e, interpolation=cv2.INTER_AREA)
    m = p(masc.astype(np.float32)); sm, rf = p(src), p(ref)
    if rf.ndim == 3:
        ms = m[..., None]
    else:
        ms = m
    def norm(s):
        pa = cv2.GaussianBlur(m, (0, 0), s * e) + 1e-4
        um = cv2.GaussianBlur((rf - sm) * ms, (0, 0), s * e)
        return um / (pa[..., None] if um.ndim == 3 else pa), pa
    perto, pp = norm(sig); longe, _ = norm(sig * 4)
    w = np.clip(pp * 6, 0, 1); w = w[..., None] if perto.ndim == 3 else w
    dif = perto * w + longe * (1 - w)
    return np.clip(src + cv2.resize(dif, (W, H), interpolation=cv2.INTER_CUBIC), 0, 1)

def grao(mascara, im):
    """devolve o grão medido na foto onde a imagem veio do gerador"""
    y = cinza(foto); hf = y - cv2.GaussianBlur(y, (0, 0), 1.2); loc = cv2.blur(hf * hf, (15, 15))
    sd = min(float(np.sqrt(np.percentile(loc[~(mascara > 0.5)], 30))), 4 / 255)
    n = cv2.GaussianBlur(np.random.default_rng(7).standard_normal((H, W)).astype(np.float32), (0, 0), 0.7); n = n / n.std() * sd
    return np.clip(im + (n * mascara)[..., None], 0, 1)

def alfa_do(c):
    im = Image.open('_sam/' + c['arquivo']).convert('RGBA'); x, y = round(c['caixa'][0] * W), round(c['caixa'][1] * H)
    al = np.zeros((H, W), np.float32); ar = np.asarray(im)[..., 3].astype(np.float32) / 255
    y2, x2 = min(H, y + ar.shape[0]), min(W, x + ar.shape[1]); al[y:y2, x:x2] = ar[:y2 - y, :x2 - x]
    return al

cartoes = sorted(d['cartoes'], key=lambda c: -c['prof'])   # da frente para trás
alfas = {c['nome']: alfa_do(c) for c in cartoes}

# --- o fundo ---
print('fundo:', a.limpa)
bur = np.asarray(Image.open('buraco.png').convert('L').resize((W, H))).astype(np.float32) / 255
lp = cv2.resize(le(a.limpa), (W, H), interpolation=cv2.INTER_LANCZOS4)
fora = cv2.erode((bur < 0.5).astype(np.uint8), np.ones((31, 31), np.uint8)) > 0
lp = alinha(lp, foto, fora)
lp = acerta_tom(lp, foto, fora, W * a.tom)
# restos de figura fora do buraco (bengala, fuzil, barra de calça): só mancha pequena, colada nele, onde a foto e a imagem limpa divergem muito
if a.restos > 0:
    dif = cv2.GaussianBlur(np.abs(cinza(foto) - cinza(lp)), (0, 0), 1.5)
    perto = cv2.dilate((bur > 0.5).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(W * a.restos_perto) | 1, int(W * a.restos_perto) | 1)))
    n_c, rot, st, _ = cv2.connectedComponentsWithStats(((dif > a.restos) & (perto > 0)).astype(np.uint8), connectivity=8)
    resto = np.zeros((H, W), np.uint8); teto = a.restos_teto * W * H
    for i in range(1, n_c):
        if 80 <= st[i, cv2.CC_STAT_AREA] <= teto: resto[rot == i] = 1
    resto = cv2.dilate(resto, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(W * 0.003) | 1, int(W * 0.003) | 1)))
    print(f'  restos fora do buraco: {resto.sum() / (W * H):.3f} da foto')
    bur = np.maximum(bur, resto.astype(np.float32))
m = cv2.GaussianBlur(np.clip(bur, 0, 1), (0, 0), W * 0.0022); m = np.maximum(m, bur)
m = cv2.GaussianBlur(m, (0, 0), W * 0.001)
fundo = grao(m, foto * (1 - m[..., None]) + lp * m[..., None])
Image.fromarray((fundo * 255 + 0.5).astype(np.uint8)).save('fundo.png')

# --- as figuras ---
figs = dict(x.split('=', 1) for x in a.fig)
frente = np.zeros((H, W), np.float32)
r_oc = max(3, int(W * a.oc)) | 1
kern = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r_oc, r_oc))
kern2 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r_oc * 2 + 1, r_oc * 2 + 1))
for c in cartoes:
    n = c['nome']
    if n in figs:
        print('figura:', n, figs[n])
        gen = cv2.resize(le(figs[n]), (W, H), interpolation=cv2.INTER_LANCZOS4)
        # magenta vira transparente; o alinhamento usa o que já existe do próprio plano
        dist = np.sqrt((gen[..., 0] - 1) ** 2 + gen[..., 1] ** 2 + (gen[..., 2] - 1) ** 2) / np.sqrt(3)
        ga = np.clip((dist - 0.2) / 0.18, 0, 1).astype(np.float32)
        fixo = cv2.erode(((alfas[n] > 0.9) & (ga > 0.9)).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0   # só onde a figura existe E o gerado mostra conteúdo (recortes colados em magenta)
        e = 1536 / W; tam = (1536, round(H * e))
        s_, r_ = cv2.resize(cinza(gen), tam, interpolation=cv2.INTER_AREA), cv2.resize(cinza(foto), tam, interpolation=cv2.INTER_AREA)
        mk = cv2.resize(fixo.astype(np.uint8) * 255, tam, interpolation=cv2.INTER_NEAREST)
        warp = np.eye(2, 3, dtype=np.float32)
        try:
            ret, warp = cv2.findTransformECC(r_, s_, warp, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 300, 1e-6), mk, 5)
            print(f'  alinhamento: correlação {ret:.3f}, desvio {warp[0, 2] / e:.1f}, {warp[1, 2] / e:.1f} px, escala {warp[0, 0]:.4f}, {warp[1, 1]:.4f}')
            warp = warp.copy(); warp[:, 2] /= e
            gen = cv2.warpAffine(gen, warp, (W, H), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
            ga = cv2.warpAffine(ga, warp, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=0)
        except cv2.error as err:
            print('  ECC não convergiu, sem alinhar:', str(err)[:90])
        # tira o magenta: fecha as rachaduras finas dentro da figura e refaz a cor das bordas pelos vizinhos
        ga = cv2.morphologyEx(ga, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        ga = cv2.erode(ga, np.ones((5, 5), np.uint8))
        dist2 = np.sqrt((gen[..., 0] - 1) ** 2 + gen[..., 1] ** 2 + (gen[..., 2] - 1) ** 2) / np.sqrt(3)
        bom = cv2.erode((np.minimum(gen[..., 0], gen[..., 2]) - gen[..., 1] < 0.06).astype(np.uint8) & (dist2 > BOM_DIST).astype(np.uint8), np.ones((7, 7), np.uint8)).astype(np.float32)
        pa = cv2.GaussianBlur(bom, (0, 0), 5) + 1e-4
        viz = cv2.GaussianBlur(gen * bom[..., None], (0, 0), 5) / pa[..., None]
        gen = gen * bom[..., None] + viz * (1 - bom[..., None])
        escondido = cv2.dilate((frente > 0.3).astype(np.uint8), kern)
        al8 = (alfas[n] > 0.5).astype(np.uint8)
        furos = cv2.morphologyEx(al8, cv2.MORPH_CLOSE, kern2) & (1 - al8)
        aceita = (escondido | furos) > 0
        add = cv2.GaussianBlur((ga * aceita).astype(np.float32), (0, 0), 1.6)
        alfa_novo = np.maximum(alfas[n], add)
        alfa_novo = np.maximum(alfa_novo, cv2.morphologyEx(alfa_novo, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))))
        # tom da figura gerada: pela área em comum com o recorte original, espalhado para a parte nova
        comum = (alfas[n] > 0.9) & (ga > 0.9)
        g2 = acerta_tom(gen, foto, comum, W * 0.018) if comum.sum() > 500 else gen
        al3 = cv2.GaussianBlur(alfas[n], (0, 0), 1.2)[..., None]
        rgb = foto * al3 + g2 * (1 - al3)
        rgb = grao(np.clip(add - alfas[n], 0, 1), rgb)
        ys, xs = np.where(alfa_novo > 0.01)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        cor = (np.dstack([rgb, alfa_novo])[y0:y1, x0:x1] * 255 + 0.5).astype(np.uint8)
        Image.fromarray(cor, 'RGBA').save(c['arquivo'])
        c['caixa'] = [float(x0 / W), float(y0 / H), float((x1 - x0) / W), float((y1 - y0) / H)]
        print(f'  {n}: área {alfas[n].sum() / (W * H):.3f} -> {alfa_novo.sum() / (W * H):.3f} da foto')
    frente = np.maximum(frente, alfas[n])
if figs: json.dump({**d, 'cartoes': sorted(cartoes, key=lambda c: c['prof'])}, open('cartoes.json', 'w'), ensure_ascii=False, indent=1)
print('ok', os.getcwd())
