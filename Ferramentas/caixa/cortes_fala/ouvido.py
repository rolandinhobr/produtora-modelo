#!/usr/bin/env python3
"""Ouvido: confere emendas de fala pelo som, sem depender do texto da transcrição nem do jeito que o corte foi feito.

O modelo de letras (wav2vec2 CTC em português, o mesmo do alinhamento) escreve o que o som tem, letra a letra, e marca
onde cada palavra acaba ("|"). Ele não tem dicionário: não completa palavra que falta, como o Whisper faz. Cada ponta de
plano é olhada no BRUTO, em volta do ponto de corte:

  comida   letras da mesma palavra dos dois lados do corte ("diferent|es", "memorá|veis"), ou a voz da última letra
           continuando depois do corte;
  dentro   corte no meio de uma palavra sem dar para dizer se ela devia entrar ou sair ("pa|recia");
  sobra    pedaço da palavra vizinha dentro do plano ("acompanha e|", "|ssa a transformação"), palavra de ligação
           solta na ponta;
  sujeira  respiração, estalo ou hesitação entre o corte e a primeira (ou a última) letra;
  repetição a mesma palavra dos dois lados da emenda, ou começo de palavra abandonado e retomado.

Depois a emenda é montada (com o cruzamento) e escrita de novo pelo mesmo modelo: o que se ouve tem de ser o lado A
até o corte mais o lado B depois dele. Letra que some ou aparece ali é a segunda prova.

Comandos (método e uso em `Ilha de Edição/cortes-de-fala.md`; passo a passo na skill /cortes-de-fala):
  ajustar   lista de cortes + brutos → move as pontas com erro objetivo, confere de novo e grava a lista nova
  conferir  lista de cortes (qualquer origem) + brutos → veredito por emenda, ponto sugerido, figura das duvidosas
  final     áudio final (voz do render) + brutos → descobre as emendas sozinho e confere (não precisa de lista)
  ponto     letras e medidas em volta de um instante do bruto (para olhar antes de discordar)

  ouvido.py ajustar  --audio C5741=voz.wav [--palavras C5741=transc.json] cortes.json -o cortes_ok.json [--fig pasta/]
  ouvido.py conferir --audio C5741=voz.wav [--palavras C5741=transc.json] cortes.json -o ouvido.json [--fig pasta/]
  ouvido.py final --final voz_final.wav --audio C5741=bruto.wav [--audio ...] -o ouvido.json [--fig pasta/]
  ouvido.py ponto --audio bruto.wav 1971.69
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import alinhar  # noqa: E402
import sinais  # noqa: E402
from sinais import HOP, TAXA  # noqa: E402

Q = alinhar.QUADRO          # 20 ms: passo do modelo de letras
MEIO_Q = Q / 2

# Limites (segundos). Calibrados nos casos marcados pelo dono (testes/casos_ouvido.json); ver `testes/rodar_ouvido.py`.
L = {"perdida": 0.012,      # letra cujo pico cai a menos disso antes do corte (ou depois dele) fica do lado de lá
     "cauda_min": 0.045,    # voz ou chiado da última letra continuando depois do corte: a partir daqui, conferir
     "cauda_forte": 0.085,  # a partir daqui, erro
     "corpo_fric": 0.06,    # fricativa final com pelo menos isso de chiado antes do corte já se ouve inteira
     "sujeira_min": 0.05,   # respiração, estalo ou hesitação dentro do plano, na ponta
     "barra": 0.03,         # tolerância em volta do "|" (fim de palavra dito pelo modelo)
     "janela_antes": 2.4, "janela_depois": 1.8}
LIGACAO = {"e", "o", "a", "os", "as", "que", "aí", "é", "mas", "então", "de", "da", "do", "um", "uma", "eu", "em",
           "no", "na", "se", "só", "por", "pra", "para", "com", "ou", "já"}
FRICATIVAS = set("szxfçj")
VOGAIS = set("aeiouáàâãéêíóôõú")


def norm(w):
    return re.sub(r"[^a-zà-ú]", "", unicodedata.normalize("NFC", w.lower()))


def sem_acento(w):
    return "".join(c for c in unicodedata.normalize("NFD", w) if unicodedata.category(c) != "Mn")


def fmt(t):
    return f"{t:.3f}".replace(".", ",")


# ---------------------------------------------------------------- áudio


def achar(caminho):
    """O caminho como ele existe no disco: o NAS mistura nomes em NFC e NFD, e o Windows não perdoa."""
    if os.path.exists(caminho):
        return caminho
    for forma in ("NFC", "NFD"):
        c = unicodedata.normalize(forma, caminho)
        if os.path.exists(c):
            return c
    raiz, resto = os.path.splitdrive(caminho)
    atual = raiz + os.sep if (raiz or caminho[:1] in "/\\") else ""
    for parte in re.split(r"[/\\]+", resto):
        if not parte:
            continue
        prox = os.path.join(atual, parte) if atual else parte
        if not os.path.exists(prox):
            try:
                alvo = unicodedata.normalize("NFC", parte)
                prox = next(os.path.join(atual, n) for n in os.listdir(atual or ".")
                            if unicodedata.normalize("NFC", n) == alvo)
            except (StopIteration, OSError):
                return caminho
        atual = prox
    return atual


def audio_16k(caminho, cache=None):
    """Caminho de um WAV que o soundfile lê. Vídeo ou formato comprimido passa pelo ffmpeg (16 kHz mono) uma vez."""
    if os.path.splitext(caminho)[1].lower() in (".wav", ".flac", ".ogg"):
        return caminho
    cache = cache or os.path.join(tempfile.gettempdir(), "ouvido_cache")
    os.makedirs(cache, exist_ok=True)
    st = os.stat(caminho)
    import hashlib
    chave = hashlib.sha1(f"{os.path.realpath(caminho)}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:20]
    alvo = os.path.join(cache, chave + ".wav")
    if not os.path.exists(alvo):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", caminho, "-vn", "-ac", "1", "-ar", str(TAXA), alvo],
                       check=True)
    return alvo


def clipe(nome, caminho, palavras=None, canal=None):
    caminho = achar(caminho)
    c = sinais.Clipe(nome, audio_16k(caminho), None, canal)
    if palavras:
        try:
            c.palavras = sinais.palavras_whisper(achar(palavras))
        except Exception as ex:
            print(f"aviso: transcrição de {nome} ignorada ({type(ex).__name__}: {ex})", file=sys.stderr)
    c.caminho = caminho
    return c


# ---------------------------------------------------------------- letras do modelo


def espigas(x, t0=0.0):
    """O que o modelo de letras escreve para x: lista de (letra ou "|", tempo do centro do quadro, probabilidade)."""
    if len(x) < int(0.2 * TAXA):
        return []
    voc = alinhar.vocab()
    inv = {v: k for k, v in voc.items()}
    em = alinhar.emissoes(x)
    ids = em.argmax(1)
    pad = voc.get("<pad>", 0)
    saida, ant = [], -1
    for q, i in enumerate(ids):
        if i != ant and i != pad:
            ch = inv.get(int(i), "")
            if ch == "|" or (len(ch) == 1 and ch.isalpha()):
                saida.append((ch, t0 + q * Q + MEIO_Q, float(np.exp(em[q, i]))))
        ant = i
    return saida


def espigas_longas(x, t0=0.0, bloco=18.0, borda=2.0):
    """Letras de um áudio longo, em blocos com sobreposição (cada bloco só contribui com o miolo)."""
    n = len(x) / TAXA
    if n <= bloco + 2 * borda:
        return espigas(x, t0)
    saida, a = [], 0.0
    while a < n:
        ini, fim = max(0.0, a - borda), min(n, a + bloco + borda)
        es = espigas(x[int(ini * TAXA):int(fim * TAXA)], t0 + ini)
        saida += [e for e in es if t0 + a <= e[1] < t0 + a + bloco]
        a += bloco
    return saida


def palavras_de(esp, a=None, b=None):
    """Agrupa as letras em palavras, pelas marcas "|" e por buraco de mais de 0,35 s entre duas letras (o modelo às
    vezes não marca a fronteira antes de uma pausa): dicts {texto, letras: [(ch, t)], ini, fim, barra}. `barra` é o
    tempo do "|" que fecha a palavra (None se não houve). Com a e b (limites da janela analisada), palavra colada
    na borda sai: está partida pela janela, não pelo corte."""
    ws, cur = [], []

    def fecha(barra):
        nonlocal cur
        if cur:
            ws.append({"texto": "".join(c for c, _ in cur), "letras": cur, "ini": cur[0][1], "fim": cur[-1][1],
                       "barra": barra})
            cur = []

    for ch, t, _ in esp:
        if ch == "|":
            if cur:
                fecha(t)
            elif ws and ws[-1]["barra"] is None and t - ws[-1]["fim"] < 0.35:
                ws[-1]["barra"] = t
        else:
            if cur and t - cur[-1][1] > 0.35:
                fecha(None)
            cur.append((ch, t))
    fecha(None)
    if a is not None and ws and ws[0]["ini"] - a < 0.25:
        ws = ws[1:]
    if b is not None and ws and b - ws[-1]["fim"] < 0.2 and ws[-1]["barra"] is None:
        ws = ws[:-1]
    return ws


def texto_de(ws):
    return " ".join(w["texto"] for w in ws)


# ---------------------------------------------------------------- uma ponta, olhada no bruto


class Lado:
    """O bruto em volta de um ponto de corte: letras do modelo, palavras e medidas acústicas (5 ms)."""

    def __init__(self, c, t, tipo):
        self.c, self.t, self.tipo = c, float(t), tipo
        antes, depois = (L["janela_antes"], L["janela_depois"]) if tipo == "saida" else (L["janela_depois"],
                                                                                         L["janela_antes"])
        self.a, self.b = max(0.0, t - antes), min(c.dur, t + depois)
        self.esp = espigas(c.x[int(self.a * TAXA):int(self.b * TAXA)], self.a)
        # palavra colada na borda da janela sai (partida pela janela), menos quando a borda é o começo ou o fim do arquivo
        self.ws = palavras_de(self.esp, self.a if self.a > 0.01 else None, self.b if self.b < c.dur - 0.01 else None)
        self.J = c.janela(max(0.0, t - 0.9), min(c.dur, t + 0.9))
        p = c.piso
        J = self.J
        self.fala = (J.vozeado & (J.tot > p["tot"] + 6)) | J.chiado
        self._juntar_partidas()

    def _juntar_partidas(self):
        """Palavra que o `palavras_de` partiu só porque uma letra demorou (o "s" longo de "wireles|s" sai 0,36 s depois
        do "e") volta a ser uma: entre os dois pedaços não há "|" nem pausa de verdade (120 ms sem voz nem chiado)."""
        J, ws, k = self.J, self.ws, 0
        while k + 1 < len(ws):
            a, b = ws[k], ws[k + 1]
            if a["barra"] is None and J.t[0] <= a["fim"] and b["ini"] <= J.t[-1] and b["ini"] - a["fim"] < 0.8:
                i, j = J.i(a["fim"]), J.i(b["ini"])
                maior = cur = 0
                for q in range(i, j + 1):
                    cur = 0 if self.fala[q] else cur + 1
                    maior = max(maior, cur)
                if maior * HOP < 0.12:
                    ws[k] = {"texto": a["texto"] + b["texto"], "letras": a["letras"] + b["letras"], "ini": a["ini"],
                             "fim": b["fim"], "barra": b["barra"]}
                    del ws[k + 1]
                    continue
            k += 1

    # -- acústica

    def dur_fala(self, a, b):
        """Segundos com voz ou chiado entre a e b."""
        J = self.J
        if b <= a:
            return 0.0
        i, j = J.i(a), J.i(b)
        return float(self.fala[i:j + 1].sum() * HOP)

    def fala_contigua_depois(self, t, ate):
        """Quanto de voz ou chiado segue de t para a frente sem buraco de mais de 15 ms, até `ate`."""
        J = self.J
        i, j = J.i(t), J.i(ate)
        ult, buraco = None, 0
        for k in range(i, j + 1):
            if self.fala[k]:
                ult, buraco = k, 0
            else:
                buraco += 1
                if buraco > 3:
                    break
        return 0.0 if ult is None else float((ult - i + 1) * HOP)

    def so_sopro(self, a, b):
        """O som entre a e b é sopro (respiração, ar), e não fala: quase sem voz e sem nenhuma letra do modelo ali."""
        J = self.J
        i, j = J.i(min(a, b)), J.i(max(a, b))
        if j <= i:
            return False
        if any(min(a, b) - 0.02 <= tt <= max(a, b) + 0.02 for ch, tt, _ in self.esp if ch != "|"):
            return False
        return float(np.mean(J.vozeado[i:j + 1])) < 0.25

    def fala_contigua_antes(self, t, desde):
        J = self.J
        i, j = J.i(desde), J.i(t)
        pri, buraco = None, 0
        for k in range(j, i - 1, -1):
            if self.fala[k]:
                pri, buraco = k, 0
            else:
                buraco += 1
                if buraco > 3:
                    break
        return 0.0 if pri is None else float((j - pri + 1) * HOP)

    def chiado_antes(self, t, raio=0.3):
        """Quanto chiado há colado antes de t. O chiado de um "s" que morre pisca nos últimos quadros: buraco de até
        30 ms não interrompe a conta (senão um "s" de 200 ms parece ter 5)."""
        J = self.J
        i, j = J.i(t - raio), J.i(t)
        n = buraco = 0
        for k in range(j, i - 1, -1):
            if J.chiado[k]:
                n, buraco = n + 1, 0
            else:
                buraco += 1
                if buraco > 6:
                    break
        return n * HOP

    def chiado_depois(self, t, raio=0.25):
        J = self.J
        i, j = J.i(t), J.i(t + raio)
        n = 0
        for k in range(i, j + 1):
            if J.chiado[k]:
                n += 1
            elif n or k - i > 2:
                break
        return n * HOP

    def sujeira(self, a, b):
        """Sons sem letra entre a e b (dentro do plano): [(tipo, início, fim)]. Só o que não é fala."""
        J, achados, p = self.J, [], self.c.piso
        for e0, e1 in J.eventos():
            x0, x1 = max(a, e0), min(b, e1)
            if x1 - x0 < 0.02:
                continue
            r = J.resumo(x0, x1)
            tipo = sinais.classificar(r, False)
            agudo = float(np.max(J.agu[J.i(x0):J.i(x1) + 1]) - p["agu"])
            if tipo in ("estalo", "fragmento") and x1 - x0 < 0.08:
                # estalo de boca ("tsk"): curto, fraco na energia total e forte no agudo
                if r["pico_rel_voz"] > -15 or agudo >= 25:
                    achados.append(("estalo", x0, x1))
            elif tipo == "fragmento" and r["pico_rel_voz"] < -18:
                continue  # ruído fraco de sala
            elif tipo in ("respiração", "hesitação", "fragmento") and x1 - x0 >= L["sujeira_min"]:
                achados.append((tipo, x0, x1))
        # sopro fraco: quase não mexe no volume total, mas enche o agudo (18 dB acima do piso dele) sem voz nem chiado
        # de consoante. Some na escuta do bruto e aparece depois da compressão da voz.
        i, j = J.i(a), J.i(b)
        if j - i >= 8:
            m = (~self.fala[i:j + 1]) & (J.agu[i:j + 1] > p["agu"] + 18) & (J.tot[i:j + 1] < self.c.voz - 15)
            ini = None
            for k in range(len(m) + 1):
                on = k < len(m) and m[k]
                if on and ini is None:
                    ini = k
                if not on and ini is not None:
                    x0, x1 = J.t[i + ini], J.t[i + k - 1]
                    if x1 - x0 >= 0.07 and not any(a0 <= x1 and a1 >= x0 for _, a0, a1 in achados):
                        achados.append(("respiração fraca", float(x0), float(x1)))
                    ini = None
        return achados

    # -- as palavras em volta do corte

    def em_volta(self):
        """(palavra que atravessa o corte ou None, última palavra inteira antes, primeira inteira depois)."""
        t = self.t
        atravessa = antes = depois = None
        for w in self.ws:
            if w["fim"] < t - L["perdida"]:
                antes = w
            elif w["ini"] >= t - L["perdida"]:
                if depois is None:
                    depois = w
            else:
                atravessa = w
        return atravessa, antes, depois


def _com_fala(lado, w, t, depois):
    """As letras de w do lado de lá do corte são fala? Sim, se há voz ou chiado por baixo; ou se o modelo as escreveu
    com certeza e há som ali (a sílaba final sussurrada do português: o "-tro" de "outro" não tem voz nem chiado).
    Não: é respiração ou ruído que o modelo escreveu como letra."""
    ts = [tt for _, tt in w["letras"] if (tt >= t - L["perdida"]) == depois]
    if not ts:
        return False
    a, b = (max(t, min(ts) - 0.04), max(ts) + 0.05) if depois else (min(ts) - 0.05, min(t, max(ts) + 0.04))
    if lado.dur_fala(a, b) >= 0.035:
        return True
    J = lado.J
    i, j = J.i(a), J.i(b)
    com_som = float((J.tot[i:j + 1] > lado.c.piso["tot"] + 12).sum() * HOP)
    ps = [p for ch, tt, p in lado.esp if ch != "|" and min(ts) - 1e-6 <= tt <= max(ts) + 1e-6]
    return com_som >= 0.04 and len(ps) >= 2 and float(np.mean(ps)) >= 0.85


def _partes(w, t):
    """Letras de w que ficam antes e depois do corte t."""
    antes = "".join(ch for ch, tt in w["letras"] if tt < t - L["perdida"])
    depois = "".join(ch for ch, tt in w["letras"] if tt >= t - L["perdida"])
    return antes, depois


def _fim_de_palavra(lado, w, prox):
    """Onde a palavra w acaba de verdade no bruto: o "|" do modelo, estendido pela voz ou chiado que ainda seguem,
    sem passar do começo da palavra seguinte."""
    teto = (prox["ini"] - 0.03) if prox else lado.b
    base = w["barra"] if w["barra"] is not None else w["fim"] + 0.04
    base = min(base, teto)
    resto = lado.fala_contigua_depois(max(w["fim"], base - 0.02), teto) if teto > base else 0.0
    return min(teto, max(base, max(w["fim"], base - 0.02) + resto))


def _ini_de_palavra(lado, w, ant):
    # nunca antes do fim da palavra anterior: o "|" dela, e pelo menos 40 ms depois do pico da última letra
    piso = max(ant["barra"] or 0.0, ant["fim"] + 0.04) if ant else lado.a
    piso = min(piso, w["ini"] - 0.012)
    antes = lado.fala_contigua_antes(w["ini"], piso)
    return max(piso, w["ini"] - max(antes, 0.02))


def _mesma(a, b):
    """Duas grafias da mesma palavra (o modelo de letras escreve como ouve: "campus" por "campos")."""
    a, b = sem_acento(norm(a)), sem_acento(norm(b))
    if not a or not b:
        return False
    return a == b or (min(len(a), len(b)) >= 3 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.72)


def _dentro_da_transcricao(lado, t):
    """Quando o modelo de letras NÃO reconheceu uma palavra que a transcrição tem ali (nome estrangeiro, marca), vale
    a transcrição: corte bem dentro do tempo dessa palavra é suspeito ("Only|Fans")."""
    # o tempo da transcrição erra por décimos de segundo: só vale se há fala dos dois lados, perto do corte
    if lado.dur_fala(t - 0.15, t) < 0.03 or lado.dur_fala(t, t + 0.15) < 0.03:
        return None
    for w in lado.c.palavras:
        if w["start"] + 0.12 < t < w["end"] - 0.12 and len(norm(w["word"])) >= 5:
            perto = [p for p in lado.ws if p["fim"] > w["start"] - 1.0 and p["ini"] < w["end"] + 1.0]
            wn = sem_acento(norm(w["word"]))
            if not any(_mesma(w["word"], p["texto"]) or wn in sem_acento(p["texto"]) for p in perto):
                return (f'pela transcrição, o corte cai dentro de "{w["word"].strip()}" ({fmt(w["start"])} a '
                        f'{fmt(w["end"])}), que o modelo de letras não reconhece: confira se a palavra está inteira')
    return None


def examinar_saida(c, t, x=0.01, ultima=None):
    """Problemas no fim de um plano que sai em t (segundos do bruto). `ultima` é a última palavra que devia ficar,
    quando a lista de cortes diz. Devolve (problemas, ponto sugerido, contexto, lado)."""
    lado = Lado(c, t, "saida")
    atr, antes, depois = lado.em_volta()
    prob, sug = [], None
    if atr is not None and not _com_fala(lado, atr, t, True):
        antes, atr = atr, None  # o que vem depois do corte não é fala: a palavra acabou antes dele
    if atr is not None and not _com_fala(lado, atr, t, False):
        depois, atr = atr, None  # idem do lado de cá: a palavra começa depois do corte
    if atr is not None:
        fica, vai = _partes(atr, t)
        so_uma = len(vai) == 1
        corpo = lado.chiado_antes(t) if (so_uma and vai in FRICATIVAS) else 0.0
        resto = lado.fala_contigua_depois(t, min(lado.b, (atr["barra"] or atr["fim"]) + 0.06))
        if so_uma and corpo >= L["corpo_fric"]:
            # o pico do modelo caiu tarde, mas a fricativa final já soou: só é problema se ficou pouco e sobrou muito
            if resto >= L["cauda_min"] and corpo < 0.10:
                prob.append(("cauda", "conferir", f'"{atr["texto"]}": o "{vai}" final segue {int(resto * 1000)} ms '
                                                  f"depois do corte (ficaram {int(corpo * 1000)} ms dele)"))
                sug = _fim_de_palavra(lado, atr, depois)
        elif len(fica) >= len(vai) or len(fica) >= 3:
            g = "erro" if (len(vai) >= 2 or resto >= L["cauda_min"]) and len(atr["texto"]) > 2 else "conferir"
            prob.append(("comida", g, f'fim de palavra comido: "{fica}|{vai}" (o corte cai dentro de "{atr["texto"]}"; '
                                      f'{int(resto * 1000)} ms de fala depois dele)'))
            sug = _fim_de_palavra(lado, atr, depois)
        else:
            g = "erro" if len(fica) >= 2 or lado.dur_fala(atr["ini"] - 0.02, t) >= L["cauda_min"] else "conferir"
            prob.append(("dentro", g, f'o plano termina com o começo de "{atr["texto"]}" ("{fica}|{vai}"): ou a palavra '
                                     "entra inteira, ou sai inteira"))
            sug = _fim_de_palavra(lado, antes, atr) if antes else None
    elif antes is not None:
        fim = _fim_de_palavra(lado, antes, depois)
        teto = (depois["ini"] - 0.02) if depois else lado.b
        ult = antes["letras"][-1][0]
        if ult in FRICATIVAS:
            # "s" final atravessado pelo corte: quanto dele ficou e quanto saiu
            corpo, resto = lado.chiado_antes(t), lado.chiado_depois(t)
            # mais da metade de um chiado final curto ficou fora também conta ("diferente|s" com um "s" de 35 ms)
            if (resto >= 0.04 and corpo < L["corpo_fric"]) or (resto >= 0.02 and corpo < 0.04 and corpo <= resto):
                g = "erro" if corpo < 0.03 and resto >= L["cauda_min"] else "conferir"
                prob.append(("cauda", g, f'o "{ult}" final de "{antes["texto"]}" foi aparado: ficaram '
                                         f"{int(corpo * 1000)} ms e {int(resto * 1000)} ms saíram"))
                # até o fim do chiado, sem entrar na palavra seguinte
                sug = min(t + resto + 0.01, depois["ini"] - 0.015) if depois else t + resto + 0.01
        elif antes["barra"] is None or t < antes["barra"] - L["barra"]:
            resto = lado.fala_contigua_depois(t, min(fim + 0.03, teto)) if t < fim else 0.0
            if resto >= L["cauda_min"]:
                g = "erro" if resto >= L["cauda_forte"] else "conferir"
                prob.append(("cauda", g, f'a voz de "{antes["texto"]}" continua {int(resto * 1000)} ms depois do corte'
                                         + (": fim da palavra cortado" if g == "erro" else "")))
                sug = fim
        if not any(f == "cauda" for f, _, _ in prob):
            # voz ou chiado atravessando o corte sem palavra nova começando: palavra que o modelo não reconhece
            # (estrangeira: "wire|less"), vogal arrastada ou hesitação. Em qualquer caso, sobra som cortado no meio.
            cont, cola = lado.fala_contigua_depois(t, min(lado.b, t + 0.5)), lado.fala_contigua_antes(t, t - 0.3)
            if cont >= 0.09 and cola >= 0.03 and (depois is None or depois["ini"] - t > 0.22) \
                    and lado.so_sopro(t, t + cont):
                prob.append(("sujeira", "sujeira", f"respiração cortada no meio no fim do plano ({int(cont * 1000)} ms "
                                                   "dela ficaram fora)"))
                if fim + 0.01 < t:
                    sug = sug or round(fim + 0.01, 3)   # sai logo depois da última palavra, antes do sopro
            elif cont >= 0.09 and cola >= 0.03 and (depois is None or depois["ini"] - t > 0.22):
                prob.append(("cauda", "erro" if cont >= 0.13 else "conferir",
                             f"a voz atravessa o corte e segue {int(cont * 1000)} ms sem palavra nova começando "
                             f'(depois de "{antes["texto"]}"): palavra que o modelo não reconhece, vogal arrastada ou '
                             "hesitação cortada no meio"))
                sug = sug or round(t + cont + 0.02, 3)
        tw = _dentro_da_transcricao(lado, t)
        if tw:
            prob.append(("texto", "conferir", tw))
        # intenção declarada: a última palavra do plano tem de ser a que a lista diz
        if ultima and not _mesma(ultima, antes["texto"]):
            k = lado.ws.index(antes)
            atras = [w for w in lado.ws[max(0, k - 3):k] if _mesma(ultima, w["texto"])]
            if atras:
                extra = texto_de(lado.ws[lado.ws.index(atras[-1]) + 1:k + 1])
                prob.append(("sobra", "erro", f'o plano devia acabar em "{ultima}", mas ainda se ouve "{extra}" depois'))
                sug = _fim_de_palavra(lado, atras[-1], lado.ws[lado.ws.index(atras[-1]) + 1])
            elif depois is not None and _mesma(ultima, depois["texto"]):
                prob.append(("comida", "erro", f'o plano devia acabar em "{ultima}", que ficou inteira depois do corte'))
                sug = _fim_de_palavra(lado, depois, None)
            else:
                prob.append(("texto", "conferir", f'a lista diz que o plano acaba em "{ultima}"; o som acaba em '
                                                  f'"{antes["texto"]}"'))
        elif (not ultima and norm(antes["texto"]) in LIGACAO and antes["barra"] is not None
              and t - antes["barra"] < 0.25):
            # palavra de ligação solta no fim do plano, colada na anterior: quase sempre sobra da frase seguinte
            k = lado.ws.index(antes)
            if k > 0 and antes["ini"] - (lado.ws[k - 1]["barra"] or lado.ws[k - 1]["fim"]) < 0.25:
                ant2 = lado.ws[k - 1]
                prob.append(("sobra", "conferir", f'o plano termina em "{antes["texto"]}" solto, depois de '
                                                  f'"{ant2["texto"]}": palavra de ligação da frase seguinte?'))
                sug = sug or _fim_de_palavra(lado, ant2, antes)
        for tipo, a0, a1 in lado.sujeira(fim + 0.02, t + x):
            prob.append(("sujeira", "sujeira", f"{tipo} no fim do plano, depois da última palavra (de {fmt(a0)} a "
                                               f"{fmt(a1)})"))
            sug = sug or max(fim, a0 - 0.02)
        if t - fim > 0.6:
            prob.append(("espera", "ritmo", f'{int((t - fim) * 1000)} ms de sala depois de "{antes["texto"]}"'))
    ctx = {"antes": texto_de([w for w in lado.ws if w["fim"] < t - L["perdida"]][-4:]),
           "atravessa": atr["texto"] if atr else None,
           "depois": texto_de([w for w in lado.ws if w["ini"] >= t - L["perdida"]][:3]),
           "fim_fala": round(_fim_de_palavra(lado, antes, depois), 3) if (antes and atr is None) else None}
    # quanto o falante demorou, no bruto, para seguir falando depois deste ponto (0 = o corte está dentro da fala)
    if atr is not None:
        ctx["pausa_bruto"] = 0.0
    elif antes is not None:
        ctx["pausa_bruto"] = round(max(0.0, depois["ini"] - ctx["fim_fala"]), 3) if depois else 9.0
    return prob, (round(float(sug), 3) if sug is not None else None), ctx, lado


def examinar_entrada(c, t, x=0.01, primeira=None):
    """Problemas no começo de um plano que entra em t. `primeira` é a primeira palavra que devia ficar."""
    lado = Lado(c, t, "entrada")
    atr, antes, depois = lado.em_volta()
    prob, sug = [], None
    if atr is not None and not _com_fala(lado, atr, t, False):
        depois, atr = atr, None  # antes do corte só há ruído que o modelo escreveu: a palavra começa depois dele
    if atr is not None and not _com_fala(lado, atr, t, True):
        antes, atr = atr, None
    if atr is not None:
        vai, fica = _partes(atr, t)  # vai = o que ficou fora do plano; fica = o que entrou
        antes_fala = lado.fala_contigua_antes(t, max(lado.a, atr["ini"] - 0.06))
        if len(fica) >= len(vai):
            g = "erro" if (len(vai) >= 2 or antes_fala >= L["cauda_min"]) and len(atr["texto"]) > 2 else "conferir"
            prob.append(("comida", g, f'começo de palavra comido: "{vai}|{fica}" (o corte cai dentro de "{atr["texto"]}"; '
                                      f'{int(antes_fala * 1000)} ms de fala antes dele)'))
            sug = _ini_de_palavra(lado, atr, antes)
        else:
            g = "erro" if len(fica) >= 2 or lado.dur_fala(t, (atr["barra"] or atr["fim"]) + 0.02) >= L["cauda_min"] \
                else "conferir"
            prob.append(("dentro", g, f'o plano começa com o fim de "{atr["texto"]}" ("{vai}|{fica}"): ou a palavra entra '
                                     "inteira, ou sai inteira"))
            sug = (_fim_de_palavra(lado, atr, depois) + 0.01) if depois else None
    elif depois is not None:
        ini = _ini_de_palavra(lado, depois, antes)
        pri = depois["letras"][0][0]
        if pri in FRICATIVAS:
            fora, dentro = lado.chiado_antes(t), lado.chiado_depois(t)
            if (fora >= 0.04 and dentro < L["corpo_fric"]) or (fora >= 0.02 and dentro < 0.04 and dentro <= fora):
                g = "erro" if dentro < 0.03 and fora >= L["cauda_min"] else "conferir"
                prob.append(("cauda", g, f'o "{pri}" inicial de "{depois["texto"]}" foi aparado: {int(fora * 1000)} ms '
                                         f"ficaram fora e só {int(dentro * 1000)} ms entraram"))
                sug = t - fora - 0.01
        if antes is not None:
            fim_ant = _fim_de_palavra(lado, antes, depois)
            dentro = lado.fala_contigua_depois(t, min(fim_ant, depois["ini"] - 0.03)) if fim_ant > t else 0.0
            if dentro >= L["cauda_min"]:
                g = "erro" if dentro >= L["cauda_forte"] else "conferir"
                prob.append(("sobra", g, f'o fim de "{antes["texto"]}" (fora do plano) ainda soa {int(dentro * 1000)} ms '
                                         "dentro dele"))
                sug = fim_ant + 0.01
        if not any(f in ("cauda", "sobra") for f, _, _ in prob):
            cont, cola = lado.fala_contigua_antes(t, max(lado.a, t - 0.5)), lado.fala_contigua_depois(t, t + 0.3)
            if cont >= 0.09 and cola >= 0.03 and (antes is None or t - antes["fim"] > 0.22) \
                    and depois["ini"] - t > 0.06 and lado.so_sopro(t - cont, t) and pri not in FRICATIVAS:
                prob.append(("sujeira", "sujeira", f"respiração cortada no meio no começo do plano ({int(cont * 1000)} "
                                                   f'ms dela ficaram fora, antes de "{depois["texto"]}")'))
                if ini - 0.02 > t:
                    sug = sug or round(ini - 0.02, 3)   # entra junto da primeira palavra, depois do sopro
            elif cont >= 0.09 and cola >= 0.03 and (antes is None or t - antes["fim"] > 0.22) \
                    and depois["ini"] - t > 0.06:
                prob.append(("cauda", "erro" if cont >= 0.13 else "conferir",
                             f"a voz já vinha {int(cont * 1000)} ms antes do corte e entra cortada no meio (antes de "
                             f'"{depois["texto"]}"): palavra que o modelo não reconhece, vogal arrastada ou hesitação'))
                sug = sug or round(t - cont - 0.02, 3)
        tw = _dentro_da_transcricao(lado, t)
        if tw:
            prob.append(("texto", "conferir", tw))
        dp = [w for w in lado.ws if w["ini"] >= t - L["perdida"]]
        if primeira and not _mesma(primeira, depois["texto"]):
            adiante = [w for w in dp[1:4] if _mesma(primeira, w["texto"])]
            if adiante:
                extra = texto_de(dp[:dp.index(adiante[0])])
                prob.append(("sobra", "erro", f'o plano devia começar em "{primeira}", mas antes se ouve "{extra}"'))
                sug = _ini_de_palavra(lado, adiante[0], dp[dp.index(adiante[0]) - 1])
            elif antes is not None and _mesma(primeira, antes["texto"]):
                prob.append(("comida", "erro", f'o plano devia começar em "{primeira}", que ficou inteira antes do corte'))
                sug = _ini_de_palavra(lado, antes, None)
            else:
                prob.append(("texto", "conferir", f'a lista diz que o plano começa em "{primeira}"; o som começa em '
                                                  f'"{depois["texto"]}"'))
        # hesitação na entrada: "é…", "e…", "i…" seguido de pausa antes da primeira palavra de verdade
        if len(dp) >= 2 and len(dp[0]["texto"]) <= 2 and dp[0]["ini"] - t < 0.6:
            fim0 = _fim_de_palavra(lado, dp[0], dp[1])
            vazio = dp[1]["ini"] - fim0 - lado.dur_fala(fim0, dp[1]["ini"] - 0.02)
            if dp[1]["ini"] - fim0 >= 0.14 and vazio >= 0.10:
                prob.append(("sujeira", "conferir", f'o plano começa com "{dp[0]["texto"]}…" e uma pausa de '
                                                    f'{int((dp[1]["ini"] - fim0) * 1000)} ms antes de "{dp[1]["texto"]}": '
                                                    "hesitação"))
                sug = _ini_de_palavra(lado, dp[1], dp[0])
        # gaguejo ou tentativa abandonada logo na entrada: "as… as histórias", "esmeralda- esmeraldas"
        if len(dp) >= 2 and dp[1]["ini"] - t < 2.5:
            a0, a1 = sem_acento(dp[0]["texto"]), sem_acento(dp[1]["texto"])
            if a0 == a1 and (len(a0) > 2 or dp[0]["texto"] == dp[1]["texto"]):
                prob.append(("repetição", "erro" if len(a0) >= 3 or dp[1]["ini"] - dp[0]["fim"] > 0.12 else "conferir",
                             f'o plano começa com "{dp[0]["texto"]} {dp[1]["texto"]}": palavra dita duas vezes'))
                sug = _ini_de_palavra(lado, dp[1], dp[0])
            elif len(a0) >= 4 and len(a1) > len(a0) and a1.startswith(a0):
                prob.append(("repetição", "conferir", f'o plano começa com "{dp[0]["texto"]}" e logo "{dp[1]["texto"]}": '
                                                      "começo abandonado e retomado?"))
                sug = _ini_de_palavra(lado, dp[1], dp[0])
        for tipo, a0, a1 in lado.sujeira(t - x, ini - 0.02):
            prob.append(("sujeira", "sujeira", f"{tipo} no começo do plano, antes da primeira palavra (de {fmt(a0)} a "
                                               f"{fmt(a1)})"))
            sug = max(sug or 0.0, min(ini - 0.02, a1 + 0.02))
        if ini - t > 0.5:
            prob.append(("espera", "ritmo", f'{int((ini - t) * 1000)} ms de sala antes de "{depois["texto"]}"'))
            sug = sug or round(ini - 0.08, 3)
    ctx = {"antes": texto_de([w for w in lado.ws if w["fim"] < t - L["perdida"]][-3:]),
           "atravessa": atr["texto"] if atr else None,
           "depois": texto_de([w for w in lado.ws if w["ini"] >= t - L["perdida"]][:4]),
           "ini_fala": round(_ini_de_palavra(lado, depois, antes), 3) if (depois and atr is None) else None}
    if atr is not None:
        ctx["pausa_bruto"] = 0.0
    elif depois is not None:
        ctx["pausa_bruto"] = round(max(0.0, ctx["ini_fala"] - _fim_de_palavra(lado, antes, depois)), 3) if antes else 9.0
    return prob, (round(float(sug), 3) if sug is not None else None), ctx, lado


# ---------------------------------------------------------------- a emenda montada


def montar(ca, sai, xs, cb, ent, xe, lado=1.4):
    """Áudio da emenda com cruzamento centrado no corte (como `cortes_fala._juncao`) e o instante da emenda nele."""
    x = max(0.0, min(xs, xe))
    ia = max(0, int((sai - lado) * TAXA))
    a = ca.x[ia:int((sai + x) * TAXA)].copy()
    b = cb.x[max(0, int((ent - x) * TAXA)):int((ent + lado) * TAXA)].copy()
    n = int(2 * x * TAXA)
    meio = sai - ia / TAXA
    if n > 1 and len(a) >= n and len(b) >= n:
        r = np.linspace(0, 1, n, dtype=np.float32)
        cruz = a[-n:] * np.cos(r * np.pi / 2) + b[:n] * np.sin(r * np.pi / 2)
        return np.concatenate([a[:-n], cruz, b[n:]]), meio
    return np.concatenate([a, b]), meio


def _letras(ws):
    return [(ch, t) for w in ws for ch, t in w["letras"]]


def ouvir_emenda(la, lb, y, meio, raio=0.7):
    """Compara o que se ouve na emenda montada com o que devia sobrar de cada lado. Devolve problemas e o texto
    ouvido. Só olha `raio` s de cada lado da emenda."""
    ouv = espigas(y, 0.0)
    esperado = [(ch, t - la.t + meio) for ch, t in _letras(la.ws) if la.t - raio <= t < la.t - L["perdida"]]
    esperado += [(ch, t - lb.t + meio) for ch, t in _letras(lb.ws) if lb.t - L["perdida"] <= t <= lb.t + raio]
    ouvido = [(ch, t) for ch, t, _ in ouv if ch != "|" and meio - raio <= t <= meio + raio]
    se, so = "".join(c for c, _ in esperado), "".join(c for c, _ in ouvido)
    prob = []
    sm = difflib.SequenceMatcher(None, se, so, autojunk=False)
    for op, i0, i1, j0, j1 in sm.get_opcodes():
        if op == "equal":
            continue
        # só conta a diferença colada na emenda (o resto é o modelo mudando de ideia com outro contexto)
        ts = [esperado[i][1] for i in range(i0, i1)] + [ouvido[j][1] for j in range(j0, j1)]
        if not ts or min(abs(t - meio) for t in ts) > 0.12:
            continue
        if op in ("delete", "replace") and (i1 - i0) - (j1 - j0) >= 2:
            prob.append(("ouvido", "conferir", f'na emenda montada somem as letras "{se[i0:i1]}" (ouve-se "{so[j0:j1]}")'))
        elif op in ("insert", "replace") and (j1 - j0) - (i1 - i0) >= 2:
            prob.append(("ouvido", "conferir", f'na emenda montada aparecem as letras "{so[j0:j1]}" (devia ser '
                                               f'"{se[i0:i1]}")'))
    antes_t = texto_de(palavras_de([e for e in ouv if meio - 1.3 <= e[1] < meio]))
    depois_t = texto_de(palavras_de([e for e in ouv if meio <= e[1] <= meio + 1.3]))
    return prob, f"{antes_t} ‖ {depois_t}"


def repeticao_na_emenda(la, lb):
    """A mesma palavra (ou o mesmo começo) dos dois lados: "dela, e | e aí", "esmeralda- | esmeraldas"."""
    A = [w for w in la.ws if w["fim"] < la.t - L["perdida"]][-3:]
    B = [w for w in lb.ws if w["ini"] >= lb.t - L["perdida"]][:3]
    if not A or not B:
        return []
    a, b = sem_acento(A[-1]["texto"]), sem_acento(B[0]["texto"])
    prob = []
    if a == b and (len(a) > 2 or A[-1]["texto"] == B[0]["texto"]):
        prob.append(("repetição", "erro" if len(a) >= 3 else "conferir", f'"{A[-1]["texto"]}" dos dois lados da emenda'))
    elif len(a) >= 4 and len(b) > len(a) and b.startswith(a[:max(4, len(a) - 1)]):
        prob.append(("repetição", "conferir", f'"{A[-1]["texto"]}" antes da emenda parece o começo de "{B[0]["texto"]}", '
                                              "que vem logo depois (tentativa abandonada?)"))
    for n in (3, 2):
        if len(A) >= n and len(B) >= n:
            sa, sb = "".join(sem_acento(w["texto"]) for w in A[-n:]), "".join(sem_acento(w["texto"]) for w in B[:n])
            if len(sa) >= 6 and difflib.SequenceMatcher(None, sa, sb).ratio() >= 0.85 and not prob:
                prob.append(("repetição", "erro", f'"{texto_de(A[-n:])}" repete dos dois lados da emenda'))
                break
    return prob


# ---------------------------------------------------------------- repetição no miolo (fala inteira)


def repeticoes(ws, janela=9.0):
    """Trechos ditos duas vezes em poucos segundos (falso começo que ficou no corte) e palavra abandonada e retomada.
    ws = palavras do modelo de letras, na ordem em que são ouvidas. Devolve [(t_primeira, t_segunda, texto, tipo)]."""
    achados, usados = [], set()
    tx = [sem_acento(w["texto"]) for w in ws]
    for i in range(len(ws)):
        if i in usados:
            continue
        # palavra abandonada: "esmeralda" + "esmeraldas"/"a cidade das esmeraldas" logo depois
        if i + 1 < len(ws) and len(tx[i]) >= 4 and tx[i + 1] != tx[i] and tx[i + 1].startswith(tx[i]) \
                and ws[i + 1]["ini"] - ws[i]["fim"] < 1.5:
            achados.append((ws[i]["ini"], ws[i + 1]["ini"], f'{ws[i]["texto"]}- {ws[i + 1]["texto"]}', "abandonada"))
        for n in (5, 4, 3, 2):
            if i + n > len(ws):
                continue
            a = "".join(tx[i:i + n])
            if len(a) < (7 if n > 2 else 9):
                continue
            for j in range(i + n, min(len(ws) - n + 1, i + n + 14)):
                if ws[j]["ini"] - ws[i + n - 1]["fim"] > janela:
                    break
                b = "".join(tx[j:j + n])
                if a == b or (n >= 3 and len(a) >= 10 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.88):
                    # retomada: o trecho volta logo (o que ficou entre os dois é o resto da tentativa largada) ou é
                    # comprido. Duas ou três palavras que voltam segundos depois, com outra frase no meio, são eco
                    # de quem fala de improviso ("as pessoas que… as pessoas que"): não é erro de corte.
                    tipo = "colada" if j == i + n else "retomada" if (j - (i + n) <= 4 or n >= 4) else "eco"
                    achados.append((ws[i]["ini"], ws[j]["ini"], texto_de(ws[i:i + n]), tipo))
                    usados.update(range(i, i + n))
                    usados.update(range(j, j + n))
                    break
            if i in usados:
                break
        if i not in usados and i + 1 < len(ws) and tx[i] == tx[i + 1] and len(tx[i]) >= 3 \
                and ws[i + 1]["ini"] - ws[i]["fim"] < 1.0:
            achados.append((ws[i]["ini"], ws[i + 1]["ini"], ws[i]["texto"], "palavra dobrada"))
            usados.update((i, i + 1))
    return achados


# ---------------------------------------------------------------- conferir uma lista de cortes


def _campo(d, *nomes, padrao=None):
    for n in nomes:
        if d.get(n) is not None:
            return d[n]
    return padrao


def normalizar_lista(lista, clipes):
    """Aceita a lista do `cortar`, planos de montagem ou qualquer lista de {clipe, entrada, saída}. Um nome de clipe
    que falta vale o único clipe dado."""
    unico = next(iter(clipes)) if len(clipes) == 1 else None
    saida = []
    for k, d in enumerate(lista):
        if "erro" in d:
            continue
        ent = _campo(d, "entrada_audio", "entrada", "inicio", "in", "src_in")
        sai = _campo(d, "audio_fim_s", "saida_audio", "saida", "fim", "out", "src_out")
        nome = _campo(d, "clipe", "fonte", "src", padrao=unico)
        if ent is None or sai is None or nome not in clipes:
            raise SystemExit(f"item {k + 1} da lista sem entrada/saída ou com clipe desconhecido: {d}")
        # fade_saida / fade_entrada: fade inteiro que termina (ou começa) no corte. O ponto que se ouve fica no meio.
        fs, fe = float(d.get("fade_saida") or 0.0), float(d.get("fade_entrada") or 0.0)
        if fs or fe:
            d = dict(d, x_saida=fs / 2 if fs else d.get("x_saida"), x_entrada=fe / 2 if fe else d.get("x_entrada"))
            sai, ent = float(sai) - fs / 2, float(ent) + fe / 2
        rot = d.get("n", d.get("id", "+".join(map(str, d["trechos"])) if "trechos" in d else k + 1))
        saida.append({"n": rot, "orig": k, "clipe": nome, "ent": float(ent), "sai": float(sai),
                      "xe": float(_campo(d, "x_entrada", "x", padrao=0.01)),
                      "xs": float(_campo(d, "x_saida", "x", padrao=0.01)),
                      "primeira": d.get("primeira"), "ultima": d.get("ultima"), "em": d.get("em")})
    return saida


def veredito(prob):
    g = {x[1] for x in prob}
    return ("ERRO" if "erro" in g else "CONFERIR" if "conferir" in g else "sujeira" if "sujeira" in g
            else "ritmo" if "ritmo" in g else "limpa")


def conferir(clipes, lista, fig=None, miolo=True, log=sys.stderr, entonacao=True):
    """Confere todas as emendas de uma lista de planos. Devolve o relatório (dict)."""
    planos = normalizar_lista(lista, clipes)
    ent_mod = None
    if entonacao:
        try:
            import entonacao as ent_mod
        except Exception:
            ent_mod = None
    emendas, t_mont = [], 0.0
    for k, p in enumerate(planos):
        nxt = planos[k + 1] if k + 1 < len(planos) else None
        ca = clipes[p["clipe"]]
        if p.get("em") is not None:
            t_mont = float(p["em"])   # a lista diz onde o plano começa no vídeo: o relatório fala no tempo do vídeo
        t_mont_fim = t_mont + (p["sai"] - p["ent"])
        if nxt and nxt["clipe"] == p["clipe"] and abs(nxt["ent"] - p["sai"]) < 0.03:
            t_mont = t_mont_fim  # contínuo no bruto: não é emenda
            continue
        ps, ss, cs, la = examinar_saida(ca, p["sai"], p["xs"], p["ultima"])
        prob = [("saída",) + x for x in ps]
        sug = {"saida": ss}
        e = {"emenda": len(emendas) + 1, "planos": [p["n"]] + ([nxt["n"]] if nxt else []),
             "_k": k,
             "na_fala_montada": round(t_mont_fim, 2), "clipe_saida": p["clipe"], "saida": p["sai"], "x_saida": p["xs"]}
        ouvido_txt = None
        if nxt:
            cb = clipes[nxt["clipe"]]
            pe, se, ce, lb = examinar_entrada(cb, nxt["ent"], nxt["xe"], nxt["primeira"])
            prob += [("entrada",) + x for x in pe]
            sug["entrada"] = se
            prob += [("emenda",) + x for x in repeticao_na_emenda(la, lb)]
            y, meio = montar(ca, p["sai"], p["xs"], cb, nxt["ent"], nxt["xe"])
            po, ouvido_txt = ouvir_emenda(la, lb, y, meio)
            prob += [("emenda",) + x for x in po]
            # pausa que se ouve: do fim da fala de A ao começo da fala de B
            if cs.get("fim_fala") is not None and ce.get("ini_fala") is not None:
                e["pausa_ouvida"] = round(max(0.0, p["sai"] - cs["fim_fala"]) + max(0.0, ce["ini_fala"] - nxt["ent"]), 3)
            if ent_mod is not None:
                try:
                    info, avisos = ent_mod.na_emenda(ca, p["sai"], cb, nxt["ent"], cs.get("fim_fala"), ce.get("ini_fala"),
                                                     cs.get("pausa_bruto"), ce.get("pausa_bruto"))
                    e["entonacao"] = info
                    prob += [("emenda", "entonação", "conferir", m) for m in avisos]
                    pz = e.get("pausa_ouvida")
                    if pz is not None and info["A_termina"] == "fecha" and not info["A_no_meio_do_grupo"] and pz < 0.06:
                        prob.append(("emenda", "pausa", "ritmo", f"a frase fecha e a seguinte entra em {int(pz * 1000)} ms: "
                                                                 "sem respiro"))
                    elif pz is not None and pz > 0.7:
                        prob.append(("emenda", "pausa", "ritmo", f"pausa ouvida de {int(pz * 1000)} ms"))
                except Exception as ex:
                    e["entonacao_erro"] = str(ex)
            e.update(clipe_entrada=nxt["clipe"], entrada=nxt["ent"], x_entrada=nxt["xe"],
                     bruto_entrada=f'{ce["antes"]} [{"…" + ce["atravessa"] + "…" if ce["atravessa"] else ""}] » {ce["depois"]}')
        elif k == 0:
            pass
        e["bruto_saida"] = f'{cs["antes"]} « [{"…" + cs["atravessa"] + "…" if cs["atravessa"] else ""}] {cs["depois"]}'
        # dois critérios independentes vendo fala na mesma ponta sobem de "conferir" para "erro"
        for onde in ("saída", "entrada"):
            fam = {f for o, f, g, _ in prob if o == onde and g in ("conferir", "erro")
                   and f in ("comida", "cauda", "sobra", "dentro")}
            if fam and any(o == "emenda" and f == "ouvido" for o, f, _, _ in prob):
                prob = [(o, f, "erro" if (o == onde and f in fam) else g, m) for o, f, g, m in prob]
        e["nivel"] = veredito([(f, g, m) for _, f, g, m in prob])
        e["problemas"] = [{"onde": o, "tipo": f, "gravidade": g, "o_que": m} for o, f, g, m in prob]
        e["ouvido_na_emenda"] = ouvido_txt
        e["sugestao"] = {k2: v for k2, v in sug.items() if v is not None}
        if fig and e["nivel"] != "limpa":
            try:
                import figura
                os.makedirs(fig, exist_ok=True)
                arq = os.path.join(fig, f'emenda_{e["emenda"]:03d}.png')
                figura.emenda(arq, la, lb if nxt else None, e)
                e["figura"] = arq
            except Exception as ex:  # a figura nunca derruba a conferência
                e["figura_erro"] = str(ex)
        emendas.append(e)
        print(f'{e["emenda"]:>4} {str(p["n"]):>8} {e["nivel"]:9s} '
              + "; ".join(m for _, _, g, m in prob if g != "ritmo")[:200], file=log)
        t_mont = t_mont_fim
    # entrada do primeiro plano
    if planos:
        p = planos[0]
        pe, se, ce, _ = examinar_entrada(clipes[p["clipe"]], p["ent"], p["xe"], p["primeira"])
        if pe:
            emendas.insert(0, {"emenda": 0, "planos": [p["n"]], "na_fala_montada": 0.0, "entrada": p["ent"],
                               "nivel": veredito(pe), "sugestao": {"entrada": se} if se else {},
                               "problemas": [{"onde": "entrada", "tipo": f, "gravidade": g, "o_que": m} for f, g, m in pe]})
    rel = {"emendas": emendas, "resumo": {n: sum(e["nivel"] == n for e in emendas)
                                          for n in ("ERRO", "CONFERIR", "sujeira", "ritmo", "limpa")}}
    if miolo:
        rel["repeticoes"] = miolo_repeticoes(clipes, planos)
        rel["resumo"]["repetições"] = sum(1 for x in rel["repeticoes"] if x["tipo"] != "eco")
    return rel


def miolo_repeticoes(clipes, planos):
    """Escreve a fala montada inteira com o modelo de letras e procura trecho dito duas vezes."""
    ws, t_mont = [], 0.0
    for p in planos:
        c = clipes[p["clipe"]]
        x = c.x[int(p["ent"] * TAXA):int(p["sai"] * TAXA)]
        if p.get("em") is not None:
            t_mont = float(p["em"])
        for w in palavras_de(espigas_longas(x, 0.0)):
            w = dict(w, bruto=round(p["ent"] + w["ini"], 2), plano=p["n"], clipe=p["clipe"])
            w["ini"], w["fim"] = w["ini"] + t_mont, w["fim"] + t_mont
            ws.append(w)
        t_mont += p["sai"] - p["ent"]
    por_t = {round(w["ini"], 3): w for w in ws}
    saida = []
    for t1, t2, texto, tipo in repeticoes(ws):
        w1, w2 = por_t[round(t1, 3)], por_t[round(t2, 3)]
        saida.append({"na_fala_montada": [round(t1, 2), round(t2, 2)], "bruto": [w1["bruto"], w2["bruto"]],
                      "planos": [w1["plano"], w2["plano"]], "texto": texto, "tipo": tipo})
    return saida


# ---------------------------------------------------------------- ajustar sozinho


# "dentro" (corte no meio de uma palavra sem dizer se ela entra ou sai), "texto" e "entonação" pedem decisão de quem
# edita; pausa longa pode ser de propósito. O resto tem conserto objetivo.
AJUSTAVEL = {"comida", "cauda", "sujeira", "repetição", "sobra"}


def ajustar(clipes, lista, passadas=3, log=sys.stderr):
    """Aplica o ponto sugerido nas pontas com problema objetivo e confere de novo, até 3 vezes. Não decide intenção:
    "conferir" de texto ou de entonação fica para quem edita. Devolve (lista ajustada, mudanças, relatório final).
    A lista ajustada tem os mesmos itens da original, com entrada_audio e saida_audio novos."""
    lista = [dict(d) for d in lista]
    mudancas = []
    rel = None
    sentido = {}   # (item, ponta) → +1 ou −1: para que lado a ponta já andou
    presas = set() # pontas que quiseram voltar: sem ponto limpo, ficam como estão e vão para quem edita
    for passada in range(passadas):
        rel = conferir(clipes, lista, miolo=False, log=open(os.devnull, "w"), entonacao=False)
        planos = normalizar_lista(lista, clipes)
        mexeu = 0
        for e in rel["emendas"]:
            if e["nivel"] in ("limpa", "ritmo") or "_k" not in e:
                continue
            k = e["_k"]
            for onde, chave, idx in (("saída", "saida", k), ("entrada", "entrada", k + 1)):
                novo = e.get("sugestao", {}).get(chave)
                # só o que é erro ou sujeira; "conferir" é dúvida, e dúvida quem resolve é quem edita
                tipos = {p["tipo"] for p in e["problemas"] if p["onde"] == onde and p["gravidade"] in ("erro", "sujeira")}
                if novo is None or not tipos or not tipos <= AJUSTAVEL or idx >= len(planos):
                    continue
                pl = planos[idx]
                velho = pl["sai"] if chave == "saida" else pl["ent"]
                if abs(novo - velho) < 0.008 or abs(novo - velho) > 1.2:
                    continue
                if (chave == "saida" and novo <= pl["ent"] + 0.2) or (chave == "entrada" and novo >= pl["sai"] - 0.2):
                    continue
                chave_p = (pl["orig"], chave)
                lado_novo = 1 if novo > velho else -1
                if chave_p in presas:
                    continue
                if sentido.get(chave_p, lado_novo) != lado_novo:
                    # um critério empurra para cá e outro para lá (fala corrida): não há ponto limpo
                    presas.add(chave_p)
                    continue
                sentido[chave_p] = lado_novo
                d = lista[pl["orig"]]
                campo = next((n for n in (("audio_fim_s", "saida_audio", "saida", "fim", "out", "src_out") if chave == "saida"
                                          else ("entrada_audio", "entrada", "inicio", "in", "src_in")) if d.get(n) is not None))
                d[campo] = round(float(novo), 4)
                mudancas.append({"plano": pl["n"], "ponta": chave, "de": round(velho, 4), "para": round(float(novo), 4),
                                 "passada": passada + 1,
                                 "porque": "; ".join(p["o_que"] for p in e["problemas"] if p["onde"] == onde)[:240]})
                mexeu += 1
        print(f"passada {passada + 1}: {mexeu} pontas ajustadas "
              f'({rel["resumo"]["ERRO"]} ERRO, {rel["resumo"]["CONFERIR"]} CONFERIR antes dela)', file=log)
        if not mexeu:
            break
    rel = conferir(clipes, lista, miolo=True, log=log)
    planos = normalizar_lista(lista, clipes)
    rel["sem_ponto_limpo"] = [{"plano": planos_n, "ponta": ch} for planos_n, ch in
                              ((next((p["n"] for p in planos if p["orig"] == o), o), ch) for o, ch in sorted(presas))]
    return lista, mudancas, rel


# ---------------------------------------------------------------- relatório em texto


def _limpar_interno(rel):
    for e in rel.get("emendas", []):
        e.pop("_k", None)
    return rel


def relatorio_txt(rel, titulo=""):
    r = rel["resumo"]
    linhas = [f"# Ouvido · {titulo}".rstrip(" ·"), "",
              f'{len(rel["emendas"])} emendas: {r["ERRO"]} ERRO, {r["CONFERIR"]} CONFERIR, {r["sujeira"]} sujeira, '
              f'{r.get("ritmo", 0)} ritmo, {r["limpa"]} limpas' + (f'; {r["repetições"]} repetições no miolo' if "repetições" in r else ""), ""]
    for e in rel["emendas"]:
        if e["nivel"] == "limpa":
            continue
        t = e.get("no_final", e.get("na_fala_montada", 0))
        linhas.append(f'## Emenda {e["emenda"]} · planos {e["planos"]} · {int(t // 60):02d}:{t % 60:05.2f} · {e["nivel"]}')
        if "bruto_saida" in e:
            linhas.append(f'- bruto na saída ({fmt(e["saida"])}): {e["bruto_saida"]}')
        if "bruto_entrada" in e:
            linhas.append(f'- bruto na entrada ({fmt(e["entrada"])}): {e["bruto_entrada"]}')
        if e.get("ouvido_na_emenda"):
            linhas.append(f'- ouve-se: "{e["ouvido_na_emenda"]}"')
        for p in e["problemas"]:
            linhas.append(f'- **{p["gravidade"]}** ({p["onde"]}, {p["tipo"]}): {p["o_que"]}')
        if e.get("sugestao"):
            linhas.append("- ponto sugerido: " + ", ".join(f"{k} {fmt(v)}" for k, v in e["sugestao"].items()))
        if e.get("figura"):
            linhas.append(f'- figura: {e["figura"]}')
        linhas.append("")
    linhas.append("## Leitura das emendas (todas): leia como texto; frase quebrada, palavra a mais ou sem sentido é erro")
    for e in rel["emendas"]:
        if not e.get("ouvido_na_emenda"):
            continue
        t = e.get("no_final", e.get("na_fala_montada", 0))
        en = e.get("entonacao") or {}
        marca = {"fecha": "↘", "no_ar": "→", "sobe": "↗", "meio": "·"}.get(en.get("A_termina"), " ")
        nv = "" if en.get("A_nivel") is None else f'{int(en["A_nivel"] * 100):3d}%'
        dg = "" if en.get("degrau_st") is None else f' degrau {en["degrau_st"]:+.0f}st'
        pz = "" if e.get("pausa_ouvida") is None else f' pausa {e["pausa_ouvida"]:.2f}'
        linhas.append(f'- {e["emenda"]:>3} {int(t // 60):02d}:{t % 60:05.2f} {e["nivel"]:8s} {marca}{nv}{dg}{pz} | '
                      f'{e["ouvido_na_emenda"]}')
    linhas.append("")
    cegos = (rel.get("mapa") or {}).get("fala_sem_plano") or []
    if cegos:
        linhas.append("## Fala do final que não casou com nenhum bruto (a conferência não viu estes trechos: plano "
                      "muito curto, bruto que faltou ou fala sob música; confira pela lista de cortes)")
        for c in cegos:
            linhas.append(f'- {int(c["de"] // 60):02d}:{c["de"] % 60:05.2f} a {int(c["ate"] // 60):02d}:{c["ate"] % 60:05.2f}: '
                          f'"{c["ouve_se"]}"')
        linhas.append("")
    if rel.get("mapa") and rel["mapa"].get("aviso"):
        linhas.insert(3, f'**Aviso:** {rel["mapa"]["aviso"]}')
    if rel.get("repeticoes"):
        linhas.append("## Repetições no miolo (ler e decidir: retórica ou tentativa que ficou?)")
        ecos = sum(1 for x in rel["repeticoes"] if x["tipo"] == "eco")
        if ecos:
            linhas.append(f"({ecos} ecos fora da lista: duas ou três palavras que voltam segundos depois, com outra "
                          "frase no meio. Estão no .json.)")
        for x in rel["repeticoes"]:
            if x["tipo"] == "eco":
                continue
            t = x["na_fala_montada"][0]
            linhas.append(f'- {int(t // 60):02d}:{t % 60:05.2f} ({x["tipo"]}; bruto {x["bruto"][0]} e {x["bruto"][1]}, '
                          f'planos {x["planos"]}): "{x["texto"]}"')
    return "\n".join(linhas) + "\n"


# ---------------------------------------------------------------- ponto (sonda)


def ponto(c, t, raio=0.45):
    la = Lado(c, t, "saida")
    J, p = la.J, c.piso
    print("letras:", " ".join(f"{ch}@{tt:.2f}" for ch, tt, _ in la.esp if abs(tt - t) < 1.6))
    print("palavras:", " · ".join(f'{w["texto"]}[{w["ini"]:.2f}–{w["fim"]:.2f}{"|" if w["barra"] else ""}]'
                                   for w in la.ws if abs(w["ini"] - t) < 1.6))
    print("   tempo   tot   med   agu voz chi fala")
    for k in range(J.i(t - raio), J.i(t + raio), 2):
        print(f"{J.t[k]:9.3f} {J.tot[k] - p['tot']:5.1f} {J.med[k] - p['med']:5.1f} {J.agu[k] - p['agu']:5.1f}  "
              f"{'v' if J.vozeado[k] else '.'}   {'c' if J.chiado[k] else '.'}   {'#' if la.fala[k] else ' '}"
              f"{'  <== ' + fmt(t) if abs(J.t[k] - t) < 0.005 else ''}")
    for nome, f in (("como saída", examinar_saida), ("como entrada", examinar_entrada)):
        pr, sg, cx, _ = f(c, t)
        print(f"{nome}: {veredito(pr)}", "; ".join(m for _, _, m in pr), f"→ sugerido {sg}" if sg else "")


# ---------------------------------------------------------------- linha de comando


def _pares(xs):
    return dict(x.split("=", 1) for x in (xs or []))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("conferir")
    s.add_argument("--audio", action="append", help="CLIPE=arquivo (wav, ou vídeo: extrai sozinho). Dispensável "
                                                    "quando o clipe de cada plano já é o caminho do arquivo")
    s.add_argument("--palavras", action="append", help="CLIPE=transcrição.json do bruto (opcional: dá a pontuação "
                                                       "para a entonação)")
    s.add_argument("--canal", type=int)
    s.add_argument("--sem-entonacao", action="store_true")
    s.add_argument("lista")
    s.add_argument("-o", "--saida")
    s.add_argument("--fig", help="pasta para as figuras das emendas não limpas")
    s.add_argument("--sem-miolo", action="store_true", help="não procurar repetição no miolo")
    s = sub.add_parser("ajustar")
    s.add_argument("--audio", action="append")
    s.add_argument("--palavras", action="append")
    s.add_argument("--canal", type=int)
    s.add_argument("lista")
    s.add_argument("-o", "--saida", required=True, help="lista ajustada (.json); o relatório sai ao lado")
    s.add_argument("--fig")
    s = sub.add_parser("final")
    s.add_argument("--final", required=True, help="voz final (ou o áudio do render)")
    s.add_argument("--audio", action="append", required=True, help="CLIPE=bruto (repita)")
    s.add_argument("--canal", type=int)
    s.add_argument("-o", "--saida")
    s.add_argument("--fig")
    s.add_argument("--mapa", help="grava aqui a lista de planos descoberta (para conferir ou reaproveitar)")
    s = sub.add_parser("ponto")
    s.add_argument("--audio", required=True)
    s.add_argument("--canal", type=int)
    s.add_argument("t", type=float)
    a = ap.parse_args()
    if a.cmd == "ponto":
        ponto(clipe("x", a.audio, canal=a.canal), a.t)
        return
    pal = _pares(getattr(a, "palavras", None))
    clipes = {n: clipe(n, arq, pal.get(n), a.canal) for n, arq in _pares(a.audio).items()}
    if a.cmd == "conferir":
        lista = json.load(open(a.lista, encoding="utf-8"))
        for d in lista:  # lista vinda do Resolve: o clipe é o caminho do arquivo
            n = d.get("clipe")
            if n and n not in clipes and os.path.exists(n):
                clipes[n] = clipe(n, n, pal.get(n), a.canal)
        rel = conferir(clipes, lista, fig=a.fig, miolo=not a.sem_miolo, entonacao=not a.sem_entonacao)
        titulo = os.path.basename(a.lista)
    elif a.cmd == "ajustar":
        lista = json.load(open(a.lista, encoding="utf-8"))
        for d in lista:
            n = d.get("clipe")
            if n and n not in clipes and os.path.exists(n):
                clipes[n] = clipe(n, n, pal.get(n), a.canal)
        nova, mud, rel = ajustar(clipes, lista)
        json.dump(nova, open(a.saida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        base = os.path.splitext(a.saida)[0]
        json.dump(mud, open(base + ".mudancas.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        rel["mudancas"] = mud
        json.dump(_limpar_interno(rel), open(base + ".ouvido.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        txt = relatorio_txt(rel, os.path.basename(a.lista) + " (ajustada)")
        if rel.get("sem_ponto_limpo"):
            txt += "\n## Pontas sem ponto limpo (um critério empurra para cada lado: decida olhando a figura)\n" + "".join(
                f'- plano {x["plano"]}, {x["ponta"]}\n' for x in rel["sem_ponto_limpo"])
        txt += "\n## Pontas ajustadas\n" + "".join(f'- plano {m["plano"]}, {m["ponta"]}: {fmt(m["de"])} → {fmt(m["para"])} '
                                                    f'({m["porque"]})\n' for m in mud)
        open(base + ".ouvido.md", "w", encoding="utf-8").write(txt)
        print(f"{len(mud)} pontas ajustadas;", json.dumps(rel["resumo"], ensure_ascii=False), file=sys.stderr)
        return
    else:
        import casar_final
        fin = clipe("final", a.final)
        lista, info = casar_final.mapear(fin, clipes)
        if a.mapa:
            json.dump(lista, open(a.mapa, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        rel = conferir(clipes, lista, fig=a.fig, miolo=False)
        rel["mapa"] = info
        casar_final.anotar(rel, lista, fin)
        rel["resumo"] = dict(rel["resumo"], **{"repetições": len(rel.get("repeticoes", []))})
        titulo = os.path.basename(a.final)
    if a.saida:
        json.dump(_limpar_interno(rel), open(a.saida, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        open(os.path.splitext(a.saida)[0] + ".md", "w", encoding="utf-8").write(relatorio_txt(rel, titulo))
    else:
        print(relatorio_txt(rel, titulo))
    print(json.dumps(rel["resumo"], ensure_ascii=False), file=sys.stderr)


if __name__ == "__main__":
    main()
