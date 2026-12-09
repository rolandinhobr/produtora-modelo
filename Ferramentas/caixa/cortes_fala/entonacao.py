#!/usr/bin/env python3
"""Entonação: o que o texto da transcrição não mostra. Mede a altura da voz (F0), as pausas e as retomadas de um bruto
e escreve um mapa de fala que se lê como texto, para decidir ONDE cabe um corte e QUAL tentativa usar.

  mapa    bruto → mapa.md + mapa.json: um grupo de fala por linha (o que foi dito entre duas pausas), com o jeito que
          a voz termina (↘ fecha, → fica no ar, ↗ sobe, ✂ interrompida), a pausa depois, a altura em que começa, e as
          tentativas da mesma frase agrupadas (qual saiu inteira, qual foi abandonada).
  (a conferência da entonação de cada emenda roda dentro do `ouvido conferir`, pela função `na_emenda`.)

  entonacao.py mapa --audio bruto.wav [--palavras transc.json] -o mapa.json

Como ler a altura: tudo em relação à própria voz de quem fala naquele arquivo. 0% é o chão da voz dele (onde as
frases terminam), 100% o teto. Um grupo que termina abaixo de ~25% e caindo fechou a frase; acima de ~45%, ou
subindo, a voz ficou no ar e pede continuação: cortar ali e emendar em assunto novo soa cortado.
"""
import argparse
import difflib
import hashlib
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import ouvido  # noqa: E402
from sinais import TAXA  # noqa: E402

PASSO = 0.01
E = {"pausa_grupo": 0.25,   # silêncio entre palavras que separa dois grupos de fala
     "fecha": 0.27,         # altura final (0 a 1 na faixa do falante) abaixo disso: a frase fechou
     "no_ar": 0.45,         # acima disso: ficou no ar
     "sobe": 3.0,           # semitons de subida nos últimos 300 ms: sobe
     "degrau_st": 5.0,      # diferença de altura entre os dois lados de uma emenda no meio da frase
     "degrau_db": 12.0,     # diferença de volume
     "meio_grupo": 0.18,    # pausa no bruto abaixo disso: o corte caiu no meio de um grupo de fala (pausa para
                            # respirar, de 0,2 s ou mais, já é fronteira que o próprio falante fez)
     "degrau_ritmo": 1.6}   # razão de velocidade (letras por segundo)
MARCA = {"fecha": "↘ fecha", "no_ar": "→ no ar", "sobe": "↗ sobe", "interrompida": "✂ interrompida", "meio": "· meio",
         "sem_voz": "· (sem voz medida)"}


# ---------------------------------------------------------------- altura da voz


def _chave(c):
    h = hashlib.sha1()
    h.update(str(len(c.x)).encode())
    h.update(c.x[::max(1, len(c.x) // 200000)].tobytes())
    return h.hexdigest()[:20]


def f0_do_clipe(c):
    """F0 do clipe inteiro a cada 10 ms (NaN onde não há voz), em Hz. Guardado em ~/.cache/ouvido."""
    if hasattr(c, "_f0"):
        return c._f0
    arq = os.path.join(os.path.expanduser("~/.cache/ouvido"), _chave(c) + "_f0v3.npy")
    if os.path.exists(arq):
        c._f0 = np.load(arq)
        return c._f0
    import parselmouth
    # blocos curtos: o limiar de silêncio do Praat é relativo ao pico do trecho analisado, e num bloco longo um
    # estalo ou uma risada alta faz a fala normal virar "silêncio" (sem voz medida)
    partes, bloco, borda = [], 12.0, 0.5
    n = len(c.x) / TAXA
    a = 0.0
    while a < n:
        ini, fim = max(0.0, a - borda), min(n, a + bloco + borda)
        snd = parselmouth.Sound(c.x[int(ini * TAXA):int(fim * TAXA)].astype(np.float64), sampling_frequency=TAXA)
        q = int(round(min(bloco, n - a) / PASSO))
        ts = (a - ini) + np.arange(q) * PASSO + PASSO / 2
        try:
            pitch = snd.to_pitch_ac(time_step=PASSO, pitch_floor=65, pitch_ceiling=420, voicing_threshold=0.45,
                                    silence_threshold=0.02)
            v = np.array([pitch.get_value_at_time(t) or np.nan for t in ts], dtype=np.float32)
        except Exception:
            v = np.full(q, np.nan, np.float32)
        partes.append(v)
        a += bloco
    f0 = np.concatenate(partes) if partes else np.zeros(0, np.float32)
    # erro de oitava: quadro a mais de 9 semitons da mediana dos vizinhos (±60 ms) ou a mais de 14 da voz toda sai
    ok = np.isfinite(f0)
    if ok.sum() > 50:
        st = np.full(len(f0), np.nan)
        st[ok] = 12 * np.log2(f0[ok] / 100.0)
        med = float(np.nanmedian(st))
        viz = np.full(len(f0), np.nan)
        for k in np.flatnonzero(ok):
            j = st[max(0, k - 6):k + 7]
            viz[k] = np.nanmedian(j)
        ruim = ok & ((np.abs(st - viz) > 9) | (np.abs(st - med) > 14))
        f0 = f0.copy()
        f0[ruim] = np.nan
    os.makedirs(os.path.dirname(arq), exist_ok=True)
    np.save(arq, f0)
    c._f0 = f0
    return f0


def faixa_do_falante(c):
    """(chão, mediana, teto) da voz em semitons sobre 100 Hz: percentis 5, 50 e 95 dos quadros com voz."""
    if hasattr(c, "_faixa"):
        return c._faixa
    f0 = f0_do_clipe(c)
    v = f0[np.isfinite(f0)]
    if len(v) < 200:
        c._faixa = (-6.0, 0.0, 8.0)
    else:
        st = 12 * np.log2(v / 100.0)
        c._faixa = tuple(float(np.percentile(st, p)) for p in (5, 50, 95))
    return c._faixa


def _st(c, a, b):
    """Semitons (sobre 100 Hz) e tempos dos quadros com voz entre a e b."""
    f0 = f0_do_clipe(c)
    i, j = max(0, int(a / PASSO)), min(len(f0), int(b / PASSO) + 1)
    seg = f0[i:j]
    ok = np.isfinite(seg)
    return 12 * np.log2(seg[ok] / 100.0), (np.arange(i, j)[ok] + 0.5) * PASSO


def _nivel(c, st):
    chao, _, teto = faixa_do_falante(c)
    return float(np.clip((st - chao) / max(1e-6, teto - chao), -0.3, 1.3))


def fim_de_voz(c, a, b):
    """Como a voz termina no trecho [a, b]: altura final (0 a 1), inclinação dos últimos 300 ms (semitons) e rótulo."""
    st, ts = _st(c, max(a, b - 0.6), b)
    if len(st) < 6:
        return {"rotulo": "sem_voz", "nivel": None, "inclinacao": None, "st": None}
    cauda = st[ts >= ts[-1] - 0.30]
    fim = float(np.median(st[-8:]))
    ini = float(np.median(cauda[:6])) if len(cauda) >= 10 else float(np.median(st[:6]))
    inc = fim - ini
    nv = _nivel(c, fim)
    rot = ("sobe" if inc >= E["sobe"] and nv >= 0.35 else "fecha" if nv <= E["fecha"] and inc <= 1.0
           else "no_ar" if nv >= E["no_ar"] else "meio")
    return {"rotulo": rot, "nivel": round(nv, 2), "inclinacao": round(inc, 1), "st": round(fim, 1)}


def comeco_de_voz(c, a, b):
    st, ts = _st(c, a, min(b, a + 0.5))
    if len(st) < 6:
        return {"nivel": None, "st": None}
    ini = float(np.median(st[:10]))
    return {"nivel": round(_nivel(c, ini), 2), "st": round(ini, 1)}


def _volume(c, a, b):
    i, j = c.k(a), max(c.k(a) + 1, c.k(b))
    v = c.b["tot"][max(0, i):j]
    return float(np.percentile(v, 80)) if len(v) else float("nan")


# ---------------------------------------------------------------- mapa de fala


def grupos(c):
    """Grupos de fala do clipe: palavras do modelo de letras separadas por pausa."""
    import casar_final
    ws = ouvido.palavras_de(casar_final.letras(c))
    gs, cur = [], []
    for w in ws:
        if cur and w["ini"] - cur[-1]["fim"] >= E["pausa_grupo"] + 0.08:
            gs.append(cur)
            cur = []
        cur.append(w)
    if cur:
        gs.append(cur)
    return gs


def _textos_whisper(c, limites):
    """Texto da transcrição de cada grupo: cada palavra vai para um grupo só, o que mais a cobre (ou o mais perto)."""
    textos = [[] for _ in limites]
    k = 0
    for w in c.palavras:
        m = (w["start"] + w["end"]) / 2
        while k + 1 < len(limites) and m > (limites[k][1] + limites[k + 1][0]) / 2:
            k += 1
        if limites and limites[k][0] - 0.6 <= m <= limites[k][1] + 0.6:
            textos[k].append(w["word"].strip())
    return [" ".join(t) for t in textos]


def mapa(c):
    gs = grupos(c)
    saida, limites = [], []
    for k, g in enumerate(gs):
        a = g[0]["ini"] - 0.05
        b = (g[-1]["barra"] or g[-1]["fim"] + 0.08) + 0.04
        prox = gs[k + 1][0]["ini"] - 0.05 if k + 1 < len(gs) else c.dur
        b = min(b + 0.12, prox)
        limites.append((a, b))
        letras = "".join(ouvido.sem_acento(w["texto"]) for w in g)
        fim, ini = fim_de_voz(c, a, b), comeco_de_voz(c, a, b)
        n_let = sum(len(w["texto"]) for w in g)
        saida.append({"n": k + 1, "ini": round(a, 2), "fim": round(b, 2), "pausa_depois": round(max(0.0, prox - b), 2),
                      "ouvido": ouvido.texto_de(g), "texto": None,
                      "termina": fim["rotulo"], "nivel_fim": fim["nivel"], "inclinacao": fim["inclinacao"],
                      "nivel_ini": ini["nivel"], "letras_s": round(n_let / max(0.2, b - a), 1), "_l": letras,
                      "tentativa": None, "refaz": None, "refeito_em": None})
    if c.palavras:
        for u, t in zip(saida, _textos_whisper(c, limites)):
            u["texto"] = t or None
    # tentativas: o começo de um grupo que repete o começo (tentativa inteira) ou um pedaço do meio (o fim refeito) de
    # um dos 4 grupos anteriores, até 40 s antes. Duas vistas: as letras do modelo (fiéis ao som, com erro de grafia) e
    # o texto da transcrição (limpo, mas junta tentativas); vale a que casar melhor.
    def cobre(sonda, janela):
        if not sonda or not janela:
            return 0.0
        sm = difflib.SequenceMatcher(None, sonda, janela, autojunk=False)
        return sum(b.size for b in sm.get_matching_blocks()) / len(sonda)

    def vistas(u):
        w = ouvido.sem_acento(ouvido.norm(u["texto"] or ""))
        return [(u["_l"], 0.78)] + ([(w, 0.84)] if len(w) >= 7 else [])

    fam = 0
    for j, v in enumerate(saida):
        achou = None
        for i in range(j - 1, max(-1, j - 5), -1):
            u = saida[i]
            if v["ini"] - u["fim"] > 40:
                continue
            for (lu, lim), (lv, _) in zip(vistas(u), vistas(v)):
                k = min(len(lu), len(lv), 18)
                if k < 7:
                    continue
                # onde, em u, o começo de v (12 letras) aparece melhor
                k12 = min(len(lv), 12)
                melhor, pos = 0.0, 0
                if k12 >= 9:
                    for q in range(0, max(1, len(lu) - k12 + 3)):
                        r = cobre(lv[:k12], lu[q:q + int(k12 * 1.3) + 1])
                        if r > melhor + 1e-9:
                            melhor, pos = r, q
                comeco = max(cobre(lu[:k], lv[:int(k * 1.5) + 2]), cobre(lv[:k], lu[:int(k * 1.5) + 2]))
                if comeco >= lim and pos <= 4:
                    achou = ("tentativa", u, 0)   # mesmo começo: tentativas da mesma frase
                    break
                if melhor >= 0.9 and pos >= 5:
                    # o começo de v está no meio de u: v refaz o fim de u (o pedaço repetido é o fim de u, ou v
                    # repete tudo o que u dizia dali em diante)
                    kl = min(len(lv), 40)
                    if pos >= len(lu) - 45 or cobre(lv[:kl], lu[pos:pos + int(kl * 1.3) + 1]) >= lim:
                        achou = ("refaz", u, pos)
                        break
                if comeco >= lim:
                    achou = ("tentativa", u, 0)
                    break
            if achou:
                break
        if not achou:
            continue
        tipo, u, pos = achou
        if tipo == "tentativa":
            if u["tentativa"] is None:
                fam += 1
                u["tentativa"] = {"familia": fam}
            v["tentativa"] = {"familia": u["tentativa"]["familia"]}
        else:
            v["refaz"] = {"grupo": u["n"], "desde_letra": pos}
            u["refeito_em"] = v["n"]
    por_fam = {}
    for u in saida:
        if u["tentativa"]:
            por_fam.setdefault(u["tentativa"]["familia"], []).append(u)
    def contida(u, v):
        """u foi largada e refeita em v quando uma cabe na outra (v diz o que u dizia, ou v é só o começo de u de
        novo). Se as duas começam igual e cada uma segue para um lado, é reformulação ou anáfora ("tantas pessoas
        que faziam curtas, tantas pessoas que lançavam filmes"): frase inteira, que pode ser de propósito."""
        melhor = 0.0
        for (lu, _), (lv, _) in zip(vistas(u), vistas(v)):
            if len(lu) >= 4 and len(lv) >= 4:
                melhor = max(melhor, cobre(lu, lv[:int(len(lu) * 1.5) + 2]), cobre(lv, lu[:int(len(lv) * 1.5) + 2]))
        return melhor

    for us in por_fam.values():
        for k, u in enumerate(us):
            ultima = k == len(us) - 1
            # a tentativa que vale é, em geral, a última; as anteriores foram abandonadas ou reformuladas
            estado = "vale" if ultima else ("abandonada" if contida(u, us[k + 1]) >= 0.72 else "reformulada")
            u["tentativa"].update(ordem=k + 1, de=len(us), estado=estado,
                                  retoma_em=None if ultima else us[k + 1]["n"])
            if estado == "abandonada" and u["termina"] != "fecha":
                u["termina"] = "interrompida"
    for u in saida:
        del u["_l"]
    chao, med, teto = faixa_do_falante(c)
    return {"clipe": c.nome, "duracao": round(c.dur, 2),
            "falante": {"chao_hz": round(100 * 2 ** (chao / 12)), "mediana_hz": round(100 * 2 ** (med / 12)),
                        "teto_hz": round(100 * 2 ** (teto / 12))},
            "grupos": saida}


SINAL = {"fecha": "↘", "no_ar": "→", "sobe": "↗", "interrompida": "✂", "meio": "·", "sem_voz": "?"}


def mapa_txt(m):
    """O mapa como texto compacto (é para ser lido inteiro por quem decupa: cada caractere custa)."""
    f = m["falante"]
    L = [f'# Mapa de fala · {m["clipe"]}', "",
         f'Voz: chão {f["chao_hz"]} Hz, mediana {f["mediana_hz"]} Hz, teto {f["teto_hz"]} Hz.',
         "Uma linha por grupo de fala (o que foi dito entre duas pausas):",
         "`número início-fim sinal f<altura final %> p<pausa depois, s> i<altura inicial %> [tentativa] | texto`",
         "Altura em % da faixa da voz (0 = chão, onde as frases dele terminam; 100 = teto).",
         "Sinal: ↘ fecha (a frase acabou) · → no ar · ↗ sobe (a voz não desceu: pergunta, enumeração ou frase que "
         "continua) · ✂ interrompida (tentativa largada, não usar) · · meio · ? sem voz medida.",
         "T2/3 = segunda de três tentativas da mesma frase; `x→0007` = abandonada, retomada no grupo 0007; `~→0007` = "
         "começa igual ao 0007 e segue para outro lado (reformulação ou repetição de propósito: leia as duas e "
         "decida); `ok` = a que vale. `↻0007` = refaz o fim do grupo 0007 (use este e corte o 0007 antes do trecho repetido); `(↻ em 0009)` = "
         "o fim deste foi refeito no 0009. Entre «» o que o modelo de letras ouviu, quando difere da transcrição.",
         "O fim de um grupo é o ponto natural de corte.", ""]
    for u in m["grupos"]:
        t = u["tentativa"]
        tent = ""
        if t:
            tent = f' T{t["ordem"]}/{t["de"]}' + (f'x→{t["retoma_em"]:04d}' if t["estado"] == "abandonada" else
                                                   f'~→{t["retoma_em"]:04d}' if t["estado"] == "reformulada" else "ok")
        if u.get("refaz"):
            tent += f' ↻{u["refaz"]["grupo"]:04d}'
        if u.get("refeito_em"):
            tent += f' (↻ em {u["refeito_em"]:04d})'
        nf = "–" if u["nivel_fim"] is None else str(int(round(u["nivel_fim"] * 100)))
        ni = "–" if u["nivel_ini"] is None else str(int(round(u["nivel_ini"] * 100)))
        texto = u["texto"] or u["ouvido"]
        extra = ""
        if u["texto"] and (t or u.get("refaz") or u.get("refeito_em")):
            a, b = ouvido.sem_acento(ouvido.norm(u["texto"])), ouvido.sem_acento(ouvido.norm(u["ouvido"]))
            if difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() < 0.8:
                extra = f' «{u["ouvido"]}»'
        L.append(f'{u["n"]:04d} {u["ini"]:.2f}-{u["fim"]:.2f} {SINAL[u["termina"]]} f{nf} p{u["pausa_depois"]:.2f} i{ni}{tent} | '
                 f'{texto}{extra}')
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- a entonação de uma emenda


def _pontuacao(c, t):
    """Pontuação da última palavra antes de t, pela transcrição (se houver): ".", ",", "" ou None."""
    if not c.palavras:
        return None
    ant = [w for w in c.palavras if (w["start"] + w["end"]) / 2 < t]
    if not ant or t - ant[-1]["end"] > 1.5:
        return None
    w = ant[-1]["word"].strip()
    return "." if w[-1:] in ".?!" or w.endswith("...") else "," if w[-1:] in ",;:" else ""


def na_emenda(ca, sai, cb, ent, fim_fala=None, ini_fala=None, pausa_a=None, pausa_b=None):
    """Medidas e avisos de entonação de uma emenda: como a voz de A termina no corte, como a de B começa e o degrau
    entre as duas.

    O que decide é se o corte interrompeu um grupo de fala. `pausa_a` é quanto o falante demorou, NO BRUTO, para
    seguir falando depois do ponto em que A sai; `pausa_b`, quanto fazia que ele tinha parado antes do ponto em que B
    entra. Menos de 0,18 s = o corte caiu no meio de um grupo de fala. Onde ele mesmo fez pausa, a entonação é a
    dele (um "né?" que sobe e fecha a frase não é erro de corte) e não há aviso."""
    a1 = fim_fala if fim_fala is not None else sai
    b0 = ini_fala if ini_fala is not None else ent
    fa, ib = fim_de_voz(ca, a1 - 1.2, a1 + 0.02), comeco_de_voz(cb, b0 - 0.02, b0 + 1.0)
    meio_a = pausa_a is not None and pausa_a < E["meio_grupo"]
    meio_b = pausa_b is not None and pausa_b < E["meio_grupo"]
    info = {"A_termina": fa["rotulo"], "A_nivel": fa["nivel"], "A_inclinacao": fa["inclinacao"], "B_nivel": ib["nivel"],
            "pontuacao_A": _pontuacao(ca, a1 + 0.05), "A_no_meio_do_grupo": meio_a, "B_no_meio_do_grupo": meio_b,
            "pausa_bruto_depois_de_A": None if pausa_a is None else round(pausa_a, 2),
            "pausa_bruto_antes_de_B": None if pausa_b is None else round(pausa_b, 2), "degrau_st": None, "degrau_db": None}
    avisos = []
    if fa["st"] is not None and ib["st"] is not None:
        info["degrau_st"] = round(ib["st"] - fa["st"], 1)
    va, vb = _volume(ca, a1 - 0.5, a1), _volume(cb, b0, b0 + 0.5)
    if np.isfinite(va) and np.isfinite(vb):
        info["degrau_db"] = round(vb - va, 1)
    if meio_a and not meio_b and fa["rotulo"] in ("no_ar", "sobe"):
        avisos.append(f'o plano sai no meio de um grupo de fala (no bruto ele seguia falando {int(pausa_a * 1000)} ms '
                      f'depois) com a voz {MARCA[fa["rotulo"]][2:]} (altura {int(fa["nivel"] * 100)}%), e o seguinte '
                      "começa frase nova: soa cortado")
    if meio_a and meio_b:
        if info["degrau_st"] is not None and abs(info["degrau_st"]) >= E["degrau_st"]:
            avisos.append(f'emenda no meio da frase dos dois lados com degrau de {info["degrau_st"]:+.1f} semitons na voz')
        if info["degrau_db"] is not None and abs(info["degrau_db"]) >= E["degrau_db"]:
            avisos.append(f'emenda no meio da frase dos dois lados com degrau de {info["degrau_db"]:+.1f} dB no volume')
    return info, avisos


# ---------------------------------------------------------------- linha de comando


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("mapa")
    s.add_argument("--audio", required=True)
    s.add_argument("--palavras")
    s.add_argument("--canal", type=int)
    s.add_argument("--nome")
    s.add_argument("-o", "--saida", required=True)
    a = ap.parse_args()
    nome = a.nome or os.path.splitext(os.path.basename(a.audio))[0]
    c = ouvido.clipe(nome, a.audio, a.palavras, a.canal)
    m = mapa(c)
    json.dump(m, open(a.saida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.splitext(a.saida)[0] + ".md", "w", encoding="utf-8").write(mapa_txt(m))
    n = len(m["grupos"])
    ab = sum(1 for u in m["grupos"] if u["tentativa"] and u["tentativa"]["estado"] == "abandonada")
    rf = sum(1 for u in m["grupos"] if u.get("refaz"))
    rm = sum(1 for u in m["grupos"] if u["tentativa"] and u["tentativa"]["estado"] == "reformulada")
    print(f'{n} grupos de fala; {ab} tentativas abandonadas; {rm} reformuladas; {rf} fins refeitos; '
          + ", ".join(f'{sum(1 for u in m["grupos"] if u["termina"] == k)} {v}' for k, v in MARCA.items()), file=sys.stderr)


if __name__ == "__main__":
    main()
