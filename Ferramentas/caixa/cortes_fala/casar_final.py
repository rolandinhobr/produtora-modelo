"""Descobre, só pelo som, de que pedaço de qual bruto veio cada trecho da voz final, e onde estão as emendas.

Serve para conferir um corte feito em qualquer lugar (Resolve, script do projeto, narração recortada) sem depender de
lista de cortes: entram a voz final e os brutos; sai a lista de planos no formato do `ouvido conferir`.

Como:
1. o modelo de letras escreve a voz final e cada bruto (letra + tempo);
2. sequências de 9 letras iguais nos dois dão âncoras (tempo no final ↔ tempo no bruto); um Viterbi escolhe, letra a
   letra, o (bruto, deslocamento) que explica a fala com menos trocas. Cada troca é uma emenda;
3. o deslocamento de cada plano é afinado pela correlação da forma de onda, e a ponta de cada plano vai até o último
   quadro (10 ms) do final que ainda bate com aquele bruto.

Limites: precisa de fala (plano sem palavra não tem âncora); com música por cima da voz as letras rareiam (use a faixa
de voz, não a mixagem); velocidade alterada não casa.
"""
import collections
import hashlib
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import ouvido  # noqa: E402
from sinais import TAXA  # noqa: E402

K = 9            # letras por âncora
PASSO_D = 0.04   # quantização do deslocamento (s)
TROCA = 6.0      # custo de trocar de bruto ou de deslocamento
NADA = 1.2       # custo de uma letra sem âncora
SALTO = 0.010    # quadro da comparação fina


def _cache_letras(c):
    """Letras de um clipe inteiro, guardadas em ~/.cache/ouvido (pelo conteúdo do áudio)."""
    h = hashlib.sha1()
    h.update(str(len(c.x)).encode())
    h.update(c.x[::max(1, len(c.x) // 200000)].tobytes())
    arq = os.path.join(os.path.expanduser("~/.cache/ouvido"), h.hexdigest()[:20] + ".json")
    if os.path.exists(arq):
        return [tuple(e) for e in json.load(open(arq))]
    esp = ouvido.espigas_longas(c.x, 0.0)
    os.makedirs(os.path.dirname(arq), exist_ok=True)
    json.dump([[ch, round(t, 3), round(p, 3)] for ch, t, p in esp], open(arq, "w"), ensure_ascii=False)
    return esp


def letras(c):
    if not hasattr(c, "_letras"):
        c._letras = _cache_letras(c)
    return c._letras


def _so_letras(esp):
    return [(ouvido.sem_acento(ch), t) for ch, t, _ in esp if ch != "|"]


def _espectro(x):
    """Log-espectro em 40 faixas (100 a 6000 Hz), quadros de 25 ms a cada 10 ms, sem a média de cada quadro."""
    n, h = int(0.025 * TAXA), int(SALTO * TAXA)
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    q = (len(x) - n) // h + 1
    idx = np.arange(q)[:, None] * h + np.arange(n)[None, :]
    S = np.abs(np.fft.rfft(x[idx] * np.hanning(n), 512)) ** 2
    f = np.fft.rfftfreq(512, 1 / TAXA)
    bordas = np.geomspace(100, 6000, 41)
    B = np.stack([S[:, (f >= a) & (f < b)].sum(1) for a, b in zip(bordas, bordas[1:])], 1)
    E = 10 * np.log10(S.sum(1) + 1e-12)
    Lg = np.log(B + 1e-10)
    return Lg - Lg.mean(1, keepdims=True), E


def _semelhanca(fx, bx):
    """Semelhança quadro a quadro (cosseno dos log-espectros, suavizada em 3 quadros) de dois áudios já alinhados."""
    n = min(len(fx), len(bx))
    if n < int(0.03 * TAXA):
        return np.zeros(0), np.zeros(0)
    A, Ea = _espectro(fx[:n])
    B, _ = _espectro(bx[:n])
    s = (A * B).sum(1) / (np.linalg.norm(A, axis=1) * np.linalg.norm(B, axis=1) + 1e-9)
    if len(s) >= 3:
        s = np.convolve(s, np.ones(3) / 3, mode="same")
    return s, Ea


def _afinar(fin, c, tf0, tf1, d):
    """Deslocamento exato (bruto − final) de um plano, pela correlação da forma de onda num pedaço com fala."""
    meio = (tf0 + tf1) / 2
    a, b = max(tf0, meio - 0.6), min(tf1, meio + 0.6)
    fx = fin.x[int(a * TAXA):int(b * TAXA)]
    folga = int(0.08 * TAXA)
    i0 = int((a + d) * TAXA) - folga
    bx = c.x[max(0, i0):int((b + d) * TAXA) + folga]
    if len(fx) < int(0.2 * TAXA) or len(bx) <= len(fx):
        return d
    fx = fx - fx.mean()
    bx = bx - bx.mean()
    n = len(fx) + len(bx) - 1
    N = 1 << (n - 1).bit_length()
    cc = np.fft.irfft(np.fft.rfft(bx, N) * np.conj(np.fft.rfft(fx, N)), N)[:len(bx) - len(fx) + 1]
    k = int(np.argmax(cc))
    return (max(0, i0) + k) / TAXA - a


def _copia(fx, bx):
    """Quadro a quadro (20 ms a cada 10 ms): o final é cópia deste bruto ali? Correlação da forma de onda, que só é
    alta quando é o mesmo som (o mesmo ruído de sala, inclusive), e a energia do quadro do final em dB."""
    n, h = int(0.02 * TAXA), int(SALTO * TAXA)
    m = min(len(fx), len(bx))
    if m < n:
        return np.zeros(0), np.zeros(0)
    q = (m - n) // h + 1
    idx = np.arange(q)[:, None] * h + np.arange(n)[None, :]
    F, B = fx[idx], bx[idx]
    F = F - F.mean(1, keepdims=True)
    B = B - B.mean(1, keepdims=True)
    ef, eb = (F * F).sum(1), (B * B).sum(1)
    r = (F * B).sum(1) / (np.sqrt(ef * eb) + 1e-12)
    return r, 10 * np.log10(ef / n + 1e-12)


def _copia_tolerante(fx, x, i0, folga=3):
    """`_copia` de fx contra x a partir da amostra i0, ficando, quadro a quadro, com o melhor de alguns deslocamentos
    vizinhos (±3 amostras): filtro e tratamento da voz mexem na fase, e duas amostras fora já zeram a correlação de
    um "s"."""
    melhor, E = None, None
    for lag in range(-folga, folga + 1):
        j = i0 + lag
        if j < 0:
            continue
        r, e = _copia(fx, x[j:j + len(fx)])
        if not len(r):
            continue
        if melhor is None:
            melhor, E = r, e
        else:
            m = min(len(melhor), len(r))
            melhor, E = np.maximum(melhor[:m], r[:m]), E[:m]
    if melhor is None:
        return np.zeros(0), np.zeros(0)
    return melhor, E


def _ponta(fin, c, d, tf_ancora, sentido, limite, piso):
    """Anda da âncora para fora (sentido −1: para trás; +1: para a frente) enquanto o final ainda é cópia deste bruto.
    Devolve o tempo, no final, do último quadro que é cópia. Quadro quase mudo no final (voz tratada zera a pausa)
    é neutro: não prova nem desmente, e a ponta para no último quadro com som que bateu."""
    if sentido > 0:
        a, b = tf_ancora, min(limite, len(fin.x) / TAXA)
    else:
        a, b = max(limite, 0.0), tf_ancora
    if b - a < 0.03:
        return tf_ancora
    fx = fin.x[int(round(a * TAXA)):int(round(b * TAXA))]
    i0 = int(round(a * TAXA)) + int(round(d * TAXA))
    if i0 < 0:
        return tf_ancora
    r, E = _copia_tolerante(fx, c.x, i0)
    if not len(r):
        return tf_ancora
    # pausa no final (perto do piso dele) é neutra: na voz tratada o ruído da pausa já não é o do bruto
    mudo = (E < -75) | ((E < piso + 8) if piso is not None else False)
    ordem = range(len(r)) if sentido > 0 else range(len(r) - 1, -1, -1)
    # começa a contar a partir do primeiro quadro que bate (a âncora é o centro de uma letra, pode cair em vale)
    ult, ruins = None, 0
    ant_copia = False
    for k in ordem:
        if r[k] >= 0.5 and E[k] > -75:
            # é cópia, mesmo fraquinho (a cauda de uma palavra, o som de sala do mesmo bruto). Um quadro sozinho só
            # vale quando bate forte: duas vogais na mesma altura, de trechos diferentes, batem 0,5 por acaso num
            # quadro, e isso levava a ponta para dentro do som de sala e do plano vizinho (RELATO DO LIVRO, 29/11).
            if ant_copia or r[k] >= 0.8 or ult is None:
                ult, ruins = k, 0
            ant_copia = True
        elif mudo[k]:
            ant_copia = False
            continue              # pausa do final: não prova nem desmente
        else:
            ant_copia = False
            # só para depois de 80 ms seguidos de som que não bate: uma consoante fraca, na voz tratada, não bate
            # por 20 ou 30 ms sem que o plano tenha acabado
            ruins += 1
            if ruins >= 8:
                break
    if ult is None:
        return tf_ancora
    return a + ult * SALTO + (0.02 if sentido > 0 else 0.0)


def mapear(fin, clipes, log=sys.stderr):
    """(lista de planos, informação do casamento). Cada plano: clipe, entrada_audio, saida_audio (segundos do bruto),
    `em` (onde começa na voz final) e `ancoras` (letras que sustentam o casamento)."""
    lf = _so_letras(letras(fin))
    if len(lf) < K + 2:
        raise SystemExit("a voz final não tem fala que o modelo de letras reconheça")
    indice = collections.defaultdict(list)
    brutos = {}
    for nome, c in clipes.items():
        lb = _so_letras(letras(c))
        brutos[nome] = lb
        s = "".join(ch for ch, _ in lb)
        for i in range(len(s) - K + 1):
            indice[s[i:i + K]].append((nome, i))
    sf = "".join(ch for ch, _ in lf)
    # candidatos por posição do final: (clipe, deslocamento quantizado) → deslocamento exato
    cand = []
    for i in range(len(sf) - K + 1):
        cs = {}
        for nome, j in indice.get(sf[i:i + K], ())[:40]:
            d = brutos[nome][j][1] - lf[i][1]
            cs.setdefault((nome, int(round(d / PASSO_D))), d)
        cand.append(cs)
    # Viterbi: estado = candidato da posição (ou None)
    ant = {None: (0.0, None)}
    tras = []
    for cs in cand:
        cur, tr = {}, {}
        melhor_ant = min(ant.items(), key=lambda kv: kv[1][0])
        for est in list(cs) + [None]:
            base = NADA if est is None else 0.0
            melhor, de = melhor_ant[1][0] + (TROCA if est is not None else 0.0), melhor_ant[0]
            if est is None:
                melhor = melhor_ant[1][0]
            else:
                for viz in (est, (est[0], est[1] - 1), (est[0], est[1] + 1)):
                    if viz in ant and ant[viz][0] < melhor:
                        melhor, de = ant[viz][0], viz
            cur[est] = (melhor + base, de)
            tr[est] = de
        # o estado None herda o melhor deslocamento conhecido (para atravessar letras sem âncora sem pagar troca)
        for est, v in ant.items():
            if est is not None and est not in cur:
                cur[est] = (v[0] + NADA, est)
                tr[est] = est
        if len(cur) > 60:
            manter = sorted(cur.items(), key=lambda kv: kv[1][0])[:60]
            cur = dict(manter)
        ant = cur
        tras.append(tr)
    est = min(ant.items(), key=lambda kv: kv[1][0])[0]
    caminho = []
    for tr in reversed(tras):
        caminho.append(est)
        est = tr.get(est)
    caminho.reverse()
    # trechos de mesmo (clipe, deslocamento)
    planos, ini = [], 0
    for i in range(1, len(caminho) + 1):
        muda = i == len(caminho)
        if not muda:
            a, b, ref = caminho[i - 1], caminho[i], caminho[ini]
            muda = (a is None) != (b is None) or (a is not None and (a[0] != b[0] or abs(a[1] - b[1]) > 1))
            # o deslocamento não pode escorregar aos poucos: a mesma frase dita em outra tentativa, logo adiante no
            # bruto, tem as mesmas letras com 0,2 ou 0,3 s de diferença, e de 40 em 40 ms o caminho ia parar nela
            if not muda and b is not None and ref is not None and abs(b[1] - ref[1]) > 1:
                muda = True
        if muda:
            e = caminho[ini]
            if e is not None and i - ini >= 3:
                # só as posições em que este (bruto, deslocamento) tem âncora de verdade: o estado atravessa algumas
                # letras sem âncora antes de trocar, e essas letras já são do plano seguinte
                sup = [k for k in range(ini, i) if caminho[k] in cand[k]]
                if len(sup) >= 2:
                    ds = [cand[k][caminho[k]] for k in sup]
                    planos.append({"clipe": e[0], "d": float(np.median(ds)), "tf0": lf[sup[0]][1],
                                   "tf1": lf[min(sup[-1] + K - 1, len(lf) - 1)][1], "ancoras": len(sup)})
            ini = i
    # junta trechos seguidos do mesmo bruto com o mesmo deslocamento (letras sem âncora no meio)
    juntos = []
    for p in planos:
        if juntos and juntos[-1]["clipe"] == p["clipe"] and abs(juntos[-1]["d"] - p["d"]) < 0.06:
            juntos[-1]["tf1"] = p["tf1"]
            juntos[-1]["ancoras"] += p["ancoras"]
        else:
            juntos.append(p)
    planos = juntos
    # 1) cada plano tem de ser cópia de verdade: a mesma frase dita em outra tentativa tem as mesmas letras, mas não a
    #    mesma forma de onda. Plano que não é cópia sai, e o vizinho certo cresce por cima dele.
    for p in planos:
        c = clipes[p["clipe"]]
        d = round(_afinar(fin, c, p["tf0"], p["tf1"], p["d"]) * TAXA) / TAXA
        if abs(d - p["d"]) > 0.08:
            d = round(p["d"] * TAXA) / TAXA  # a correlação escorregou (trecho quase sem fala): fica a mediana das âncoras
        p["d"] = d
        fx = fin.x[int(round(p["tf0"] * TAXA)):int(round(p["tf1"] * TAXA))]
        i0 = int(round(p["tf0"] * TAXA)) + int(round(d * TAXA))
        r, E = _copia_tolerante(fx, c.x, i0) if i0 >= 0 else (np.zeros(0), np.zeros(0))
        vivos = E > -75 if len(E) else np.zeros(0, bool)
        p["copia"] = float((r[vivos] >= 0.5).mean()) if vivos.sum() >= 5 else 0.0
    rejeitados = [p for p in planos if p["copia"] < 0.3]
    planos = [p for p in planos if p["copia"] >= 0.3]
    # energia do final, quadro a quadro, e o piso dele
    n, h = int(0.02 * TAXA), int(SALTO * TAXA)
    q = max(1, (len(fin.x) - n) // h + 1)
    idx = np.arange(q)[:, None] * h + np.arange(n)[None, :]
    Xf = fin.x[np.clip(idx, 0, len(fin.x) - 1)]
    Xf = Xf - Xf.mean(1, keepdims=True)
    Ef = 10 * np.log10((Xf * Xf).mean(1) + 1e-12)
    piso_f = float(np.percentile(Ef[Ef > -90], 10)) if (Ef > -90).any() else -90.0
    som = Ef > piso_f + 5
    # 2) miolo de cada plano: até onde o final é cópia dele, andando das âncoras para fora
    dur_f = len(fin.x) / TAXA
    for k, p in enumerate(planos):
        c = clipes[p["clipe"]]
        lim_tras = planos[k - 1]["tf1"] if k else 0.0
        lim_frente = planos[k + 1]["tf0"] if k + 1 < len(planos) else dur_f
        # parte de um ponto seguro dentro do plano (até 1,5 s para dentro da ponta) e vai até passar do vizinho
        p["c0"] = _ponta(fin, c, p["d"], min(p["tf1"], p["tf0"] + 1.5), -1,
                         max(min(lim_tras - 0.05, p["tf0"] - 0.3), 0.0), piso_f)
        p["c1"] = _ponta(fin, c, p["d"], max(p["tf0"], p["tf1"] - 1.5), +1,
                         min(max(lim_frente + 0.05, p["tf1"] + 0.3), dur_f), piso_f)
    # 3) pontas: do miolo para fora enquanto o final ainda tem som colado (a cauda fraca de uma palavra, que na voz
    #    tratada já não se parece com o bruto), sem entrar no miolo do vizinho

    def energia_bruto(c, t):
        i = int(round(t * TAXA))
        x = c.x[max(i, 0):max(i, 0) + n]
        if len(x) < n:
            return -120.0
        x = x - x.mean()
        return 10 * np.log10(float((x * x).mean()) + 1e-12)

    def ganho(p):
        """Diferença de nível entre o final e o bruto no miolo do plano (ganho, compressão, normalização)."""
        c, d = clipes[p["clipe"]], p["d"]
        ks = [k for k in range(int(round(p["c0"] / SALTO)), int(round(p["c1"] / SALTO)), 5)
              if 0 <= k < len(Ef) and Ef[k] > piso_f + 15]
        if len(ks) < 5:
            return 0.0
        return float(np.median([Ef[k] - energia_bruto(c, k * SALTO + d) for k in ks]))

    def crescer(t, sentido, limite, c, d, g):
        """O som colado na ponta só é deste plano se o bruto, no mesmo instante, soa parecido: com o bruto bem mais
        alto, ali o final já é som de sala ou silêncio posto por cima de fala cortada; com o final bem mais alto, é
        som de outro lugar (o plano vizinho, a sala trazida de outro trecho, um efeito)."""
        k = int(round(t / SALTO))
        ult, buraco = k, 0
        while True:
            k += sentido
            if k < 0 or k >= len(som) or (sentido > 0 and k * SALTO >= limite) or (sentido < 0 and k * SALTO <= limite):
                break
            if som[k]:
                # (testado e largado em 29/11: exigir também correlação ou limitar a 200 ms. As duas coisas cortam o
                # começo de plano que abre com hesitação ou fade longo, e pioram o RELATO e o um projeto de filmes.)
                dif = Ef[k] - (energia_bruto(c, k * SALTO + d) + g)
                if dif > 8 or dif < -15:
                    break
                ult, buraco = k, 0
            else:
                buraco += 1
                if buraco > 2:
                    break
        return ult * SALTO + (0.02 if sentido > 0 else 0.0) if ult != int(round(t / SALTO)) else t

    saida = []
    for k, p in enumerate(planos):
        frente = planos[k + 1]["c0"] if k + 1 < len(planos) else dur_f
        tras = planos[k - 1]["c1"] if k else 0.0
        d, c, g = p["d"], clipes[p["clipe"]], ganho(p)
        t1 = min(crescer(p["c1"], +1, frente, c, d, g), max(frente, p["c1"]))
        t0 = max(crescer(p["c0"], -1, tras, c, d, g), min(tras, p["c0"]))
        saida.append({"n": k + 1, "clipe": p["clipe"], "entrada_audio": round(t0 + d, 4),
                      "saida_audio": round(t1 + d, 4), "x_entrada": 0.005, "x_saida": 0.005,
                      "em": round(t0, 3), "ate": round(t1, 3), "deslocamento": round(d, 4),
                      "copia": round(p["copia"], 2), "ancoras": p["ancoras"]})
    # trechos do final com fala que não ficou em plano nenhum: plano curto demais para ter âncora (menos de ~1,5 s
    # de fala), fala que veio de um bruto que não foi dado, ou fala debaixo de música. Ali a conferência é cega.
    cegos, ant_fim = [], 0.0
    todas = letras(fin)
    for p in saida + [{"em": len(fin.x) / TAXA}]:
        dentro = [e for e in todas if ant_fim + 0.05 < e[1] < p["em"] - 0.05]
        n_letras = sum(1 for e in dentro if e[0] != "|")
        if n_letras >= 4:
            cegos.append({"de": round(dentro[0][1], 2), "ate": round(dentro[-1][1], 2),
                          "ouve_se": ouvido.texto_de(ouvido.palavras_de(dentro))[:80]})
        ant_fim = p.get("ate", ant_fim)
    # letras do final sem bruto: fala que não veio de nenhum arquivo dado (ou música, efeito)
    cobertas = sum(1 for e in caminho if e is not None)
    info = {"planos": len(saida), "letras_no_final": len(lf),
            "cobertura": round(cobertas / max(1, len(caminho)), 3),
            "tentativas_parecidas_descartadas": len(rejeitados),
            "fala_sem_plano": cegos,
            "aviso": None if cobertas / max(1, len(caminho)) >= 0.85 else
            "menos de 85% da fala do final casou com os brutos: falta bruto, há música por cima ou a velocidade mudou"}
    print(f'casamento: {info["planos"]} planos, cobertura {info["cobertura"]:.0%}', file=log)
    return saida, info


def anotar(rel, lista, fin):
    """Põe em cada emenda o tempo dela na voz final e procura repetição no que se ouve (a voz final inteira)."""
    por_n = {p["n"]: p for p in lista}
    for e in rel["emendas"]:
        p = por_n.get(e["planos"][0])
        if p is not None:
            e["no_final"] = p["ate"] if e["emenda"] else p["em"]
    ws = ouvido.palavras_de(letras(fin))
    rel["repeticoes"] = [{"na_fala_montada": [round(a, 2), round(b, 2)], "bruto": [None, None], "planos": [],
                          "texto": tx, "tipo": tp} for a, b, tx, tp in ouvido.repeticoes(ws)]
