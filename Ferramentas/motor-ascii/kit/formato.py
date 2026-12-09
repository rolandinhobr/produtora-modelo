# Kit do formato "E se": o que é do formato e não do episódio. Tirado de cenas4/base.py e gerar.py do EP 01 (Canudos).
# O episódio diz o que muda: mundo, voz, câmera e textos. Uso em LEIA-ME.md, "Kit do formato", e no molde kit/modelo/gerar.py.
#   from formato import *
#   ep = Episodio(trabalho, lingua="pt")      # lê textos/<lingua>.json e voz/<lingua>/
#   c = ep.cena(DIA, 30, mundo=..., inscricoes=[placar(ep.t("placar_1"), [0, 4], 30, t)], ...)
import copy, json, math, os, re, sys, unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
_P = os.path.join(AQUI, "presets")
_le = lambda n: json.load(open(os.path.join(_P, n + ".json"), encoding="utf-8"))

# ---------- look do canal ----------
_look = _le("look_filtro")
FILTRO, LUZ = _look["filtro"], _look["luz"]
FILTRO["perto"] = [0, 0]; FILTRO["aditivo"] = 0.3      # letra no quadro inteiro, inclusive de perto (teste de 03/11)
FILTRO["foco"] = {**FILTRO["foco"], "soGente": True, "fora": 0.5}
_cl = FILTRO["classes"]; _cl["forca"] = list(_cl["forca"]); _cl["dens"] = list(_cl["dens"])
_cl["forca"][1], _cl["forca"][2], _cl["forca"][6], _cl["forca"][8], _cl["forca"][9] = 0.5, 1.0, 0.8, 0.9, 0.9
_cl["dens"][2] = 0.85
FILTRO["fonte"] = '"Libre Baskerville", serif'    # sem isto, as caixas da passagem usam Menlo no Mac e outra fonte no PC
FILTRO["hash"] = "inteiro"     # sorteio igual em qualquer GPU; episódio novo já nasce assim. O EP 01 não usa, para não mudar
TEXTURA, TILT = {"ativo": False}, {"forca": 0}
_dia = _le("tema_dia")
DIA = dict(sol=_dia["sol"], temaExtra=_dia["temaExtra"], sombraMacia=_dia["sombraMacia"])
CORES_NOVAS = {k.lower(): v for k, v in _dia["_cores"].items()}
def _sobre(n):
    t = _le(n)
    return dict(sol=t["sol"], temaExtra={**_dia["temaExtra"], **t["temaExtra"]}, sombraMacia=_dia["sombraMacia"], filtro=t.get("filtro", {}))
AMANHECER_FATO, AMANHECER, CREPUSCULO, POENTE, NOITE = _sobre("tema_amanhecer_fato"), _sobre("tema_amanhecer"), _sobre("tema_crep"), _sobre("tema_poente"), _sobre("tema_noite")
NOITE["temaExtra"].update(sol="#88a4ee", solForca=1.55, ambiente=0.3, ambZen="#22346a", ambHor="#141e36", nevoaPerto=240, nevoaLonge=600)
PAPEL, TINTA, TERRA_VERMELHA = "#ecdfc0", "#20170d", "#8a3a2a"
GRADE = {"tons": [TINTA, "#94876f", PAPEL], "pontos": [0, 0.9], "gama": 0.85}     # fotos: rampa reta, da tinta ao papel

def luz_com(luz, **tema):
    """uma luz do canal com o tema do episódio por cima (cores do chão, espécies)"""
    return {**luz, "temaExtra": {**luz["temaExtra"], **tema}}

# fontes livres (fontes/, licença OFL): saem iguais no Mac e no PC. As do EP 01 (Baskerville, Bradley Hand) só existem no macOS
FONTES = [{"familia": "Libre Baskerville", "arquivo": "LibreBaskerville.ttf"}, {"familia": "Libre Baskerville", "arquivo": "LibreBaskerville-Italic.ttf", "estilo": "italic"}, {"familia": "Caveat", "arquivo": "Caveat.ttf"}]
FONTE_LIVRO, FONTE_MAO = '"Libre Baskerville", Georgia, serif', 'Caveat, cursive'

# ---------- tempos das passagens ----------
TC = dict(frase=1.6, palavra_t=2.6, caixas=3.2, cor=3.9, fim=5.4)     # entrada do livro no mundo
SAI = dict(frase=0.9, palavra_t=1.7, caixas=2.2, cor=2.8, fim=4.2)    # saída do mundo para o livro
XF, FUS = 0.3, 0.1
def tau(t_cena, P, T=TC): return t_cena - P - (T["fim"] - 1.0)        # tempo do mundo

SO_SERTAO = ("especies", "chao", "manchas", "campos", "rachaduras", "trilha", "margem", "leito", "agua", "chaoLuz", "relevo", "graoChao")

# ---------- a cena e as tabelas ----------
def _norm(s): return re.sub(r"[^\w]", "", unicodedata.normalize("NFC", s.lower()))
def junta(a, b):
    out = dict(a)
    for k, v in b.items(): out[k] = junta(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out

class Textos:
    """Toda palavra da cena vem daqui: textos/<lingua>.json. Chave faltando é erro, para o inglês não sair com português no meio."""
    def __init__(s, pasta, lingua):
        s.lingua, s.arq = lingua, os.path.join(pasta, f"{lingua}.json")
        s.d = json.load(open(s.arq, encoding="utf-8")) if os.path.exists(s.arq) else {}
        s.usadas = set()
    def __call__(s, chave, **k):
        if chave not in s.d: raise KeyError(f"texto '{chave}' falta em {s.arq}")
        s.usadas.add(chave); v = s.d[chave]
        return v.format(**k) if k and isinstance(v, str) else v

def conferir_textos(pasta):
    """as línguas têm as mesmas chaves? devolve {lingua: chaves que faltam}"""
    tab = {f[:-5]: json.load(open(os.path.join(pasta, f), encoding="utf-8")) for f in os.listdir(pasta) if f.endswith(".json")}
    todas = set().union(*[set(d) for d in tab.values()]) if tab else set()
    return {l: sorted(todas - set(d)) for l, d in tab.items() if todas - set(d)}

class Voz:
    """parágrafos de um bloco a partir de t0 no tempo da cena; .t('palavra') dá o tempo dela. pausas: {parágrafo: pausa antes dele}"""
    def __init__(s, ep, bloco, t0=0.0, de=1, ate=None, pausa=0.42, pausas=None):
        bloco = str(bloco).zfill(2) if not isinstance(bloco, str) else bloco
        ps = [p for p in ep.LP if p["bloco"] == bloco and p["i"] >= de and (ate is None or p["i"] <= ate)]
        if not ps: raise KeyError(f"bloco {bloco} sem parágrafos {de}-{ate}")
        s.ep, s.bloco, s.t0, s.itens, t = ep, bloco, t0, [], t0
        for k, p in enumerate(ps):
            if k: t += (pausas or {}).get(p["i"], pausa)
            s.itens.append((p, t)); t += p["dur"]
        s.fim = t
        s.clips = [[p["id"], round(tt, 3)] for p, tt in s.itens]
    def t(s, palavra, n=1, fim=False):
        for alt in palavra.split("|"):
            al, k = _norm(alt), 0
            for p, tt in s.itens:
                for a, z, w in s.ep.PAL[p["id"]]:
                    if _norm(w) == al or (len(al) > 3 and _norm(w).startswith(al)):
                        k += 1
                        if k == n: return tt + (z if fim else a)
        raise KeyError(f"'{palavra}' ({n}) não está no bloco {s.bloco}")

class Episodio:
    """trabalho/ de um episódio numa língua. As cenas saem em cenas_<lingua>/; os textos vêm de textos/<lingua>.json e a voz de voz/<lingua>/
    (lista_proc.json + proc/<id>.json, como o EP 01). Cada língua tem cenas e render próprios: o texto faz parte da imagem."""
    def __init__(s, trabalho, lingua, tema, semente, formato="16:9", qps=60):
        s.trab, s.lingua, s.tema, s.semente, s.formato, s.qps = trabalho, lingua, tema, semente, formato, qps
        s.t = Textos(os.path.join(trabalho, "textos"), lingua)
        s.saida = os.path.join(trabalho, f"cenas_{lingua}"); os.makedirs(s.saida, exist_ok=True)
        s.MONT, s.LAPIS, s.EXTRA, s.G = [], [], {}, {}
        lp = os.path.join(trabalho, "voz", lingua, "lista_proc.json")
        s.LP = json.load(open(lp, encoding="utf-8")) if os.path.exists(lp) else []
        s.PAL = {p["id"]: json.load(open(os.path.join(trabalho, "voz", lingua, "proc", p["id"] + ".json"), encoding="utf-8")) for p in s.LP}
    def voz(s, bloco, *a, **k): return Voz(s, bloco, *a, **k)
    def cena(s, luz, duracao, filtro=None, **k):
        # as luzes do canal nasceram no sertão: em outro tema, só a luz vale; chão e vegetação são do tema
        te = luz["temaExtra"] if s.tema == "sertaoPapel" else {k: v for k, v in luz["temaExtra"].items() if k not in SO_SERTAO}
        c = dict(fontes=FONTES, tema=s.tema, semente=s.semente, formato=s.formato, qps=s.qps, duracao=duracao, sol=luz["sol"], sombraMacia=luz.get("sombraMacia", 3), temaExtra=te,
                 filtro=junta(junta(FILTRO, luz.get("filtro", {})), filtro or {}), luz=LUZ, textura=TEXTURA, tiltshift=TILT)
        c.update(k); return c
    def cena_foto(s, dur, sl, seq, **k):
        return s.cena(DIA, dur, mundo={"tamanho": 240, "densidade": 0.05}, salas=[sl], asciiCurva=[[0, 0], [1, 0]], filtro={"grao": 0.006}, camera={"fov": 30, "sequencia": suaviza(seq)}, **k)
    def foto_ida(s, dur, e_idx, lado, ident, paginas, chaves_ant=None, viradas=(), marcas=(), ini=None):
        """só livro: da página atual até encher a tela com a foto ident"""
        ch = (ini or [HEAD(0)]) + (chaves_ant or []) + [FOTO(dur, e_idx, lado, ident)]
        return s.cena(DIA, dur, livro=livro(dur, paginas, ch, viradas=viradas, marcas=marcas, curva=[[0, 0], [0.8, 1], [dur - FUS - 0.6, 1], [dur - FUS, 0]]))
    def sala(s, n, **k):
        d = os.path.join(s.trab, "camadas", n)
        return {"imagem": d + "/foto.jpg", "profundidade": d + "/prof.png", "camadas": d, "fator": 1.0, "ar": 0.5, "corAr": "#6a5a44", "relevo": 0.55, "desfocoFrente": 0.8, "separa": 0.3, **GRADE, **k}
    def janela_e_se(s, nome, P, dur, T=TC, tem_saida=True):
        """a etiqueta só aparece no mundo, nunca em cima do texto do livro; vai para extras.json, que a montagem lê"""
        s.LAPIS.append([nome, round(P + T["cor"], 3), round(dur - (SAI["cor"] if tem_saida else 0), 3)])
    def gravar(s, nome, c, vozes, fusao=0.0):
        s.MONT.append({"cena": nome, "dur": round(c["duracao"], 3), "voz": [[b, round(t, 3)] for b, t in vozes], "fusao": fusao})
        novo, arq = json.dumps(c, ensure_ascii=False), os.path.join(s.saida, nome + ".json")
        if not os.path.exists(arq) or open(arq, encoding="utf-8").read() != novo: open(arq, "w", encoding="utf-8").write(novo)
    def fechar(s):
        json.dump(s.MONT, open(os.path.join(s.saida, "montagem.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        json.dump({"lapis": s.LAPIS, **s.EXTRA}, open(os.path.join(s.saida, "extras.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        nao = sorted(set(s.t.d) - s.t.usadas)
        if nao: print("textos sem uso:", ", ".join(nao))
        tot = sum(m["dur"] - m["fusao"] for m in s.MONT); print("cenas:", len(s.MONT), "duração:", f"{int(tot // 60)}:{tot % 60:04.1f}")

# ---------- câmera e foco ----------
def alt_em(x, z, morros): return sum(m["altura"] * math.exp(-((x - m["pos"][0]) ** 2 + (z - m["pos"][1]) ** 2) / (m["raio"] ** 2) * 2.2) for m in morros)
def gente(p, morros, dy=1.2): return [p[0], alt_em(p[0], p[1], morros) + dy, p[1]]
def K(t, alvo, dist, az=0, el=40, corte=False):
    """chave de câmera por alvo, distância, azimute e elevação (graus); corte=True começa um plano novo nela"""
    x, y, z = (alvo[0], 0, alvo[1]) if len(alvo) == 2 else alvo
    a, e = math.radians(az), math.radians(el)
    k = dict(t=round(t, 3), pos=[round(x + dist * math.sin(a) * math.cos(e), 2), round(y + dist * math.sin(e), 2), round(z + dist * math.cos(a) * math.cos(e), 2)], alvo=[x, y, z])
    if corte: k["corte"] = True
    return k
def cam(*ks, fov=30): return {"fov": fov, "fluido": True, "chaves": sorted(ks, key=lambda k: k["t"])}
def F(t, mundo, raio=0.16, suave=0.22, dur=1.0): return {"t": round(t, 3), "mundo": mundo, "raio": raio, "suave": suave, "dur": dur}   # foco: a voz nomeia, a grade se divide ali
def F0(t, dur=1.0): return {"t": round(t, 3), "nada": True, "dur": dur}

# ---------- livro ----------
HEAD = lambda t, z=0.9, cx=0, cy=750: {"t": t, "cabeca": {"z": z, "cx": cx, "cy": cy}}
FOTO = lambda t, e, lado, ident: {"t": t, "cabeca": {"foto": [e, lado, ident]}}
def nota(t, e, lado, texto, pos, tam=64, rot=-3, dur=1.2): return {"t": t, "dur": dur, "tipo": "nota", "espalho": e, "lado": lado, "texto": texto, "pos": pos, "tam": tam, "rot": rot}
def LER(t, lado, y, h=15, dx=0.0):
    z = y / 100 - 7.5; x = (5.5 if lado == "dir" else -5.5) + dx      # a linha fica no meio do quadro
    return {"t": t, "pos": [x, h, round(z + h * 0.42, 2)], "alvo": [x, 1, round(z, 2)]}
_ALFABETO = {}
def usar_lapis():
    """episódio novo: uma linha no começo do gerar.py. O bloco `mao` e as notas saem no alfabeto a lápis da casa, no lugar do Caveat. O EP 01 não chama isto"""
    _ALFABETO["alfabeto"] = "lapis"
def livro(dur, espalhos, chaves, viradas=(), marcas=(), curva=None, inicio=0, **k):
    return {**_ALFABETO, "fonte": FONTE_LIVRO, "fonteMao": FONTE_MAO, "duracao": dur, "costura": XF, "inicio": inicio, "espalhos": espalhos, "justifica": False, "luzCor": "#ffffff", "rebateCor": "#ffffff", "luz": 2.25, "rebate": 1.05, "vinheta": 0.28,
            "camera": {"fov": 30, "fluido": True, "chaves": chaves}, "viradas": list(viradas), "marcas": list(marcas), "curva": curva or [[0, 0], [1.2, 1], [max(1.3, dur - 1.6), 1], [dur - 0.3, 0]], **k}
def L_livro(P, paginas, meio=None, ini=None, viradas=(), marcas=()):
    return livro(P, paginas, (ini or [HEAD(0)]) + (meio or [{"t": 1.4, "pos": [-2, 22, 13], "alvo": [-1, 1, 0.5]}]) + [HEAD(P - XF)], viradas=viradas, marcas=marcas, curva=[[0, 0], [0.8, 1], [P - 1.3, 1], [P - XF, 0]])
txt = lambda *p, **k: {"tipo": "texto", "texto": list(p), **k}
img = lambda arq, leg, ident=None, grade=GRADE, larg=None: {"tipo": "imagem", "arquivo": arq, "legenda": leg, "id": ident, "grade": grade, **({"largura": larg} if larg else {})}
mao = lambda *linhas, tam=64, **k: {"tipo": "mao", "texto": list(linhas), "tam": tam, **k}
cita = lambda texto, fonte=None, **k: {"tipo": "citacao", "texto": texto, **({"fonte": fonte} if fonte else {}), **k}
def pag(folio, *blocos, topo=330, cab=None): return {"folio": folio, "topo": topo, **({"cabecalho": cab} if cab else {}), "blocos": list(blocos)}
def escrito(e, lado, i, t, dur=1.6):
    """a frase a lápis só aparece na hora de escrever (t no tempo da cena; 1e6 = ainda não)"""
    x = copy.deepcopy(e); b = x[lado]["blocos"][i]; b["t"] = t; b["dur"] = dur; return x

# ---------- palavra que vira mundo ----------
def palavra_mundo(P, ent, palavra, frase, saida=None, T=TC, lado="dir"):
    """abertura: a palavra da página vira caixas, e as caixas viram o mundo. saida={'espalhoIndice', 'lado', 'palavra', 'fraseTexto'} faz o caminho de volta"""
    a = {"prelude": P, "espalhoIndice": ent, "lado": lado, "palavra": palavra, "fraseTexto": frase, "zIni": 0.9, "cIni": [0, 750], **T}
    if saida: a["saida"] = {**saida, **SAI, "vIni": 0.0}     # a saída chega em repouso: a página seguinte começa parada
    return a

# ---------- costura foto, livro, mundo ----------
def suaviza(seq):
    """tangentes nas emendas dos segmentos da foto (monótonas): a velocidade não pula, e o que é parado continua parado"""
    v = [(g["f"][1] - g["f"][0]) / max(1e-3, g["ate"] - g["de"]) for g in seq]
    for i, g in enumerate(seq):
        if "m" in g: continue
        def j(a, b): return 0.0 if a * b <= 0 else 2 * a * b / (a + b)
        d = g["ate"] - g["de"]; g["m"] = [round(j(v[i - 1], v[i]) * d, 4) if i else 0.0, round(j(v[i], v[i + 1]) * d, 4) if i < len(seq) - 1 else 0.0]
    return seq
def voo_foto(dur, uv0, uv1, fm=0.3):
    """um arco só: a câmera vem andando da página, entra na foto até uv1 e sai sem parar de volta à página"""
    pico = FUS + (dur - 2 * FUS) * 0.6
    return [{"tipo": "sala", "sala": 0, "de": 0, "ate": FUS, "f": [0, 0], "uv": uv0}, {"tipo": "sala", "sala": 0, "de": FUS, "ate": pico, "f": [0, fm], "m": [fm * 0.9, 0], "uv": uv0, "uvFim": uv1},
            {"tipo": "sala", "sala": 0, "de": pico, "ate": dur - FUS, "f": [fm, 0], "m": [0, -fm * 0.9], "uv": uv1}, {"tipo": "sala", "sala": 0, "de": dur - FUS, "ate": dur, "f": [0, 0], "uv": uv1}]
def voz_na_foto(ep, bloco, de, palavra, d, vi=0.5, Pmin=1.8):
    """início da fala (no tempo da cena seguinte) para a página ter tempo de chegar à palavra"""
    tw = ep.voz(bloco, 0.0, de=de, ate=de).t(palavra); ini = max(-(d - FUS - vi), Pmin + TC["palavra_t"] - tw)
    return ini, d - FUS + ini

# ---------- céu de fato e de suposição ----------
def ceu_e_se(t_sai, entra=3.2):
    """fato tem céu de papel; a suposição pinta o céu na frente do espectador e devolve o papel antes de sair"""
    return [[0, 0], [entra, 1.2], [t_sai - 1.5, 1.2], [t_sai, 0]]
def ceu_e_se_sem_volta(entra=2.6): return [[0, 0], [entra, 1.2]]

# ---------- relevo, placar, lados da batalha ----------
RELEVO = {"tipo": "relevo", "altura": 0.12, "chanfro": 0.05, "fonte": FONTE_LIVRO, "cor": PAPEL, "borda": TINTA}
RELEVO_E_SE = {**RELEVO, "cor": "#ff6a4a", "borda": "#2a0806"}
def rel(texto, pos, largura, t, sub=None, rot=-8, dur=1.2, e_se=False):
    """texto em relevo no chão, nascendo no tempo t; papel nos fatos, lápis vermelho nas suposições. O retalho sempre cabe a letra inteira"""
    n = len(texto.replace(".", "")); tam = largura / (0.62 * max(n, len(texto) * 0.8)); tsub = min(0.5, 0.79 * n / len(sub)) if sub else 0
    prof = max(largura * (0.72 if sub else 0.5), tam * 1.3 + (tam * tsub * 2.4 if sub else 0))
    return {**(RELEVO_E_SE if e_se else RELEVO), "texto": texto, "pos": pos, "largura": largura, "rot": rot, "densidade": 9, "profundo": round(prof, 2), **({"sub": sub, "tamanhoSub": round(tsub, 3)} if sub else {}), **({"surge": {"t": round(t, 3), "dur": dur}} if t is not None else {})}
def troca_relevo(velho, novo, pos, largura, t, dur=2.4, rot=-8, sub_velho=None, sub_novo=None, e_se=False):
    """o nome velho afunda letra a letra e o novo sobe no lugar, atrasado meio tempo. Devolve as duas inscrições: cena(inscricoes=troca_relevo(...)).
    O velho já está no chão antes de t; os textos vêm da tabela da língua"""
    a = rel(velho, pos, largura, -2, sub=sub_velho, rot=rot, e_se=e_se); a.pop("surge", None); a["afunda"] = {"t": round(t, 3), "dur": dur}
    b = rel(novo, pos, largura, t + dur * 0.5, sub=sub_novo, rot=rot, dur=dur, e_se=e_se); b["surge"] = {**b["surge"], "letras": True}
    return [a, b]
def placar(a, b, pos, largura, t, sub=None, e_se=False, **k):
    """placar do formato: sempre 'N × M'"""
    return rel(f"{a} × {b}", pos, largura, t, sub, e_se=e_se, **k)
def lados(batalha, rotulos, t, largura=16):
    """batalha com os lados rotulados no chão, atrás da última fileira de cada um, para a massa não cobrir o nome. rotulos=(lado A, lado B)"""
    cx, cz = batalha["centro"]; dx, dz = batalha.get("dir", [0, -1]); L = math.hypot(dx, dz); dx, dz = dx / L, dz / L; g = batalha.get("gap", 26); esp = batalha.get("espaco", 0.82)
    def fora(d, sinal):
        p = g / 2 + d.get("fileiras", 4) * esp * 1.05 + 5 + largura * 0.2
        return [round(cx + sinal * dx * p, 1), round(cz + sinal * dz * p, 1)]
    return [rel(rotulos[0], fora(batalha["A"], -1), largura, t, rot=-4), rel(rotulos[1], fora(batalha["B"], 1), largura, t + 0.4, rot=4)]
