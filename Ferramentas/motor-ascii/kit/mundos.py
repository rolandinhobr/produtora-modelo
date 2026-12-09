# Mundos dos episódios do lançamento: o que é de cada época, pronto para a cena. O episódio pode mudar tudo com temaExtra e com os campos da cena.
#   EP 02: ANDES, cajamarca(), ESPANHOIS, INCAS, liteira_inca()      EP 03: WATERLOO, FRANCESES, BRITANICOS, PRUSSIANOS, quadrado(), carga()
import math
from formato import *

# ---------- EP 02: Cajamarca, 16 de novembro de 1532 ----------
CORDILHEIRA = [{"pos": [-150, -170], "raio": 90, "altura": 78}, {"pos": [-30, -200], "raio": 100, "altura": 92}, {"pos": [110, -190], "raio": 95, "altura": 84}, {"pos": [190, -80], "raio": 80, "altura": 66}, {"pos": [-200, -30], "raio": 80, "altura": 60}]
ANDES = {"tamanho": 480, "densidade": 0.8, "morros": CORDILHEIRA + [{"pos": [-60, 80], "raio": 40, "altura": 10}, {"pos": [70, 90], "raio": 46, "altura": 14}]}
NEVE = {"alturas": [{"de": 22, "ate": 34, "cor": "#5e584c", "borda": 6}, {"de": 46, "ate": 58, "cor": "#f2efe6", "borda": 7}]}   # temaExtra: picos brancos, para a cordilheira alta; as serras de Cajamarca não têm neve permanente
PRACA = dict(x=[-40, 40], z=[-34, 34])    # a praça de Cajamarca: cerca de 80 m de lado na escala da cena

def cajamarca(centro=(0, 0), lado=64, fundo=40, alt_muro=2.6):
    """a praça: muro de pedra, três kallankas em volta (onde os espanhóis se escondem), o ushnu no meio e a saída para o campo do inca"""
    cx, cz = centro; m = lado / 2
    muros = [{"pontos": [[cx - m, cz + m], [cx - 6, cz + m]], "altura": alt_muro, "cor": "#8e8270"}, {"pontos": [[cx + 6, cz + m], [cx + m, cz + m]], "altura": alt_muro, "cor": "#8e8270"}]
    kallankas = [{"pos": [cx - m - 3, cz], "rot": 90, "comp": lado * 0.9, "portas": 9}, {"pos": [cx + m + 3, cz], "rot": -90, "comp": lado * 0.9, "portas": 9}, {"pos": [cx, cz - m - 3], "rot": 0, "comp": lado * 0.9, "portas": 9}]
    return {"muros": muros, "kallankas": kallankas, "ushnus": [{"pos": [cx, cz], "lado": 9, "degraus": 3}]}, {"clareiras": [{"pos": [cx, cz], "rx": m + 10, "rz": m + 10}]}

def cajamarca_triangular(centro=(0, 0), lado=110, alt_muro=1.3, portas=11):
    """a praça de 1532: triângulo com muro baixo de terra e poucas portas, kallankas de vãos abertos em dois lados e o fortim de pedra, com escada, no vértice de trás.
    Devolve (campos da cena, campos do mundo, kallankas): cena(**campos, mundo={**ANDES, **mun}); saida_kallanka(kallankas[i], porta, ...) solta a cavalaria"""
    cx, cz = centro; h = lado * 0.866; A, B, C = [cx, cz - h * 0.6], [cx - lado / 2, cz + h * 0.4], [cx + lado / 2, cz + h * 0.4]    # A fica no fundo; o lado BC é a frente, com as portas
    terra = "#a08a68"
    muros = [{"pontos": [A, B], "altura": alt_muro, "cor": terra}, {"pontos": [A, C], "altura": alt_muro, "cor": terra}]
    for a_, b_ in ((-0.5, -0.09), (-0.05, 0.05), (0.09, 0.5)): muros.append({"pontos": [[cx + a_ * lado, B[1]], [cx + b_ * lado, B[1]]], "altura": alt_muro, "cor": terra})
    def sala(p, q):
        mx, mz = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2; dx, dz = q[0] - p[0], q[1] - p[1]; L = math.hypot(dx, dz); r_ = math.degrees(math.atan2(-dz, dx))
        nx, nz = math.sin(math.radians(r_)), math.cos(math.radians(r_))                      # +z local do salão: a frente, virada para o miolo da praça
        if nx * (cx - mx) + nz * (cz - mz) < 0: r_ += 180; nx, nz = -nx, -nz
        return {"pos": [round(mx + nx * 6, 1), round(mz + nz * 6, 1)], "rot": round(r_, 2), "comp": round(L * 0.62, 1), "larg": 7, "alt": 3.6, "portas": portas}
    kallankas = [sala(A, B), sala(A, C)]
    forte = {"pos": [A[0], A[1] + 7], "lado": 11, "degraus": 3, "alt": 1.5, "escada": True}
    return {"muros": muros, "kallankas": kallankas, "ushnus": [forte]}, {"clareiras": [{"pos": [cx, cz], "rx": lado * 0.62, "rz": h * 0.62}]}, kallankas

def saida_kallanka(k, porta, destino, n=12, t0=0.0, vel=9.0, definicao=None, espaco=2.4):
    """cavaleiros em fila, do escuro do salão, pelo vão `porta` (0 a portas-1), até `destino` [[x, z], ...]. Vai em cena(cavalaria=[...]). Quem espera fica dentro, debaixo do teto"""
    r_ = math.radians(k.get("rot", 0)); x = ((porta + 0.5) / k.get("portas", 7) - 0.5) * k.get("comp", 26); L = k.get("larg", 6) / 2
    mundo = lambda lx, lz: [round(k["pos"][0] + lx * math.cos(r_) + lz * math.sin(r_), 2), round(k["pos"][1] - lx * math.sin(r_) + lz * math.cos(r_), 2)]
    return {"pontos": [mundo(x, -L * 0.3), mundo(x, L), mundo(x, L + 4)] + [list(p) for p in destino], "n": n, "colunas": 1, "t0": t0, "vel": vel, "tipo": "soldado", "def": definicao or {k_: v for k_, v in ESPANHOIS.items() if k_ not in ("armaSemTiro", "atira")}, "arma": "lanca", "espaco": espaco, "pelagem": ["#5a3820", "#2c1c12", "#6e4526", "#3a2416", "#d8d0c0"]}

def varredores(pontos, n=6, inicio=8.0, vel=1.0, escala=1.35):
    """quem varre o caminho na frente da liteira: fila curvada, em passo lento"""
    return [{"caminho": {"pontos": pontos, "inicio": inicio - i * 1.1, "vel": vel, "lat": (-1) ** i * 1.2}, "escala": escala, "tipo": "sertanejo", "pose": "varre", "arma": False, "kit": {"tronco": "troncoUnku", "cabeca": "cab5", "chapeu": "llautu", "canela": "canelaAlper", "ante": "anteCamisa", "mochila": False}, "cor": {"roupa": "#e6dcc2" if i % 2 else "#a8291c", "calca": "#8a5e44", "pele": "#8a5e44"}} for i in range(n)]

def anel_de_fogo(centro, raio, n=2500, surge=None, apaga=None, largura=None, tam=0.4):
    """fogueiras em volta do vale, nascendo e apagando uma a uma, pelo ângulo. Vai em cena(fogueiras=[...]). surge/apaga: {'t', 'dur'}"""
    return {"anel": {"centro": list(centro), "raio": raio, "largura": largura or raio * 0.16}, "n": n, "tam": tam, **({"surge": surge} if surge else {}), **({"apaga": apaga} if apaga else {})}

def cavaleiro_inca(pos=None, caminho=None, escala=1.35, cor="#a8291c", pelagem="#3a2416", arma="lanca"):
    """um herói de túnica a cavalo: silhueta na crista (pos) ou andando (caminho). Vai em cena(herois=[...])"""
    return {**({"pos": pos} if pos else {"caminho": caminho}), "escala": escala, "tipo": "sertanejo", "pose": "monta", "arma": arma, "cavalo": {"cor": pelagem}, "kit": {"tronco": "troncoUnku", "cabeca": "cab5", "chapeu": "llautu", "canela": "canelaAlper", "ante": "anteCamisa", "mochila": False}, "cor": {"roupa": cor, "calca": "#8a5e44", "pele": "#8a5e44"}}

def chasqui(pontos, inicio=0.0, t0=0.0, vel=7.0, para=None, escala=1.35, pose_fim=False):
    """corredor de túnica. pose_fim=True: fica parado com as mãos nos joelhos, em `pos` (pontos é o lugar)"""
    k = {"tronco": "troncoUnku", "cabeca": "cab5", "chapeu": "llautu", "canela": "canelaAlper", "ante": "anteCamisa", "mochila": False}; c = {"roupa": "#e6dcc2", "calca": "#8a5e44", "pele": "#8a5e44"}
    if pose_fim: return {"pos": pontos, "escala": escala, "tipo": "sertanejo", "pose": "maosJoelhos", "arma": False, "kit": k, "cor": c}
    return {"caminho": {"pontos": pontos, "inicio": inicio, "t0": t0, "vel": vel, **({"para": para} if para else {})}, "escala": escala, "tipo": "sertanejo", "arma": False, "kit": k, "cor": c}

def lhamas(pontos, n=10, inicio=0.0, vel=1.3, carga=True, escala=1.7):
    """fila de lhamas com ou sem carga. Vai em cena(tropas=[...])"""
    return {"lhama": True, "pontos": pontos, "n": n, "inicio": inicio, "vel": vel, "escala": escala, "espaco": 1.7, "semCarga": not carga, "cores": ["#efe6d4", "#d8c8a6", "#8a6a48", "#5e4630", "#f4ecd8"], "corCarga": "#a8291c"}

INCAS = {"tronco": "troncoUnku", "chapeus": ["llautu"], "roupa": ["#a8291c", "#e6dcc2", "#2e5a8a", "#c9a23a", "#6e3a8c", "#3a6e4a", "#d8cbb0"], "calca": ["#a8795a", "#8a5e44"], "pele": ["#a8795a", "#8a5e44", "#94684c"], "corChapeu": ["#2a1a12", "#3a2418"], "canela": "canelaAlper", "ante": "anteCamisa", "mochila": False, "cabecas": ["cab0", "cab5", "cab7", "cab6"], "armaBranca": "maca", "atira": 0, "armaSemTiro": ["maca", "maca", "lanca"]}
ESPANHOIS = {"tronco": ["troncoCouraca", "troncoCouraca", "troncoCamisa"], "chapeus": ["morriao"], "roupa": ["#6e3a2a", "#3a3a44", "#8a6a3a", "#2e2e34"], "calca": ["#3a2c22", "#5a4630", "#2a2a30"], "pele": ["#d8b08c", "#c99a74"], "corChapeu": ["#b8bcc0"], "canela": "canelaBota", "ante": "anteFarda", "mochila": False, "cabecas": ["cab1", "cab2", "cab4", "cab3"], "armaBranca": "sabre", "armaFogo": ["arcabuz"], "atira": 0.1, "armaSemTiro": ["sabre", "lanca", "lanca"]}   # poucos arcabuzes: Pizarro tinha uma dúzia
ATAHUALPA = {"tronco": "troncoUnku", "cabeca": "cab0", "chapeu": "mascapaicha", "canela": "canelaAlper", "ante": "anteCamisa", "mochila": False}

def liteira_inca(pontos, inicio=None, vel=1.0, para=None, escala=1.35, carregadores=8, cor_rei="#c9a23a", lat=1.0):
    """Atahualpa carregado: devolve (herois, liteira). Os carregadores andam em duas filas pelo mesmo caminho; a plataforma segue o meio deles.
    Some na cena: cena(herois=h, liteiras=[l]); se a cena tiver outros heróis, ponha estes primeiro, ou ajuste l['seguir']"""
    hs, ids = [], []; filas = carregadores // 2
    inicio = (filas - 1) * 1.1 + 0.5 if inicio is None else inicio      # todo mundo já no caminho, senão a fila nasce empilhada no ponto 0
    for i in range(carregadores):
        fila = i // 2
        h = {"fase": 0.0, "caminho": {"pontos": pontos, "inicio": inicio - fila * 1.1, "vel": vel, "lat": lat if i % 2 else -lat, **({"para": para} if para else {})}, "escala": escala, "tipo": "sertanejo", "pose": "parado", "arma": False,
             "kit": {"tronco": "troncoUnku", "cabeca": "cab5", "chapeu": "llautu", "canela": "canelaAlper", "ante": "anteCamisa", "mochila": False}, "cor": {"roupa": "#c9a23a" if i < 2 else "#a8291c", "calca": "#8a5e44", "pele": "#8a5e44"}}
        hs.append(h); ids.append(i)
    meio = (filas - 1) * 1.1 / 2
    rei = {"caminho": {"pontos": pontos, "inicio": inicio - meio, "vel": vel, **({"para": para} if para else {})}, "escala": escala * 1.1, "tipo": "sertanejo", "pose": "sentado", "carregado": True, "dy": 0.22, "arma": False, "kit": ATAHUALPA, "cor": {"roupa": cor_rei, "calca": "#8a5e44", "pele": "#94684c"}}
    hs.append(rei)
    return hs, {"seguir": ids, "escala": escala, "lat": lat}

# ---------- EP 02: o mundo depois: Potosí e Cusco ----------
CERRO_RICO = {"pos": [0, -150], "raio": 150, "altura": 118, "perfil": "cone", "cor": "#9c4a2c", "tons": ["#8e4630", "#9c4a2c", "#a85a38", "#a05034", "#b0663e", "#94563e", "#b87048"]}
POTOSI = {"tamanho": 480, "densidade": 0.35, "morros": [CERRO_RICO, {"pos": [-210, -60], "raio": 70, "altura": 22}, {"pos": [220, -40], "raio": 80, "altura": 26}], "clareiras": [{"pos": CERRO_RICO["pos"], "rx": 170, "rz": 170}]}

# luz de plano geral: a névoa das luzes do canal foi feita para ~170 de distância e engole a montanha a 300
CEU_POTOSI = luz_com(POENTE, nevoaPerto=340, nevoaLonge=820)
MANHA_CUSCO = luz_com(AMANHECER, nevoaPerto=300, nevoaLonge=760, nevoa="#f4cfa0", solForca=3.6)

def templo_prata(pos, rot=0, comp=30, larg=10, alt=4.6, fiadas=4, por=26, brilho=None, lavrada=True):
    """templo de muro inca com fiadas de placas de prata na parede da frente (+z). brilho {'t', 'dur'}: o sol passa pelas placas. Vai em cena(templos=[...])"""
    return {"pos": list(pos), "rot": rot, "comp": comp, "larg": larg, "alt": alt, "lavrada": lavrada, "placas": {"fiadas": fiadas, "por": por, **({"brilho": brilho} if brilho else {})}}

def muro_inca(pontos, altura=3.2, pedra=(1.1, 0.62), lavrada=True):
    """muro de pedra lavrada poligonal (lavrada=False: a pedra almofadada de antes), com talude e fiadas que afinam para cima; a frente fica à direita de quem anda pelos pontos. Vai em cena(murosIncas=[...])"""
    return {"pontos": [list(p) for p in pontos], "altura": altura, "pedra": list(pedra), "lavrada": lavrada}

def ladeira(pontos, largura=6.5, banda=22, apaga=None, postes=None, andares=2.4, estilo="andino", **k):
    """rua em rampa com prédios sobre muro inca, postes, fios e calçamento de pedra em degraus baixos. pontos: [[x, z, y], ...] com a altura do chão em cada ponto.
    Devolve (campos da cena, campos do mundo): cena(**campos, mundo={...ANDES, **mun}). apaga {'t', 'dur'}: as lâmpadas apagam, de um ponto ao outro"""
    p2 = [[p[0], p[1]] for p in pontos]
    cena = {"ladeiras": [{"pontos": p2, "largura": largura, "andares": andares, **({"estilo": estilo} if estilo else {}), "lavrada": True, **({"apaga": apaga} if apaga else {}), **({"postes": postes} if postes is not None else {}), **k}],
            "lajes": [{"pontos": p2, "largura": largura, "reta": True, "passo": 0.6, "alto": 0.3, "sobe": -0.08, "funda": 1.3, "classe": 2, "colunas": 6, "cores": ["#8e8270", "#a09280", "#7e7464", "#968a78"]}]}
    return cena, {"ladeiras": [{"pontos": [list(p) for p in pontos], "banda": banda, "largura": largura + 5}]}

def bairro(area, n=1500, tam=3.2, tijolo=0.35, rot=0):
    """casas às centenas para plano geral: reboco e telha no miolo, tijolo e laje na borda. Vai em cena(bairros=[...])"""
    return {"area": list(area), "n": n, "tam": tam, "tijolo": tijolo, "rot": rot}

def luzes_cidade(area, n=1400, apaga=None, surge=None, tam=0.28):
    """janelas e postes acesos no plano geral, apagando um a um. Vai em cena(fogueiras=[...])"""
    return {"area": list(area), "n": n, "tam": tam, "ordem": "sorte", "cores": ["#ffb45a", "#ffc878", "#ff9a3c", "#ffe0a0"], **({"apaga": apaga} if apaga else {}), **({"surge": surge} if surge else {})}

def letra_das_paredes(texto, forca=1.0):
    """filtro: a letra de parede e pedra escreve a palavra. Vai em ep.cena(..., filtro=letra_das_paredes(T('...'))). Só maiúsculas: a matriz 5×7 não tem o resto"""
    return {"palavra": {"texto": texto, "classe": 8, "classe2": 6, "forca": forca}}

def menina(pontos, inicio=0.0, t0=None, vel=1.25, para=None, escala=0.98, blusa="#8a2230", mochila="#2e5a8a", pele="#a8795a"):
    """criança de escola: tranças, saia com barra de tocapu, mochila. Vai em cena(herois=[...])"""
    return {"caminho": {"pontos": [list(p) for p in pontos], "inicio": inicio, "vel": vel, **({"t0": t0} if t0 is not None else {}), **({"para": para} if para else {})}, "escala": escala, "tipo": "sertanejo", "arma": False, "dy": 0.12,
            "kit": {"tronco": "troncoUniforme", "cabeca": "cabMenina", "chapeu": "semChapeu", "canela": "canelaMeia", "ante": "anteCamisa", "mochila": "mochilaEscolar"}, "cor": {"roupa": blusa, "calca": pele, "pele": pele, "mochila": mochila}}

# ---------- EP 03: Waterloo, 18 de junho de 1815 ----------
WATERLOO = {"tamanho": 360, "densidade": 0.85, "morros": [{"pos": [0, -70], "raio": 110, "altura": 6}, {"pos": [0, 80], "raio": 120, "altura": 7}], "trilhas": [{"pontos": [[8, 178], [4, 90], [0, 0], [-4, -90], [-8, -178]], "largura": 3.2, "ponte": False}]}
FRANCESES = {"tronco": "troncoCasaca", "chapeus": ["shako", "shako", "ursa"], "roupa": ["#27386e", "#2c4078", "#223262"], "calca": ["#d8d2c0", "#cfc8b4"], "pele": ["#d8b08c", "#c99a74", "#b8876a"], "corChapeu": ["#1a1a20", "#22222a"], "canela": "canelaBota", "ante": "anteFarda", "mochila": "mochilaLona", "armaFogo": ["fuzilBaioneta"], "armaBranca": "fuzilBaioneta", "baioneta": 1}
BRITANICOS = {"tronco": "troncoCasaca", "chapeus": ["shako"], "roupa": ["#a8281e", "#b03024", "#98241a"], "calca": ["#6e7078", "#d8d2c0"], "pele": ["#e0b898", "#d8a884"], "corChapeu": ["#1a1a20"], "canela": "canelaBota", "ante": "anteFarda", "mochila": "mochilaLona", "armaFogo": ["fuzilBaioneta"], "armaBranca": "fuzilBaioneta", "baioneta": 1}
PRUSSIANOS = {"tronco": "troncoCasaca", "chapeus": ["shako"], "roupa": ["#1e2a3e", "#252f46"], "calca": ["#3a3a44", "#2e2e36"], "pele": ["#e0b898", "#d8a884"], "corChapeu": ["#16161c"], "canela": "canelaBota", "ante": "anteFarda", "mochila": "mochilaLona", "armaFogo": ["fuzilBaioneta"], "armaBranca": "fuzilBaioneta", "baioneta": 1}
COURACEIROS = {"tronco": "troncoCouraca", "chapeus": ["capaceteCrina"], "roupa": ["#27386e"], "calca": ["#d8d2c0"], "pele": ["#d8b08c", "#c99a74"], "corChapeu": ["#c8ccd0"], "canela": "canelaBota", "ante": "anteFarda", "mochila": False}

# heróis de 1815: vão em cena(herois=[...]). pos ou caminho; cavalo: "#e8e2d4", pose: "monta", "continencia", "montaContinencia", "ouvidoNoChao"
def _heroi(kit, cor, pos=None, caminho=None, cavalo=None, pose=None, escala=1.35, arma=None, olha=None):
    h = {**({"pos": pos} if pos else {}), **({"caminho": caminho} if caminho else {}), "escala": escala, "tipo": "soldado", "arma": arma or False, "kit": {"mochila": False, "canela": "canelaBota", "ante": "anteFarda", **kit}, "cor": cor}
    if cavalo: h["cavalo"] = {"cor": cavalo}; h["pose"] = {None: "monta", "continencia": "montaContinencia"}.get(pose, pose)
    elif pose: h["pose"] = pose
    if olha is not None: h["olha"] = olha
    return h
def napoleao(pos=None, **k): return _heroi({"tronco": "troncoCapote", "cabeca": "cabNapoleao", "chapeu": "bicorne"}, {"roupa": "#8a8a84", "calca": "#e6dfc9", "pele": "#d8b08c", "chapeu": "#17171c"}, pos=pos, **k)
def wellington(pos=None, **k): return _heroi({"tronco": "troncoCapote", "cabeca": "cab7", "chapeu": "bicorneFrente"}, {"roupa": "#1e2638", "calca": "#e6dfc9", "pele": "#d8a884", "chapeu": "#17171c"}, pos=pos, **k)
def ney(pos=None, **k): return _heroi({"tronco": "troncoCasaca", "cabeca": "cabRuivo", "chapeu": "bicorneMarechal"}, {"roupa": "#27386e", "calca": "#e6dfc9", "pele": "#e0b898", "chapeu": "#17171c"}, pos=pos, **k)

def losango(pos, largura=150, cor="#f6d321", fundo="#2f8a3e", surge=None, proporcao=0.64, altura=0.5, rot=0):
    """losango no chão, sem letra, com o campo em volta: vai em cena(inscricoes=[...]). surge {'t', 'dur'}: sobe da terra"""
    return {"tipo": "relevo", "forma": "losango", "pos": list(pos), "largura": largura, "proporcao": proporcao, "cor": cor, "fundo": fundo, "altura": altura, "rot": rot, "chanfro": 0.3, "densidade": min(2.5, 700 / (largura * 1.14), 500 / (largura * proporcao * 1.14)), **({"surge": surge} if surge else {})}

def quadrado(centro, definicao=BRITANICOS, porLado=14, fileiras=3, inicio=0.0, salvas=(), baixas=(), rot=0, escala=1.35):
    """quadrado de infantaria; salvas: tempos dos tiros; baixas: [{'t', 'frac', 'dur'}]"""
    return {"centro": centro, "def": definicao, "porLado": porLado, "fileiras": fileiras, "inicio": inicio, "salvas": list(salvas), "baixas": list(baixas), "rot": rot, "escala": escala}
def clarao_salva(q, salvas, espaco=0.62):
    """clarões de cada salva, em volta do quadrado: some em cena(claroes=...)"""
    m = (q["porLado"] - 1) * espaco / 2 + q["fileiras"] * espaco; cx, cz = q["centro"]; L = []
    for t in salvas:
        for i in range(12):
            a = i / 12 * math.tau; L.append({"t": round(t + i * 0.01, 3), "pos": [round(cx + math.cos(a) * m * 1.15, 2), round(cz + math.sin(a) * m * 1.15, 2)], "y": 1.1, "escala": 1.6})
    return L
def carga(de, quadrados_alvo, n=60, inicio=0.0, vel=6.0, definicao=COURACEIROS, colunas=6, folga=1.5, largura=1.5, saida=None):
    """carga de cavalaria que chega ao quadrado e passa por ele a uma distância que a coluna inteira cabe, sem atravessar baioneta. Vai em cena(cavalaria=[...]).
    `de` tem de ficar fora do quadro: as filas de trás esperam ali, sobrepostas, até chegar a vez. `saida`: ponto fora do quadro onde a coluna termina; quem chega ao fim para ali, um em cima do outro"""
    pts = [list(de)]
    for q in quadrados_alvo:
        cx, cz = q["centro"]; ax = 1 if de[0] <= cx else -1
        m = (q["porLado"] - 1) * 0.31 + q["fileiras"] * 0.62
        if q.get("rot", 0) % 90: m *= 1.42                     # quadrado girado: mede pela diagonal
        m += (colunas - 1) / 2 * largura + 1.5 + folga         # meia coluna, meio cavalo e a folga
        pts += [[cx - ax * m, cz + m * 1.6], [cx - ax * m, cz], [cx - ax * m * 0.9, cz - m * 1.4], [cx + ax * m, cz - m * 1.6]]
    u, v = pts[-1], pts[-2]; L = math.hypot(u[0] - v[0], u[1] - v[1]) or 1
    pts.append(list(saida) if saida else [round(u[0] + (u[0] - v[0]) / L * 160, 1), round(u[1] + (u[1] - v[1]) / L * 160, 1)])
    return {"pontos": pts, "n": n, "colunas": colunas, "inicio": inicio, "vel": vel, "tipo": "soldado", "def": definicao, "arma": "sabre", "largura": largura, "espaco": 2.4, "pelagem": ["#5a3820", "#2c1c12", "#6e4526", "#3a2416"]}
