#!/usr/bin/env python3
# Conferência de um episódio antes do render, sem olho humano: acusa o que hoje se pegaria só assistindo. Sai com código 1 se houver problema.
#   conferir.py <pasta das cenas> [--so a,b] [--sumicos] [--textos <pasta textos/>] [--saida relatorio.json]
# Câmera: refaz o caminho como o motor e acusa câmera rente ao chão, dentro de morro, fora do mapa, e chave a menos de 1 s de outra (chicote).
# Sumiços (--sumicos, mais lento): roda `motor mundo --sumicos` em cada cena. Textos: as línguas têm as mesmas chaves. Palavra da passagem: existe na página.
import json, math, os, subprocess, sys, unicodedata
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AQUI, "kit"))
a = sys.argv[1:]
def op(n, d=None):
    if n in a: i = a.index(n); v = a[i + 1]; del a[i:i + 2]; return v
    return d
def flag(n):
    if n in a: a.remove(n); return True
    return False
so, tx, rel, sumicos = op("--so"), op("--textos"), op("--saida"), flag("--sumicos"); pasta = a[0]
def catmull(pts):
    n = len(pts)
    def ponto(u):
        p = (n - 1) * u; i = int(math.floor(p)); w = p - i
        if i >= n - 1: i, w = n - 2, 1.0
        p0 = pts[i - 1] if i > 0 else [2 * pts[0][k] - pts[1][k] for k in range(3)]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < n else [2 * pts[n - 1][k] - pts[n - 2][k] for k in range(3)]
        d = lambda x, y: max(1e-4, sum((x[k] - y[k]) ** 2 for k in range(3)) ** 0.25)
        d0, d1, d2 = d(p0, p1), d(p1, p2), d(p2, p3); out = []
        for k in range(3):
            t1 = ((p1[k] - p0[k]) / d0 - (p2[k] - p0[k]) / (d0 + d1) + (p2[k] - p1[k]) / d1) * d1
            t2 = ((p2[k] - p1[k]) / d1 - (p3[k] - p1[k]) / (d1 + d2) + (p3[k] - p2[k]) / d2) * d1
            out.append(p1[k] + t1 * w + (-3 * p1[k] + 3 * p2[k] - 2 * t1 - t2) * w * w + (2 * p1[k] - 2 * p2[k] + t1 + t2) * w ** 3)
        return out
    return ponto
def alt1(x, z, q):
    d = math.hypot(x - q["pos"][0], z - q["pos"][1]) / q["raio"]
    if q.get("perfil") == "cone": 
        if d >= 1: return 0
        pe = max(0, min(1, (1 - d) / 0.2)); pe = pe * pe * (3 - 2 * pe)
        return q["altura"] * max(0, 1 - math.sqrt(d * d + 0.016)) ** q.get("expoente", 1.05) * pe / (1 - math.sqrt(0.016))
    return q["altura"] * math.exp(-d * d * 2.2)
def alt(x, z, m, lad=()):
    h = sum(alt1(x, z, q) for q in m)
    for la in lad:                 # dentro da faixa da ladeira, o chão é a rampa da rua
        best, yl = 1e9, 0; P = la["pontos"]
        for (ax, az, ay), (bx, bz, by) in zip(P, P[1:]):
            dx, dz = bx - ax, bz - az; u = max(0, min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz))); q = math.hypot(x - ax - dx * u, z - az - dz * u)
            if q < best: best, yl = q, ay + (by - ay) * u
        b, s = la.get("banda", 22), la.get("suave", 16); k = 1 - max(0, min(1, (best - b) / s)); k = k * k * (3 - 2 * k)
        h += (yl - h) * k
    return h
def camera(nome, c):
    r, cam = [], c.get("camera") or {}
    if not c.get("salas") and (cam.get("sequencia") or cam.get("orbita") or cam.get("mergulho")): r.append(f"{nome}: câmera de sequência, órbita ou mergulho: confira no olho, este verificador só lê chaves")
    ch = sorted(cam.get("chaves") or [], key=lambda k: k["t"])
    if not ch: return r
    M = c.get("mundo") or {}; S = (M.get("tamanho") or 240) / 2; mor = M.get("morros") or []
    # dentro de construção: {x, z, hx, hz, rot}
    caixas = [(k["pos"][0], k["pos"][1], (k.get("comp", 26)) / 2, (k.get("larg", 6)) / 2, k.get("rot", 0), k.get("alt", 3.2) + 3) for k in c.get("kallankas") or []]
    caixas += [(u["pos"][0], u["pos"][1], u.get("lado", 9) / 2, u.get("lado", 9) / 2, u.get("rot", 0), u.get("alt", 0.8) * u.get("degraus", 3)) for u in c.get("ushnus") or []]
    caixas += [(i["pos"][0], i["pos"][1], 3.7 * i.get("escala", 1.5), 5.6 * i.get("escala", 1.5), i.get("rot", 0), 9 * i.get("escala", 1.5)) for i in c.get("igrejas") or []]
    def dentro(p):
        for x, z, hx, hz, rot, h in caixas:
            a = math.radians(rot); dx, dz = p[0] - x, p[2] - z; lx = dx * math.cos(a) - dz * math.sin(a); lz = dx * math.sin(a) + dz * math.cos(a)
            if abs(lx) < hx and abs(lz) < hz and p[1] < alt(p[0], p[2], mor, M.get("ladeiras") or []) + h: return True
        for la in c.get("ladeiras") or []:      # miolo dos prédios da rua: passou da calçada e ainda abaixo do telhado
            w = la.get("largura", 7) / 2 + la.get("calcada", 1.1); F = la.get("fundo", 10); P = la["pontos"]
            for (ax, az), (bx, bz) in zip(P, P[1:]):
                dx, dz = bx - ax, bz - az; L2 = dx * dx + dz * dz; u = ((p[0] - ax) * dx + (p[2] - az) * dz) / L2
                if not 0 <= u <= 1: continue                # além da ponta da rua não há prédio
                lado = 1 if (p[0] - ax) * dz - (p[2] - az) * dx > 0 else -1
                if lado in la.get("lados", [-1, 1]) and w + 0.2 < math.hypot(p[0] - ax - dx * u, p[2] - az - dz * u) < w + F and p[1] < alt(p[0], p[2], mor, M.get("ladeiras") or []) + 16: return True
        return False
    def um(p, t):
        h = alt(p[0], p[2], mor, M.get("ladeiras") or [])
        if p[1] < h: return f"{nome}: câmera debaixo do chão perto de t={t:.1f} (y {p[1]:.1f}, chão {h:.1f}): a cena sai de cabeça para baixo"
        if p[1] < h + 1.2 + 0.9: return f"{nome}: câmera rente ao chão perto de t={t:.1f} (y {p[1]:.1f}, chão {h:.1f})"
        if abs(p[0]) > S or abs(p[2]) > S: return f"{nome}: câmera fora do mapa perto de t={t:.1f}"
        if dentro(p): return f"{nome}: câmera dentro de construção perto de t={t:.1f}"
        return None
    for x, y in zip(ch, ch[1:]):
        if not y.get("corte") and y["t"] - x["t"] < 1.0: r.append(f"{nome}: chave a {y['t'] - x['t']:.2f} s da anterior em t={y['t']} (vira chicote)")
    planos, atual = [], [ch[0]]
    for k in ch[1:]:
        if k.get("corte"): planos.append(atual); atual = [k]
        else: atual.append(k)
    planos.append(atual)
    for pl in planos:
        if len(pl) < 2:
            a = um(pl[0]["pos"], pl[0]["t"])
            if a: r.append(a)
            continue
        f = catmull([k["pos"] for k in pl])
        for i in range(0, 301):
            a = um(f(i / 300), pl[0]["t"] + (pl[-1]["t"] - pl[0]["t"]) * i / 300)   # tempo aproximado: o motor anda em tempo fluido
            if a: r.append(a); break
    return r
def passagem(nome, c):
    r = []; ab = c.get("abertura"); li = c.get("livro")
    if not ab or not li: return r
    def texto(e, lado):
        return json.dumps(((li["espalhos"][e] or {}).get(lado) or {}), ensure_ascii=False)
    for a_ in [ab, ab.get("saida")]:
        if not a_ or "palavra" not in a_: continue
        e, l, w = a_.get("espalhoIndice", 0), a_.get("lado", "dir"), a_["palavra"]
        if any(ch in w for ch in "?.!,;:") and not w.replace(".", "").isdigit(): r.append(f"{nome}: palavra da passagem com pontuação: '{w}' (vira uma caixa com o sinal)")
        if e >= len(li["espalhos"]): r.append(f"{nome}: espalhoIndice {e} não existe (são {len(li['espalhos'])})"); continue
        if w not in texto(e, l): r.append(f"{nome}: palavra '{w}' não está na página {e}/{l}")
        fr = a_.get("fraseTexto")
        if fr and fr not in texto(e, l): r.append(f"{nome}: frase '{fr[:40]}' não está na página {e}/{l} (o motor cai na palavra solta, sem avisar)")
    return r
# letras da matriz 5×7 (pos.js): o que não está aqui sai como célula vazia. Acentuada usa a letra base
LETRAS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdelovx0123456789".replace("2", "").replace("3", "").replace("4", "").replace("5", "").replace("6", "").replace("7", "").replace("8", "").replace("9", "")) | set("!\"#%&'*+,-./:;=@\\^`|~")
def palavra_filtro(nome, c):
    t_ = ((c.get("filtro") or {}).get("palavra") or {}).get("texto")
    if not t_: return []
    ruins = sorted({ch for ch in t_ if ch not in LETRAS and unicodedata.normalize("NFD", ch)[0] not in LETRAS})
    return [f"{nome}: filtro.palavra tem letra que a matriz não desenha: {' '.join(ruins)}"] if ruins else []
def marcas_imagem(nome, c):
    li = c.get("livro") or {}; r = []
    for k in li.get("marcas") or []:
        if k.get("tipo") not in ("apaga", "desenha") or "imagem" not in k: continue
        e, l = k.get("espalho", 0), k.get("lado", "dir"); ids = [b.get("id") for b in ((li["espalhos"][e].get(l) or {}).get("blocos") or []) if b.get("tipo") == "imagem"] if e < len(li.get("espalhos") or []) else []
        if k["imagem"] not in ids: r.append(f"{nome}: marca {k['tipo']} pede a imagem '{k['imagem']}', que não está em {e}/{l}")
    return r
def letras_lapis(nome, c):
    li = c.get("livro") or {}
    if li.get("alfabeto") != "lapis": return []
    tem = set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fontes", "lapis.json"), encoding="utf-8")))
    ab = c.get("abertura") or {}
    txt = [m["texto"].replace("\n", " ") for m in (li.get("marcas") or []) + (ab.get("marcas") or []) if m.get("tipo") == "nota"]
    for e in li.get("espalhos") or []:
        for l in ("esq", "dir"): txt += [t for b in ((e.get(l) or {}).get("blocos") or []) if b.get("tipo") == "mao" for t in ([b["texto"]] if isinstance(b["texto"], str) else b["texto"])]
    ruins = sorted({ch for t in txt for ch in t.upper() if ch != " " and ch not in tem and unicodedata.normalize("NFD", ch)[0] not in tem})
    return [f"{nome}: o alfabeto a lápis não tem: {' '.join(ruins)}"] if ruins else []
def midia(nome, c):
    r = []
    def anda(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "fontes": continue               # vão junto com o motor
                if k == "imagem" and x.get("tipo") in ("apaga", "desenha"): continue    # é o id do desenho na página, não um arquivo
                if k in ("arquivo", "imagem", "profundidade", "camadas") and isinstance(v, str):
                    q = v if v.startswith("/") else os.path.join(pasta, v)
                    if sys.platform != "win32" and not os.path.exists(q): r.append(f"{nome}: falta {q}")     # no Windows os caminhos do Mac só valem depois do noPC do motor
                else: anda(v)
        elif isinstance(x, list):
            for v in x: anda(v)
    anda(c); return r
try: cenas = so.split(",") if so else [m["cena"] for m in json.load(open(os.path.join(pasta, "montagem.json"), encoding="utf-8"))]
except FileNotFoundError: cenas = sorted(f[:-5] for f in os.listdir(pasta) if f.endswith(".json") and f not in ("extras.json",))
prob = []
for n in cenas:
    c = json.load(open(os.path.join(pasta, n + ".json"), encoding="utf-8"))
    prob += camera(n, c) + passagem(n, c) + midia(n, c) + palavra_filtro(n, c) + marcas_imagem(n, c) + letras_lapis(n, c)
    if sumicos and any(c.get(k) for k in ("exercitos", "batalha", "herois", "tropas", "quadrados", "cavalaria", "povo", "comboios", "liteiras")):
        r = subprocess.run(["node", os.path.join(AQUI, "motor.mjs"), "mundo", os.path.join(pasta, n + ".json"), "--sumicos", "--passo", "2"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        try: d = json.loads(r.stdout[r.stdout.index("{"):]); prob += [f"{n}: some/surge: {b}" for b in d["blocos"]]
        except Exception: prob.append(f"{n}: verificador de sumiços não rodou: {(r.stderr or '')[-160:]}")
if tx:
    from formato import conferir_textos
    prob += [f"textos: {l} sem {', '.join(v[:8])}{' ...' if len(v) > 8 else ''}" for l, v in conferir_textos(tx).items()]
print(f"{len(cenas)} cenas, {len(prob)} avisos"); print("\n".join(prob))
if rel: json.dump(prob, open(rel, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
sys.exit(1 if prob else 0)
