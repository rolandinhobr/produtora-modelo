#!/usr/bin/env python3
"""Pontos de corte de fala por critérios combinados, e QA das emendas. Método em `Ilha de Edição/cortes-de-fala.md`.

  cortar  recebe os trechos aproximados (decupagem) e devolve, para cada um, a entrada e a saída exatas do áudio, o
          cruzamento que cabe em cada ponta, a confiança e o porquê. Também varre o miolo de cada trecho atrás de
          respiração, hesitação, fragmento, estalo e pausa longa entre as palavras; com --limpar-dentro, corta a
          hesitação, o fragmento e a pausa longa (o trecho vira dois) e marca a respiração e o estalo para atenuar.
  qa      recebe a lista final de cortes (a estrutura que o `cortar` grava, ou a de um projeto antigo) e aponta as
          emendas e os trechos suspeitos por critérios independentes, sem depender só de transcrição.
  ver     tabela quadro a quadro de um pedaço do áudio (bandas, sonoridade, VAD, eventos, letras alinhadas), para quem
          revisa conferir uma emenda com os próprios olhos.

Critérios combinados em cada ponta: alinhamento forçado letra a letra (wav2vec2 pt, `alinhar.py`), eventos de som
(energia total, banda aguda para as fricativas, sonoridade pelo Praat), VAD (Silero) e fluxo espectral
(`sinais.py`).

Uso:
  cortes_fala.py cortar --fps 29.97 --audio C5638=voz.wav --palavras C5638=C5638.json trechos.json -o cortes.json
                        [--limpar-dentro] [--canal N]
  cortes_fala.py qa --fps 29.97 --audio C5638=voz.wav --palavras C5638=C5638.json cortes.json -o qa.json
                    [--ouvir pasta/] [--sem-miolo] [--canal N]
  cortes_fala.py ver --audio voz.wav --palavras C5638.json 145.3 146.3

trechos.json: lista de {"clipe", "inicio", "fim"} (segundos do clipe), opcionais "id", "primeira" e "ultima" (o texto
da primeira ou da última palavra que fica, quando o tempo aproximado não basta para dizer).
"""
import argparse
import json
import os
import re
import sys
import unicodedata

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import alinhar  # noqa: E402
import sinais  # noqa: E402
from sinais import HOP  # noqa: E402

# Valores de partida (segundos). x é metade do cruzamento: o som de cada lado continua x além do ponto de corte e o
# fade vai de ponto − x a ponto + x (a convenção do montar.py de um projeto anterior).
P = {"respiro": 0.15,     # som de sala depois que a voz cai de verdade, antes do ponto de saída
     "pre": 0.06,         # som de sala antes do ataque da primeira palavra
     "x": 0.05,           # metade do cruzamento, quando cabe
     "x_min": 0.004,      # menor metade de cruzamento (fala colada)
     "folga": 0.015,      # distância mínima entre o cruzamento e o som vizinho
     "colado_pos": 0.30,  # som sem letras grudado depois da última letra: acima disso, investiga
     "colado_pre": 0.15,  # idem antes da primeira letra
     "pausa_max": 0.80,   # pausa entre palavras, dentro do trecho, que já pede corte
     "pausa_frase": 0.30,  # pausa ouvida na emenda depois de fim de frase (".", "?", "!")
     "pausa_virgula": 0.20,  # depois de vírgula
     "pausa_meio": 0.12,   # no meio da frase
     "pausa_min": 0.09,    # abaixo disso a emenda soa atropelada (oclusão de plosiva em pt-BR: 45 ms em média)
     "arrasto": 0.40}     # palavra de uma ou duas letras com som vozeado mais longo que isso: vogal arrastada
HESITACOES = {"ã", "ah", "ahn", "hã", "hum", "hm", "hmm", "eh", "éh", "uh", "uhm", "ham", "aham", "ééé", "éé"}
LIGACAO = {"e", "o", "a", "os", "as", "que", "aí", "é", "né", "mas", "então", "de", "da", "do", "um", "uma", "eu"}


def norm(w):
    return re.sub(r"[^\wà-ú]", "", unicodedata.normalize("NFC", w.lower()))


def fmt(t):
    return f"{t:.3f}".replace(".", ",")


def eh_hesitacao(w):
    return norm(w["word"]) in HESITACOES


# ---------------------------------------------------------------- análise de uma região


class Analise:
    """Medidas acústicas e alinhamento forçado de uma região curta do clipe (até ~6 s)."""

    def __init__(self, clipe, t0, t1):
        self.c = clipe
        # a janela não começa nem termina no meio de uma palavra: palavra cortada pela borda ficaria fora do texto e o
        # alinhamento empurraria a vizinha para dentro do som dela ("irmãos, né": o "né" ia parar no fim de "irmãos")
        for w in clipe.palavras:
            if w["start"] < t0 < w["end"] and t0 - w["start"] < 1.5:
                t0 = w["start"] - 0.1
            if w["start"] < t1 < w["end"] and w["end"] - t1 < 1.5:
                t1 = w["end"] + 0.1
        self.t0, self.t1 = max(0.0, t0), min(clipe.dur, t1)
        self.J = clipe.janela(self.t0, self.t1)
        ws = clipe.palavras
        idx = [i for i, x in enumerate(ws) if x["start"] >= self.t0 + 0.05 and x["end"] <= self.t1 - 0.05]
        a, b = int(self.t0 * sinais.TAXA), int(self.t1 * sinais.TAXA)
        self.al = dict(zip(idx, alinhar.alinhar(clipe.x[a:b], self.t0, [ws[i] for i in idx]))) if idx else {}
        self.ev = self.J.eventos()
        # como a última ponta foi decidida: "sala" (silêncio depois/antes), "grudado" (respiração, ruído ou
        # hesitação sem silêncio), "relativo" (vão relativo) ou "corrida" (sem vão)
        self.ramo = "sala"
        self.vizinho_fraco = False  # a ponta encosta só em respiração, estalo ou ruído fraco
        self.borda_vizinho = None  # onde começa (ou acaba) essa respiração ou estalo

    def span(self, i):
        return self.al.get(i)

    def fim_seguro(self, s):
        """Fim da palavra que serve de referência para a saída: o fim da letra antes do primeiro buraco do alinhamento
        que atravessa uma pausa ("né" com o "é" posto no meio de um "ééé"). Buraco dentro de um som só, sem pausa, é
        o caminho do alinhamento que se atrasou ("apo|stam" com conf 0,2): ali valem as letras até o fim. Sem esse
        filtro, a saída de "apostam" parava no fechamento do [t] e comia o "-tam"."""
        ls = s["letras"]
        for n in range(len(ls) - 1):
            if ls[n + 1][1] - ls[n][2] > 0.15:
                e = self.evento(ls[n][2] - 0.01)
                if not (e and e[0] <= ls[n + 1][1] <= e[1]):
                    return ls[n][2]
        return ls[-1][2]

    def letras_em(self, a, b):
        """Alguma letra alinhada (quadro de 20 ms) cai entre a e b? Letra por letra, não a palavra inteira: palavra
        com buraco ocupa a pausa sem ter letra nela."""
        return any(s and l0 < b and l1 > a for s in self.al.values() for _, l0, l1 in s["letras"])

    def evento(self, t):
        for a, b in self.ev:
            if a - 0.01 <= t <= b + 0.01:
                return a, b
        return None

    def tipo(self, a, b):
        return sinais.classificar(self.J.resumo(a, b), self.letras_em(a, b))

    def troca(self, a, b, seguinte="", exigir=False):
        """Na fala corrida, onde começa a segunda palavra: o primeiro ataque forte (fluxo espectral positivo acima do
        normal da janela) entre a última letra da primeira palavra (a) e a primeira letra da segunda (b); o corte fica
        5 ms antes do centro do quadro do ataque. Não se procura o mínimo de energia da região inteira: no fim de
        "frente" o [tʃ] tem pouca energia e parece vale, mas ainda é a palavra. Pelo mesmo motivo, o começo de um
        chiado só conta como ataque se a segunda palavra (`seguinte`) começa com fricativa. Com `exigir`, devolve None
        quando não há ataque forte (vogal só arrastada, sem troca de timbre)."""
        J = self.J
        i, j = J.i(a), J.i(b)
        if j <= i:
            return None if exigir else (a + b) / 2
        fl = J.fluxo
        med = float(np.median(fl))
        lim = med + 1.5 * 1.4826 * float(np.median(np.abs(fl - med)))
        f = fl[i:j + 1]
        fric = comeca_fricativa(seguinte)
        k = None
        for q in range(len(f)):
            pico = f[q] >= lim and (q == 0 or f[q] >= f[q - 1]) and (q == len(f) - 1 or f[q] >= f[q + 1])
            if pico and not fric and J.chiado[min(i + q + 2, len(fl) - 1)] and not J.chiado[max(i + q - 2, 0)]:
                continue
            if pico:
                k = q
                break
        if k is None:
            if exigir:
                return None
            k = int(np.argmax(f))
        return float(J.t[i + k] - HOP)

    def vale_vocalico(self, a, b):
        """Entre duas vogais emendadas, o vale da banda média (média de 3 quadros) de a até b ou até a voz parar (o
        que vem antes: parar de vozear ou começar um chiado é a consoante seguinte, que não pode entrar). Só vale se
        for vale de verdade, 5 dB abaixo do pico dos dois lados (até 50 ms antes e 60 ms depois): o [w] de "imersão, o"
        fica 6 a 8 dB abaixo. Sem vale, devolve a."""
        J = self.J
        i, j = J.i(a), J.i(b)
        for k in range(i + 1, j + 1):
            if not J.vozeado[k] or J.chiado[k]:
                j = k - 1
                break
        if j <= i:
            return a
        m = np.convolve(J.med, np.ones(3) / 3, mode="same")
        k = i + int(np.argmin(m[i:j + 1]))
        antes = m[max(0, J.i(J.t[k] - 0.05)):k + 1].max()
        depois = m[k:J.i(J.t[k] + 0.06) + 1].max()
        return float(J.t[k]) if min(antes, depois) - m[k] >= 5.0 else a

    def fraco(self, a, b):
        """Som que pode ficar sob a cauda de um fade sem se ouvir: respiração ou estalo, nunca fala."""
        return self.tipo(a, b) in ("respiração", "estalo")

    def subida(self, a, b):
        """Onde a energia sobe para a palavra: maior derivada da energia entre a e b."""
        J = self.J
        i, j = J.i(a), J.i(b)
        d = np.diff(np.convolve(J.tot, np.ones(3) / 3, mode="same")[i:j + 2])
        return float(J.t[i + int(np.argmax(d))])

    def nome(self, i):
        return self.c.palavras[i]["word"].strip()

    # ---- limiar fino: a cauda fraca da palavra e o sopro que vem depois

    def _sopro(self):
        """Limiar fino: energia total 6 dB ou banda aguda 8 dB acima do piso (o maior entre o do clipe e o da janela,
        para sala ruidosa não virar som). Pega a cauda fraca da palavra que cai, a respiração fraca (que sobe primeiro
        no agudo) e o resto de boca, abaixo do limiar de som."""
        J, p = self.J, self.c.piso
        return ((J.tot > max(p["tot"], float(np.percentile(J.tot, 5))) + 6)
                | (J.agu > max(p["agu"], float(np.percentile(J.agu, 5))) + 8))

    def cauda(self, fim, prox):
        """Depois de um fim com silêncio: estende o fim pela cauda fraca da própria palavra (acima do limiar fino,
        com buracos de menos de 20 ms, até 0,1 s) e põe o próximo som no primeiro sopro que vem depois de 20 ms
        abaixo do limiar."""
        J, m = self.J, self._sopro()
        k0 = k = J.i(fim)
        borda = prox if self.borda_vizinho is None else min(prox, self.borda_vizinho)  # não entra na respiração
        ult, buraco, teto = k0, 0, min(J.i(fim + 0.10), J.i(borda) - 1)
        while k + 1 <= teto:
            k += 1
            if m[k]:
                ult, buraco = k, 0
            else:
                buraco += 1
                if buraco >= 4:
                    break
        fim2 = J.t[ult] + HOP / 2 if ult > k0 else fim
        for q in range(J.i(fim2 + 0.02), J.i(prox)):
            if m[q] and m[min(q + 1, len(m) - 1)]:
                return fim2, min(prox, J.t[q] - HOP / 2)
        return fim2, prox

    def pe(self, ini, ant):
        """Espelho da cauda na entrada: o pé fraco da subida da palavra (até 0,06 s) e o último sopro antes dele,
        separado por 20 ms abaixo do limiar."""
        J, m = self.J, self._sopro()
        k0 = k = J.i(ini)
        borda = ant if self.borda_vizinho is None else max(ant, self.borda_vizinho)
        pri, buraco, piso = k0, 0, max(J.i(ini - 0.06), J.i(borda) + 1)
        while k - 1 >= piso:
            k -= 1
            if m[k]:
                pri, buraco = k, 0
            else:
                buraco += 1
                if buraco >= 4:
                    break
        ini2 = J.t[pri] - HOP / 2 if pri < k0 else ini
        for q in range(J.i(ini2 - 0.02), J.i(ant), -1):
            if m[q] and m[max(q - 1, 0)]:
                return ini2, max(ant, J.t[q] + HOP / 2)
        return ini2, ant

    # ---- onde a voz de uma palavra acaba e o que vem depois

    def fim_da_voz(self, iw, iv):
        """(fim real da palavra iw, começo do próximo som, notas). iv = próxima palavra no bruto ou None. Palavra
        vizinha mal alinhada não é pulada: conf baixa não quer dizer que o som não está lá (o "o" de "filme, o
        paradigma" alinha com conf 0,02 e é ouvido)."""
        ws, notas, J = self.c.palavras, [], self.J
        self.ramo, self.vizinho_fraco, self.borda_vizinho = "sala", False, None
        sw, sv = self.span(iw), self.span(iv) if iv is not None else None
        ew = self.fim_seguro(sw) if sw else ws[iw]["end"]
        sn = sv["ini"] if sv else (ws[iv]["start"] if iv is not None else self.t1)
        ev = self.evento(ew - 0.02) or self.evento(ew) or (ew - 0.05, ew)
        if iv is not None and sv and ev[1] >= sn - 0.03:
            q = J.vao_relativo(ew - 0.03, sn)
            if q:
                self.ramo = "relativo"
                notas.append(f'sem silêncio de sala entre "{self.nome(iw)}" e "{self.nome(iv)}", mas com vão relativo '
                             f"(fechamento de oclusiva ou sala, 25 dB abaixo da voz) de {fmt(q[0])} a {fmt(q[1])}")
                return q[0], q[1], notas
            fim_busca = sn + 0.005
            if sn - ew < 0.04 and len(norm(ws[iv]["word"])) <= 2 and self.span(iv + 1):
                fim_busca = self.span(iv + 1)["ini"] + 0.005  # vizinha curta espremida ("que a gente"): até a seguinte
            fim = self.troca(ew, fim_busca, ws[iv]["word"])
            self.ramo = "corrida"
            notas.append(f'fala corrida: sem silêncio entre "{self.nome(iw)}" e "{self.nome(iv)}"; troca em {fmt(fim)}')
            if (re.search(r"(u|us|ão|ãos|am|om|um|ou)$", norm(ws[iw]["word"]))
                    and re.match(r"h?[aeiouáàâãéêíóôõú]", norm(ws[iv]["word"]))):
                # "-ão", "-am", "-ou" ou "-u" seguido de vogal ("imersão, o"): não há ataque, o ditongo morre num [w]
                # escuro antes da seguinte, e o primeiro pico de fluxo ainda cai dentro dele (comia o fim do "-ão",
                # o dono, 28/10). O corte vai no vale da passagem, nunca antes da troca. O "-o" átono fica de fora: ele
                # se funde com a vogal seguinte ("empenho, a" vira "empenhua") e o vale já é a vizinha; ali a troca, mais
                # seca, soa melhor. Nas outras vogais ("dela, e", "né, e", "que a") também não há vale.
                vale = self.vale_vocalico(fim, fim_busca + 0.025)
                if vale > fim + 0.005:
                    fim = vale
                    notas.append(f"vogal com vogal: corte no vale da passagem, {fmt(fim)}")
            return fim, fim, notas
        fim = ev[1]
        vz = J.fim_vozeado(ew, fim)
        # voz que continua muito além da última letra, sem letra nenhuma e com troca de timbre: hesitação grudada
        # ("dela, ééé"). Sem troca de timbre é a própria vogal arrastada ("né…"), que fica com a palavra.
        if vz is not None and vz - ew > P["colado_pos"] and not self.letras_em(ew + 0.05, vz):
            corte = self.troca(ew, min(vz, ew + 0.2), exigir=True)
            if corte is not None:
                self.ramo = "grudado"
                notas.append(f"hesitação grudada no fim da palavra (de {fmt(corte)} a {fmt(vz)}): fica fora; ouvir")
                return corte, corte, notas
            notas.append(f"vogal final arrastada até {fmt(vz)}: fica com a palavra")
        if vz is not None:
            # a consoante final surda ("s", o [tʃ] de "-te") é da palavra; o que vem depois dela pode ser respiração.
            # Um final surdo fica com a palavra (ver _guarda_final).
            fp = J.fim_chiado(vz, min(fim, vz + 0.3))
            guarda = _guarda_final(ws[iw]["word"])
            if fim - fp >= 0.15 and not self.letras_em(fp + 0.03, fim):
                r = J.resumo(fp + guarda, fim)
                if sinais.parece_respiracao(r):
                    corte = fp + guarda
                    self.ramo, self.vizinho_fraco = "grudado", True
                    notas.append(f"respiração grudada no fim da palavra (de {fmt(corte)} a {fmt(fim)}): fica fora, o "
                                 "fade pode encostar nos primeiros 20 ms dela")
                    return corte, corte + 0.02 + P["folga"], notas
        prox = self.t1
        for a, b in self.ev:
            if a > fim + HOP / 2:
                prox = a
                if self.tipo(a, min(b, a + 0.12)) != "fala":
                    notas.append(f"depois vem {self.tipo(a, b)} sem palavra (de {fmt(a)} a {fmt(b)}): fica fora")
                    if self.fraco(a, b):
                        self.borda_vizinho = a
                        prox, self.vizinho_fraco = a + 0.02, True
                break
        return fim, prox, notas

    def ataque(self, iw, ip):
        """(ataque real da palavra iw, fim do som anterior, notas). ip = palavra anterior no bruto ou None."""
        ws, notas, J = self.c.palavras, [], self.J
        self.ramo, self.vizinho_fraco, self.borda_vizinho = "sala", False, None
        sw, sp = self.span(iw), self.span(ip) if ip is not None else None
        st = sw["ini_seguro"] if sw else ws[iw]["start"]
        ep = sp["fim"] if sp else (ws[ip]["end"] if ip is not None else self.t0)
        ev = self.evento(st + 0.01) or self.evento(st + 0.03) or (st, st + 0.05)
        if ip is not None and sp and ev[0] <= ep + 0.03:
            q = J.vao_relativo(ep, st + 0.01)
            if q:
                self.ramo = "relativo"
                notas.append(f'sem silêncio de sala entre "{self.nome(ip)}" e "{self.nome(iw)}", mas com vão relativo '
                             f"(fechamento de oclusiva ou sala, 25 dB abaixo da voz) de {fmt(q[0])} a {fmt(q[1])}")
                return q[1], q[0], notas
            ini_busca = ep
            if st - ep < 0.04 and len(norm(ws[ip]["word"])) <= 2 and self.span(ip - 1):
                ini_busca = self.span(ip - 1)["fim"]
            ini = self.troca(ini_busca, st + 0.005, ws[iw]["word"])
            self.ramo = "corrida"
            notas.append(f'fala corrida: sem silêncio entre "{self.nome(ip)}" e "{self.nome(iw)}"; troca em {fmt(ini)}')
            return ini, ini, notas
        ini = ev[0]
        # ruído sem cara de fala (só grave, sem voz: pancada, boca, respiração grave) antes do ataque
        ie = J.ini_espectral(ini, st + 0.03)
        if ie - ini >= 0.03 and not self.letras_em(ini, ie - 0.02):
            self.ramo, self.vizinho_fraco = "grudado", True
            notas.append(f"ruído sem cara de fala grudado antes do ataque (de {fmt(ini)} a {fmt(ie)}): fica fora")
            return ie, ie - 0.02 - P["folga"], notas
        if st - ini > P["colado_pre"] and not self.letras_em(ini, st - 0.05):
            # consoante surda inicial vem antes do vozeamento e é da palavra ("s", "f", "ch", "p", "t", "c", e o "r"
            # dito [h]): até 0,15 s antes da voz fica com ela
            surda = norm(ws[iw]["word"])[:1] in "sfcçxptqkr"
            vz = J.ini_vozeado(st, ini)
            r = J.resumo(ini, st - 0.03)
            if r["vozeado"] >= 0.5:
                # hesitação vozeada emendada na palavra ("ééé o Bosque"): entra no ataque da palavra, se houver troca
                corte = self.troca(max(ini, st - 0.2), st + 0.005, ws[iw]["word"], exigir=True)
                if corte is not None:
                    self.ramo = "grudado"
                    notas.append(f"hesitação grudada no ataque (de {fmt(ini)} a {fmt(corte)}): fica fora; ouvir")
                    return corte, corte, notas
            lim = (vz if vz is not None else st) - (0.15 if surda else 0.03)
            if lim - ini >= 0.10:
                r = J.resumo(ini, lim)
                if sinais.parece_respiracao(r):
                    corte = self.subida(lim, (vz if vz is not None else st) + 0.01) if surda else lim
                    self.ramo, self.vizinho_fraco = "grudado", True
                    notas.append(f"respiração grudada no ataque (de {fmt(ini)} a {fmt(corte)}): fica fora, o fade pode "
                                 "encostar nos últimos 20 ms dela")
                    return corte, corte - 0.02 - P["folga"], notas
        ant = self.t0
        for a, b in reversed(self.ev):
            if b < ini - HOP / 2:
                ant = b
                tipo = self.tipo(a, b)
                if tipo != "fala":
                    notas.append(f"antes vem {tipo} (de {fmt(a)} a {fmt(b)}): fica fora")
                    if self.fraco(a, b):
                        self.borda_vizinho = b
                        ant, self.vizinho_fraco = b - 0.02, True
                break
        return ini, ant, notas


def _guarda_final(palavra):
    """Quanto depois do fim da voz ainda é a palavra, quando vem respiração grudada: o "r" final dito [h] (80 ms) e a
    vogal final que ensurdece depois de consoante surda ("muito", "isso", "frente": 40 ms). Final sonoro, 10 ms."""
    t = norm(palavra)
    if t.endswith("r"):
        return 0.08
    if re.search(r"(t|p|c|qu|ss|s|x|f|ch)[aeiou]s?$", t):
        return 0.04
    return 0.01


def comeca_fricativa(palavra):
    """A palavra começa com chiado no português do Brasil: s, z, x, j, f, v, ch, ç, c e g antes de e/i, e t e d
    antes de e/i (ditos [tʃ] e [dʒ])."""
    return bool(re.match(r"(s|z|x|j|f|v|ch|ç|[cgtd][eiéêí])", norm(palavra)))


def ponto_saida(fim, prox):
    espaco = prox - P["folga"] - fim
    if espaco >= P["respiro"] + P["x"]:
        return fim + P["respiro"], P["x"], espaco
    if espaco >= 2 * P["x_min"]:
        x = max(P["x_min"], min(P["x"], espaco / 3))
        return prox - P["folga"] - x, x, espaco
    # sem espaço nenhum (fala corrida): fade curtíssimo centrado na troca
    return fim + max(espaco, 0) / 2, P["x_min"], espaco


def ponto_entrada(ini, ant):
    espaco = ini - P["folga"] - ant
    if espaco >= P["pre"] + P["x"]:
        return ini - P["pre"], P["x"], espaco
    if espaco >= 2 * P["x_min"]:
        x = max(P["x_min"], min(P["x"], espaco / 3))
        return ant + P["folga"] + x, x, espaco
    return ini - max(espaco, 0) / 2, P["x_min"], espaco


# ---------------------------------------------------------------- uma ponta


class Ponta:
    """Entrada ou saída de um trecho, em volta da palavra iw, com a confiança de cada critério."""

    def __init__(self, clipe, iw, lado):
        self.c, self.lado, self.iw = clipe, lado, iw
        ws = clipe.palavras
        w = ws[iw]
        iv = iw + 1 if lado == "saida" else iw - 1
        self.iv = iv if 0 <= iv < len(ws) else None
        viz = ws[self.iv] if self.iv is not None else None
        # a janela leva duas palavras vizinhas do lado que sai, para o alinhamento ter onde pôr cada letra
        if lado == "saida":
            t0 = w["start"] - 1.0
            v2 = ws[min(iw + 2, len(ws) - 1)]
            t1 = (v2["end"] if viz and v2["start"] - w["end"] < 1.8 else w["end"] + 0.8) + 0.4
            t0 = max(t0, t1 - 5.0)
        else:
            v2 = ws[max(iw - 2, 0)]
            t0 = (v2["start"] if viz and w["start"] - v2["end"] < 1.8 else w["start"] - 0.8) - 0.4
            t1 = min(w["end"] + 1.0, t0 + 5.0)
        self.A = Analise(clipe, t0, t1)
        if iw not in self.A.al:  # palavra longa demais para a janela: alinha numa janela maior
            self.A = Analise(clipe, min(t0, w["start"] - 0.6), max(t1, w["end"] + 0.6))
        self.w, self.sw = w, self.A.span(iw)
        self.sv = self.A.span(self.iv) if self.iv is not None else None
        self.viz = viz
        self.notas, self.criterios = [], {}
        conf = self.sw["conf"] if self.sw else None
        self.criterios["alinhamento"] = bool(conf is not None and conf >= 0.5)
        if not self.criterios["alinhamento"]:
            self.notas.append(f'"{w["word"].strip()}" não alinhou bem (conf {conf}): vale o tempo do som')
        if lado == "saida":
            self.fim_real, self.prox, n = self.A.fim_da_voz(iw, self.iv)
            if self.A.ramo == "sala":
                self.fim_real, self.prox = self.A.cauda(self.fim_real, self.prox)
            self.ponto, x, esp = ponto_saida(self.fim_real, self.prox)
            ref = self.sw["fim"] if self.sw else w["end"]
            self._confianca(esp, ref, self.fim_real, x)
        else:
            self.ini_real, self.ant, n = self.A.ataque(iw, self.iv)
            if self.A.ramo == "sala":
                self.ini_real, self.ant = self.A.pe(self.ini_real, self.ant)
            self.ponto, x, esp = ponto_entrada(self.ini_real, self.ant)
            ref = self.sw["ini"] if self.sw else w["start"]
            self._confianca(esp, ref, self.ini_real, x)
        self.notas += n
        self.xc = round(x, 3)

    def _confianca(self, espaco, t_alinh, t_acust, x):
        J, p = self.A.J, self.ponto
        i, j = J.i(p - x), J.i(p + x) + 1
        cr = self.criterios
        # vão: sala limpa de 30 ms, ou o vizinho é só respiração, estalo ou ruído fraco (o ponto é claro)
        cr["vão"] = espaco >= 0.03 or (self.A.vizinho_fraco and espaco >= 0.0)
        cr["cruzamento da casa (2 quadros ou mais)"] = x >= 0.033
        cr["sem voz no cruzamento"] = not bool(np.any(J.vozeado[i:j] & (J.tot[i:j] > self.c.piso["tot"] + 6)))
        cr["sem chiado no cruzamento"] = not bool(np.any(J.chiado[i:j]))
        if espaco >= 0.25:  # o Silero segura a fala por 0,1 a 0,2 s depois que ela acaba: só vale em vão largo
            cr["VAD baixo no corte"] = float(np.max(J.vad[i:j])) < 0.5
        # o pico do CTC fica no começo da letra: o fim acústico costuma vir até ~0,15 s depois da última letra
        d = t_acust - t_alinh
        cr["alinhamento e som concordam"] = (-0.04 <= d <= 0.18) if self.lado == "saida" else (-0.12 <= d <= 0.04)
        ok = sum(cr.values())
        self.nivel = "alta" if ok == len(cr) else "média" if cr["vão"] and ok >= len(cr) - 2 else "baixa"
        self.ramo = self.A.ramo
        self.nota = round(ok / len(cr), 2)

    def relatorio(self):
        r = {"ponto": round(self.ponto, 4), "x": self.xc, "confianca": self.nivel, "nota": self.nota,
             "criterios": {k: bool(v) for k, v in self.criterios.items()}, "porque": self.notas,
             "palavra": self.w["word"].strip(), "ramo": self.ramo,
             "letras": [round(self.sw["ini"], 3), round(self.sw["fim"], 3)] if self.sw else None}
        if self.lado == "saida":
            r.update(fim_da_voz=round(self.fim_real, 3), proximo_som=round(self.prox, 3))
        else:
            r.update(ataque=round(self.ini_real, 3), som_anterior=round(self.ant, 3))
        return r


# ---------------------------------------------------------------- miolo do trecho


def _suspeito(ws, i):
    w = ws[i]
    letras = len(norm(w["word"]))
    return (eh_hesitacao(w) or w["word"].strip().endswith("...")
            or (w["end"] - w["start"]) > 0.15 + 0.11 * max(letras, 1))


def varrer(clipe, i0, i1):
    """Sons entre as palavras i0..i1 que não são fala: respiração e estalo (atenuar), hesitação, fragmento e pausa
    longa (cortar). Só olha de perto os pares suspeitos: vão no Whisper, palavra esticada demais (o Whisper estica a
    palavra por cima da pausa), hesitação transcrita ou reticências."""
    ws, itens, feitos, janelas = clipe.palavras, [], set(), []

    def analise(t0, t1):
        # uma análise de ~6 s serve a todos os pares suspeitos que cabem nela
        for A in janelas:
            if A.t0 <= t0 and t1 <= A.t1:
                return A
        A = Analise(clipe, t0 - 0.1, max(t1, t0 + 6.0))
        janelas.append(A)
        return A

    for i in range(i0, i1):
        if not (ws[i + 1]["start"] - ws[i]["end"] > 0.2 or _suspeito(ws, i) or _suspeito(ws, i + 1)):
            continue
        if i in feitos:
            continue
        # junta hesitações transcritas em sequência: a = última palavra boa antes, b = primeira boa depois
        a, b = i, i + 1
        while b < i1 and eh_hesitacao(ws[b]):
            b += 1
        if eh_hesitacao(ws[b]) or eh_hesitacao(ws[a]):
            continue
        feitos.update(range(a, b))
        A = analise(ws[a]["start"] - 0.4, min(ws[b]["end"] + 0.4, ws[a]["start"] + 6.0))
        if a not in A.al or b not in A.al:
            continue
        fim, prox, _ = A.fim_da_voz(a, a + 1 if b == a + 1 else None)
        if A.ramo == "sala":
            fim, _ = A.cauda(fim, prox)
        ini, ant, _ = A.ataque(b, b - 1 if b == a + 1 else None)
        if A.ramo == "sala":
            ini, _ = A.pe(ini, ant)
        sons = [(max(x, fim), min(y, ini)) for x, y in A.ev if y > fim + 0.01 and x < ini - 0.01]
        hes_texto = [ws[k]["word"].strip() for k in range(a + 1, b)]
        cortar_aqui = []
        for x, y in sons:
            if y - x < 0.01:
                continue
            tipo = A.tipo(x, y)
            if tipo == "fala":
                continue
            r = A.J.resumo(x, y)
            item = {"tipo": tipo, "de": round(x, 3), "ate": round(y, 3), "entre": [ws[a]["word"].strip(),
                                                                                      ws[b]["word"].strip()]}
            if tipo in ("respiração", "estalo"):
                item["acao"] = "atenuar"
                itens.append(item)
                continue
            # cortar pede duas evidências. Hesitação: voz sem letra E altura quase parada (o "ééé" é plano; palavra
            # que o Whisper não transcreveu tem entonação). Fragmento: forte como fala E com chiado ou voz.
            if r.get("f0_var_st") is not None:
                item["f0_var_st"] = round(r["f0_var_st"], 2)
            plana = r.get("f0_var_st") is not None and r["f0_var_st"] < 1.5
            fala_forte = r["pico_rel_voz"] > -20 and (r["chiado"] >= 0.3 or r["vozeado"] >= 0.3)
            if (tipo == "hesitação" and plana) or (tipo == "fragmento" and fala_forte and r["dur"] >= 0.05):
                item["acao"] = "cortar"
                cortar_aqui.append(item)
            else:
                item["acao"] = "conferir"
                itens.append(item)
        if hes_texto:
            cortar_aqui.append({"tipo": "hesitação", "texto": " ".join(hes_texto), "acao": "cortar",
                                "entre": [ws[a]["word"].strip(), ws[b]["word"].strip()]})
        pausa = ini - fim
        if not cortar_aqui and pausa > P["pausa_max"]:
            cortar_aqui.append({"tipo": "pausa longa", "duracao": round(pausa, 2), "acao": "cortar",
                                "entre": [ws[a]["word"].strip(), ws[b]["word"].strip()]})
        if cortar_aqui:
            sai, xs, _ = ponto_saida(fim, min((it.get("de", ini) for it in cortar_aqui), default=ini))
            ent, xe, _ = ponto_entrada(ini, max((it.get("ate", fim) for it in cortar_aqui), default=fim))
            corte = {"tipo": " + ".join(sorted({it["tipo"] for it in cortar_aqui})), "acao": "cortar",
                     "entre": [ws[a]["word"].strip(), ws[b]["word"].strip()], "palavras": [a, b],
                     "saida": round(sai, 4), "x_saida": round(xs, 3), "entrada": round(ent, 4), "x_entrada": round(xe, 3),
                     "detalhe": cortar_aqui}
            itens.append(corte)
        # vogal arrastada numa palavra curta de verdade ("e…", "o…"): não se corta palavra, só se avisa
        for k in (a, b):
            s = A.span(k)
            if s and len(norm(ws[k]["word"])) <= 2:
                ev = A.evento(s["ini"] + 0.01)
                if ev:
                    r = A.J.resumo(s["ini"], ev[1])
                    if r["dur"] > P["arrasto"] and r["vozeado"] > 0.6 and not A.letras_em(s["fim"] + 0.05, ev[1]):
                        itens.append({"tipo": "vogal arrastada", "palavra": ws[k]["word"].strip(), "acao": "conferir",
                                      "de": round(s["ini"], 3), "ate": round(ev[1], 3)})
    # a mesma pausa pode ser vista de dois pares vizinhos: fica uma vez
    unicos = []
    for it in sorted(itens, key=lambda x: x.get("de", x.get("saida", 0))):
        a = it.get("de", it.get("saida"))
        if not any(u["tipo"] == it["tipo"] and abs(u.get("de", u.get("saida")) - a) < 0.05 for u in unicos):
            unicos.append(it)
    return unicos


# ---------------------------------------------------------------- cortar


def _achar(ws, inicio, fim, primeira=None, ultima=None):
    """Palavras do trecho. O Whisper estica palavra por cima da pausa anterior ("com" de 66,28 a 67,44 quando a voz
    só começa em 67,31): palavra esticada conta pelo fim dela, que é onde a voz está."""
    def comeca_dentro(i):
        w = ws[i]
        if _suspeito(ws, i) and not eh_hesitacao(w):
            voz = max(w["start"], w["end"] - (0.05 + 0.06 * max(len(norm(w["word"])), 1)))
            return (voz + w["end"]) / 2 >= inicio
        return w["start"] >= inicio - 0.08
    perto = [i for i, w in enumerate(ws) if w["end"] > inicio - 2 and w["start"] < fim + 2]
    dentro = [i for i in perto if comeca_dentro(i) and ws[i]["end"] <= fim + 0.08]
    if not dentro:
        raise ValueError(f"nenhuma palavra entre {inicio} e {fim}")
    i0, i1 = dentro[0], dentro[-1]
    if primeira:
        i0 = next((i for i in dentro if norm(ws[i]["word"]) == norm(primeira)), None)
        if i0 is None:
            raise ValueError(f'"{primeira}" não está entre {inicio} e {fim}')
    if ultima:
        i1 = next((i for i in reversed(dentro) if norm(ws[i]["word"]) == norm(ultima)), None)
        if i1 is None:
            raise ValueError(f'"{ultima}" não está entre {inicio} e {fim}')
    if i1 < i0:
        raise ValueError(f'trecho invertido: "{ws[i0]["word"].strip()}" vem depois de "{ws[i1]["word"].strip()}"')
    return i0, i1


def quadro(t, fps):
    return round(round(t * fps) / fps, 4)


def _um_trecho(c, tr, i0, i1, fps, n):
    notas = []
    while i0 < i1 and eh_hesitacao(c.palavras[i0]):
        notas.append(f'"{c.palavras[i0]["word"].strip()}" no começo é hesitação: entra na palavra seguinte')
        i0 += 1
    while i1 > i0 and eh_hesitacao(c.palavras[i1]):
        notas.append(f'"{c.palavras[i1]["word"].strip()}" no fim é hesitação: sai antes')
        i1 -= 1
    e, s = Ponta(c, i0, "entrada"), Ponta(c, i1, "saida")
    pe, ps = e.relatorio(), s.relatorio()
    pe["porque"] = notas[:1] + pe["porque"] if notas and "começo" in notas[0] else pe["porque"]
    ps["porque"] += [x for x in notas if "no fim" in x]
    r = {"n": n, "clipe": tr["clipe"], "entrada": quadro(e.ponto, fps), "saida": quadro(s.ponto, fps),
         "entrada_audio": round(e.ponto, 4), "saida_audio": round(s.ponto, 4), "x_entrada": e.xc, "x_saida": s.xc,
         "primeira": c.palavras[i0]["word"].strip(), "ultima": c.palavras[i1]["word"].strip(),
         "bruto": [tr["inicio"], tr["fim"]], "ponta_entrada": pe, "ponta_saida": ps, "_i": (i0, i1)}
    for k in ("bloco",):
        if k in tr:
            r[k] = tr[k]
    print(f'{n!s:>6} {tr["clipe"]} {e.ponto:9.3f} a {s.ponto:9.3f}  "{r["primeira"]} … {r["ultima"]}"  '
          f'entrada {e.nivel}, saída {s.nivel}', file=sys.stderr)
    return r


def cortar(clipes, trechos, fps, limpar_dentro=False):
    saida = []
    for n, tr in enumerate(trechos, 1):
        c = clipes[tr["clipe"]]
        nome = tr.get("id", n)
        try:
            i0, i1 = _achar(c.palavras, tr["inicio"], tr["fim"], tr.get("primeira"), tr.get("ultima"))
        except ValueError as erro:
            print(f"{nome!s:>6} ERRO: {erro}", file=sys.stderr)
            saida.append({"n": nome, "clipe": tr["clipe"], "erro": str(erro), "bruto": [tr["inicio"], tr["fim"]]})
            continue
        itens = varrer(c, i0, i1)
        partes = [(i0, i1)]
        if limpar_dentro:
            partes = []
            ini = i0
            for it in itens:
                if it["acao"] == "cortar" and "palavras" in it:
                    partes.append((ini, it["palavras"][0]))
                    ini = it["palavras"][1]
            partes.append((ini, i1))
        for k, (a, b) in enumerate(partes):
            r = _um_trecho(c, tr, a, b, fps, nome if len(partes) == 1 else f"{nome}.{k + 1}")
            ta, tb = r["entrada_audio"], r["saida_audio"]
            dentro = [it for it in itens if ta <= it.get("de", it.get("saida", 0)) <= tb]
            if limpar_dentro:
                dentro = [it for it in dentro if it["acao"] != "cortar"]
            r["atenuar"] = [[it["de"], it["ate"]] for it in dentro if it["acao"] == "atenuar"]
            r["miolo"] = dentro
            saida.append(r)
    _duplicadas(clipes, [r for r in saida if "erro" not in r], fps)
    _pausas(clipes, [r for r in saida if "erro" not in r])
    for s in saida:
        s.pop("_i", None)
    return saida


def alvo_pausa(palavra):
    """Pausa ouvida que se quer numa emenda, pela pontuação da última palavra antes dela (valores de partida: em
    leitura de pt-BR a vírgula fica entre 230 e 360 ms; vídeo de canal é mais enxuto)."""
    w = palavra.strip()
    if w.endswith((".", "?", "!", "…", "...")):
        return P["pausa_frase"]
    if w.endswith((",", ";", ":")):
        return P["pausa_virgula"]
    return P["pausa_meio"]


def _pausas(clipes, saida):
    """Em cada emenda, a pausa que se ouve (respiro depois da saída + sala antes da entrada) e, quando ela fica abaixo
    do alvo porque não havia sala limpa (respiração, tentativa abandonada), quanto som de sala inserir entre os dois
    planos e de onde tirar. Som de sala, nunca a respiração."""
    for a, b in zip(saida, saida[1:]):
        sa, eb = a["ponta_saida"], b["ponta_entrada"]
        ouvida = (a["saida_audio"] - sa["fim_da_voz"]) + (eb["ataque"] - b["entrada_audio"])
        alvo = alvo_pausa(a["ultima"])
        em = {"pausa_ouvida": round(ouvida, 3), "alvo": alvo}
        falta = round(alvo - ouvida, 3)
        if falta >= 0.03:
            em["sala_a_inserir"] = falta
            em["sala_de"] = clipes[a["clipe"]].sala_perto(a["saida_audio"], falta)
        a["emenda_seguinte"] = em


NIVEL = {"baixa": 0, "média": 1, "alta": 2}


def _duplicadas(clipes, saida, fps):
    """Palavra de ligação dita duas vezes: o trecho seguinte começa com a mesma palavra que vinha logo depois da
    saída ("dela, e- | e aí"). A saída fica antes dela. Se essa emenda for colada (confiança baixa), testa a troca
    que o editor faria: manter a palavra repetida do lado de cá e entrar no trecho seguinte depois dela. O texto
    ouvido é o mesmo; fica a emenda com mais confiança."""
    for a, b in zip(saida, saida[1:]):
        c, cb = clipes[a["clipe"]], clipes[b["clipe"]]
        i1 = a["_i"][1]
        j0, j1 = b["_i"]
        prox = c.palavras[i1 + 1]["word"] if i1 + 1 < len(c.palavras) else ""
        if not (norm(prox) and norm(prox) == norm(b["primeira"])):
            continue
        ps = a["ponta_saida"]
        ps["duplicada"] = prox.strip()
        ps["porque"].append(f'"{prox.strip()}" vem logo depois no bruto e também abre o trecho seguinte: a saída '
                            f'fica antes dele; ouvir esta emenda')
        atual = min(NIVEL[ps["confianca"]], NIVEL[b["ponta_entrada"]["confianca"]])
        if atual == 2 or j0 + 1 > j1:
            continue
        s2, e2 = Ponta(c, i1 + 1, "saida"), Ponta(cb, j0 + 1, "entrada")
        if min(NIVEL[s2.nivel], NIVEL[e2.nivel]) <= atual:
            ps["porque"].append(f'testada a troca (manter "{prox.strip()}" daqui e entrar depois do dele): não melhora')
            continue
        r2s, r2e = s2.relatorio(), e2.relatorio()
        r2s["porque"].insert(0, f'troca: a emenda antes de "{prox.strip()}" era colada ({ps["confianca"]}); fica o '
                                f'"{prox.strip()}" daqui e o trecho seguinte entra depois do dele')
        r2e["porque"].insert(0, f'troca: o "{prox.strip()}" que abria este trecho ficou no anterior')
        a.update(saida=quadro(s2.ponto, fps), saida_audio=round(s2.ponto, 4), x_saida=s2.xc,
                 ultima=c.palavras[i1 + 1]["word"].strip(), ponta_saida=r2s, _i=(a["_i"][0], i1 + 1))
        b.update(entrada=quadro(e2.ponto, fps), entrada_audio=round(e2.ponto, 4), x_entrada=e2.xc,
                 primeira=cb.palavras[j0 + 1]["word"].strip(), ponta_entrada=r2e, _i=(j0 + 1, j1))


# ---------------------------------------------------------------- qa


def _juncao(c_a, sai, xs, c_b, ent, xe, lado=1.2):
    """O áudio da emenda como o motor monta (cruzamento centrado no corte), com `lado` s de cada lado."""
    T = sinais.TAXA
    x = min(xs, xe)
    ia = max(0, int((sai - lado) * T))
    a = c_a.x[ia:int((sai + x) * T)].copy()
    b = c_b.x[max(0, int((ent - x) * T)):int((ent + lado) * T)].copy()
    n = int(2 * x * T)
    meio = sai - ia / T  # o corte, em segundos desde o começo do áudio da emenda
    if n > 0 and len(a) >= n and len(b) >= n:
        r = np.linspace(0, 1, n, dtype=np.float32)
        cruz = a[-n:] * np.cos(r * np.pi / 2) + b[:n] * np.sin(r * np.pi / 2)
        return np.concatenate([a[:-n], cruz, b[n:]]), meio
    return np.concatenate([a, b]), meio


def _centro_whisper(ws, j):
    """Meio da palavra pelo Whisper; palavra esticada por cima da pausa conta pelo fim, onde a voz está."""
    w = ws[j]
    if _suspeito(ws, j) and not eh_hesitacao(w):
        return (max(w["start"], w["end"] - (0.05 + 0.06 * max(len(norm(w["word"])), 1))) + w["end"]) / 2
    return (w["start"] + w["end"]) / 2


def _palavras_do_trecho(c, ent, sai, primeira=None, ultima=None):
    """Primeira e última palavra do plano. Se a lista diz quais são (`primeira` e `ultima`, como o `cortar` grava), o
    QA confere essas: é a intenção de quem cortou. Sem isso, a palavra está no plano quando o meio dela fica entre a
    entrada e a saída, pelo alinhamento quando ele tem confiança, senão pelo Whisper (com a palavra esticada contada
    pelo fim)."""
    ws = c.palavras
    perto = [j for j, w in enumerate(ws) if w["end"] > ent - 2 and w["start"] < sai + 2]
    dentro = [j for j in perto if ent - 0.05 <= _centro_whisper(ws, j) <= sai + 0.05]
    if not dentro:
        return []
    i0, i1 = dentro[0], dentro[-1]

    def declarada(texto, t, k):
        cs = [j for j in perto if norm(ws[j]["word"]) == norm(texto) and abs(_centro_whisper(ws, j) - t) < 1.5]
        return min(cs, key=lambda j: abs(j - k)) if cs else None

    if primeira and ultima:
        a, b = declarada(primeira, ent, i0), declarada(ultima, sai, i1)
        if a is not None and b is not None and a <= b:
            return list(range(a, b + 1))

    def meio(sp):
        return float(np.mean([l0 for _, l0, _ in sp["letras"]]))

    for lado in ("saida", "entrada"):
        k = i1 if lado == "saida" else i0
        cs = list(range(max(0, k - 3), min(len(ws), k + 4)))
        t0 = min(ws[j]["start"] for j in cs) - 0.3
        t1 = min(max(ws[j]["end"] for j in cs) + 0.3, t0 + 6.0)
        A = Analise(c, t0, t1)

        def centro(j):
            sp = A.span(j)
            if sp and sp["conf"] >= 0.3 and not sp["buraco"]:
                return meio(sp)
            return _centro_whisper(ws, j)
        if lado == "saida":
            antes = [j for j in cs if centro(j) < sai]
            i1 = max(antes) if antes else i1
        else:
            depois = [j for j in cs if centro(j) > ent]
            i0 = min(depois) if depois else i0
    return list(range(i0, i1 + 1)) if i1 >= i0 else []


def _qa_entrada(e, ent, xe, c):
    """Problemas da entrada de um trecho: (família, gravidade, o quê)."""
    prob, pw, J = [], e.w["word"].strip(), e.A.J
    for a, b in e.A.ev:
        a2, b2 = max(a, ent - xe), min(b, e.ini_real - 0.01)
        if b2 - a2 > 0.01:
            tipo = e.A.tipo(a2, b2)  # só o pedaço que está dentro do plano
            g = "fala" if tipo == "fala" else "sujeira"
            prob.append(("acústico", g, f'{"fala" if g == "fala" else tipo} dentro do plano antes de "{pw}" '
                                        f"(de {fmt(a2)} a {fmt(b2)})"))
    if ent + xe > e.ini_real + 0.01:
        prob.append(("acústico", "fala", f'o fade de entrada só acaba {int((ent + xe - e.ini_real) * 1000)} ms depois '
                                         f'do ataque de "{pw}" ({fmt(e.ini_real)}): o começo some'))
    dentro_fade = (J.t >= ent - xe) & (J.t <= min(ent + xe, e.ini_real - 0.01))
    if (dentro_fade & J.vozeado & (J.tot > c.piso["tot"] + 6)).sum() * HOP > 0.010:
        prob.append(("sonoridade", "fala", "vozeamento dentro do fade de entrada, antes da primeira palavra"))
    if (dentro_fade & J.chiado).sum() * HOP > 0.010:
        prob.append(("sonoridade", "fala", "chiado dentro do fade de entrada, antes da primeira palavra"))
    if e.sv and e.sv["fim"] > ent - xe + 0.01 and e.sv["conf"] >= 0.5:
        prob.append(("alinhamento", "fala", f'"{e.viz["word"].strip()}" (fora do plano) alinha até {fmt(e.sv["fim"])}, '
                                            "dentro do fade de entrada"))
    if e.sw and e.sw["ini"] < ent - xe - 0.005 and e.sw["conf"] >= 0.5:
        prob.append(("alinhamento", "fala", f'a primeira letra de "{pw}" alinha em {fmt(e.sw["ini"])}, antes do corte'))
    if e.ini_real - ent > 0.45:
        prob.append(("ritmo", "ritmo", f'{int((e.ini_real - ent) * 1000)} ms de sala antes de "{pw}"'))
    return prob


def _qa_saida(s, sai, xs, c):
    prob, uw, J = [], s.w["word"].strip(), s.A.J
    i, j = J.i(sai - xs), J.i(sai + xs) + 1
    if sai - xs < s.fim_real - 0.01:
        prob.append(("acústico", "fala", f"o fade de saída começa {int((s.fim_real - sai + xs) * 1000)} ms antes de a "
                                         f'voz cair ({fmt(s.fim_real)}): fim de "{uw}" comido'))
    for a, b in s.A.ev:
        if s.fim_real + 0.005 < a < sai + xs - 0.005:
            tipo = s.A.tipo(a, b)
            g = "fala" if tipo in ("fala", "fragmento", "hesitação") else "sujeira"
            prob.append(("acústico", g, f"o fim do plano pega {int((sai + xs - a) * 1000)} ms de "
                                        f"{'fala' if tipo == 'fala' else tipo} (de {fmt(a)} a {fmt(b)})"))
    # quadros cujo centro cai dentro do fade; na fala corrida o fade de 8 ms encosta na voz por construção, então
    # só conta mais de 10 ms
    dentro_fade = (J.t >= sai - xs) & (J.t <= sai + xs)
    voz = dentro_fade & J.vozeado & (J.tot > c.piso["tot"] + 6)
    if voz.sum() * HOP > 0.010:
        prob.append(("sonoridade", "fala", f"{int(voz.sum() * HOP * 1000)} ms vozeados dentro do fade de saída"))
    if (dentro_fade & J.chiado).sum() * HOP > 0.010:
        prob.append(("sonoridade", "fala", "chiado de fricativa dentro do fade de saída"))
    if s.sv and s.sv["ini"] < sai + xs - 0.01 and s.sv["conf"] >= 0.5:
        prob.append(("alinhamento", "fala", f'"{s.viz["word"].strip()}" (fora do plano) alinha em {fmt(s.sv["ini"])}, '
                                            "dentro do fade de saída"))
    if s.sw and s.sw["conf"] >= 0.5 and s.sw["letras"][-1][1] > sai - xs - 0.005:
        prob.append(("alinhamento", "fala", f'a última letra de "{uw}" alinha em {fmt(s.sw["letras"][-1][1])}, dentro '
                                            "do fade ou depois do corte"))
    resp = sai - s.fim_real
    if resp > 0.45:
        prob.append(("ritmo", "ritmo", f'{int(resp * 1000)} ms de sala depois de "{uw}"'))
    elif resp < 0.12 and s.prox - s.fim_real >= 0.30:
        prob.append(("ritmo", "ritmo", f'só {int(resp * 1000)} ms de respiro depois de "{uw}", havendo sala para '
                                       "0,15 s"))
    return prob


def _nome(cur, padrao):
    """Nome do trecho na lista: "n" (do cortar) ou "trechos" (planos de uma montagem que juntou trechos)."""
    if "n" in cur:
        return cur["n"]
    return "+".join(map(str, cur["trechos"])) if "trechos" in cur else padrao


def qa(clipes, cortes, ouvir=None, miolo=True, fps=30000 / 1001):
    """Julga cada emenda (a saída de um trecho, a entrada do seguinte e o áudio da junção) e as pontas soltas (a
    entrada do primeiro e a saída do último). Cada problema tem família (o critério que viu) e gravidade: "fala"
    (palavra comida ou sobra de fala), "sujeira" (respiração, estalo, ruído ou hesitação na ponta do plano),
    "ritmo" e "miolo". Suspeita forte = duas famílias diferentes vendo problema de fala na mesma emenda."""
    cortes = [c for c in cortes if "erro" not in c]
    T = []
    for cur in cortes:
        c = clipes[cur["clipe"]]
        ent, sai = cur["entrada_audio"], cur["saida_audio"]
        ws = _palavras_do_trecho(c, ent, sai, cur.get("primeira"), cur.get("ultima"))
        if not ws:
            T.append({"cur": cur, "vazio": True})
            continue
        e, s = Ponta(c, ws[0], "entrada"), Ponta(c, ws[-1], "saida")
        T.append({"cur": cur, "ws": ws, "e": e, "s": s,
                  "pe": _qa_entrada(e, ent, cur.get("x_entrada", 0.05), c),
                  "ps": _qa_saida(s, sai, cur.get("x_saida", 0.05), c)})
    achados, t_mont = [], 0.0
    for k, t in enumerate(T):
        cur = t["cur"]
        if t.get("vazio"):
            achados.append({"emenda": k + 1, "trechos": [_nome(cur, k + 1)], "nivel": "sujeira na ponta",
                            "problemas": [{"familia": "texto", "gravidade": "sujeira", "o_que": "plano sem nenhuma palavra"}]})
            continue
        c = clipes[cur["clipe"]]
        prob = [("saída", f, g, m) for f, g, m in t["ps"]]
        nxt = T[k + 1] if k + 1 < len(T) and not T[k + 1].get("vazio") else None
        ouviu, y = None, None
        if nxt:
            prob += [("entrada do seguinte", f, g, m) for f, g, m in nxt["pe"]]
            cb, n2 = clipes[nxt["cur"]["clipe"]], nxt["cur"]
            ult, pri = norm(c.palavras[t["ws"][-1]]["word"]), norm(cb.palavras[nxt["ws"][0]]["word"])
            iw = t["ws"][-1]
            prox_bruto = norm(c.palavras[iw + 1]["word"]) if iw + 1 < len(c.palavras) else ""
            if ult == pri and pri:
                prob.append(("junção", "texto", "fala", f'"{pri}" dos dois lados da emenda'))
            elif (prox_bruto == pri and pri in LIGACAO
                  and cur["saida_audio"] + cur.get("x_saida", 0.05) > t["s"].prox + 0.005):
                prob.append(("junção", "texto", "fala", f'"{pri}" abre o trecho seguinte e esta saída entra no "{pri}" '
                                                        "que vem logo depois dela no bruto"))
            ouvida = (cur["saida_audio"] - t["s"].fim_real) + (nxt["e"].ini_real - n2["entrada_audio"])
            ouvida += (cur.get("emenda_seguinte") or {}).get("sala_a_inserir", 0.0)
            if ouvida < P["pausa_min"]:
                prob.append(("junção", "pausa", "ritmo", f"pausa ouvida de {int(ouvida * 1000)} ms: emenda atropelada "
                                                         "(completar com som de sala)"))
            elif ouvida > 0.6:
                prob.append(("junção", "pausa", "ritmo", f"pausa ouvida de {int(ouvida * 1000)} ms"))
            x = min(cur.get("x_saida", 0.05), n2.get("x_entrada", 0.05))
            if x < 1 / fps - 1e-6:
                prob.append(("junção", "cruzamento", "ritmo", f"cruzamento de {int(2 * x * 1000)} ms, menos de 2 quadros "
                                                              "(junção quase seca: ouvir se estala)"))
            # segunda opinião, sem Whisper: a emenda montada (com o cruzamento) alinhada de novo, letra a letra; a
            # confiança de cada palavra ali é comparada com a dela no bruto contínuo
            y, meio = _juncao(c, cur["saida_audio"], cur.get("x_saida", 0.05), cb, n2["entrada_audio"],
                              n2.get("x_entrada", 0.05))
            ouviu = alinhar.ouvir(y)
            lado_a = c.palavras[max(0, iw - 1):iw + 1]
            lado_b = cb.palavras[nxt["ws"][0]:nxt["ws"][0] + 2]
            ref = [t["s"].A.span(i) for i in range(max(0, iw - 1), iw + 1)]
            ref += [nxt["e"].A.span(i) for i in range(nxt["ws"][0], nxt["ws"][0] + 2)]
            for w, a, r0 in zip(lado_a + lado_b, alinhar.alinhar(y, 0.0, lado_a + lado_b), ref):
                # palavra com buraco no áudio emendado é alinhamento esticado, não prova de palavra comida
                if (a and r0 and not a["buraco"] and a["conf"] < 0.3 and r0["conf"] - a["conf"] > 0.4
                        and abs(a["fim"] - meio) < 0.5):
                    prob.append(("junção", "áudio emendado", "fala",
                                 f'"{w["word"].strip()}" some na emenda (conf {a["conf"]} contra {r0["conf"]} no bruto)'))
        if k == 0:
            prob += [("entrada", f, g, m) for f, g, m in t["pe"]]
        fam = {f for _, f, g, _ in prob if g == "fala"}
        nivel = ("SUSPEITA FORTE" if len(fam) >= 2 else "conferir" if fam
                 else "sujeira na ponta" if any(g == "sujeira" for _, _, g, _ in prob) else "limpa")
        if ouvir and y is not None and nivel != "limpa":
            import soundfile as sf
            os.makedirs(ouvir, exist_ok=True)
            sf.write(os.path.join(ouvir, f"emenda_{k + 1:03d}_{cur.get('n', k + 1)}.wav"), y, sinais.TAXA)
        mi = []
        if miolo:
            for it in varrer(c, t["ws"][0], t["ws"][-1]):
                a = it.get("de", it.get("saida", 0))
                if not cur["entrada_audio"] < a < cur["saida_audio"]:
                    continue
                if it["acao"] == "cortar":
                    mi.append(f'{it["tipo"]} entre "{it["entre"][0]}" e "{it["entre"][1]}": cortar {fmt(it["saida"])} '
                              f'a {fmt(it["entrada"])}')
                elif it["acao"] == "atenuar":
                    mi.append(f'{it["tipo"]} de {fmt(it["de"])} a {fmt(it["ate"])}: atenuar')
                else:
                    mi.append(f'{it["tipo"]} de {fmt(it["de"])} a {fmt(it["ate"])}: conferir')
        e2 = nxt["e"] if nxt else None
        achados.append({"emenda": k + 1, "trechos": [_nome(cur, k + 1)] + ([_nome(nxt["cur"], k + 2)] if nxt else []),
                        "na_fala_montada": round(t_mont + cur["saida_audio"] - cur["entrada_audio"], 2),
                        "saida_audio": cur["saida_audio"], "entrada_seguinte": nxt["cur"]["entrada_audio"] if nxt else None,
                        "nivel": nivel, "familias_fala": sorted(fam),
                        "problemas": [{"onde": o, "familia": f, "gravidade": g, "o_que": m} for o, f, g, m in prob],
                        "miolo_do_trecho": mi, "ouvido_na_emenda": ouviu,
                        "sugestao": {"saida_audio": round(t["s"].ponto, 4), "x_saida": t["s"].xc,
                                     "confianca_saida": t["s"].nivel,
                                     "entrada_seguinte": round(e2.ponto, 4) if e2 else None,
                                     "x_entrada_seguinte": e2.xc if e2 else None,
                                     "confianca_entrada": e2.nivel if e2 else None}})
        t_mont += cur["saida_audio"] - cur["entrada_audio"]
        resumo = "; ".join(m for _, _, g, m in prob if g in ("fala", "sujeira"))
        print(f'{k + 1:>4} {nivel:16s} {resumo[:220]}', file=sys.stderr)
    return achados


# ---------------------------------------------------------------- ver


def ver(clipe, a, b):
    A = Analise(clipe, a - 0.6, b + 0.6)
    J, p = A.J, clipe.piso
    letras = {}
    for i, s in A.al.items():
        if s:
            for ch, t0, _ in s["letras"]:
                letras.setdefault(J.i(t0), []).append(ch)
    print(f"dB acima do piso de cada banda (piso total {p['tot']:.1f} dB; voz {clipe.voz - p['tot']:.1f} acima)")
    print("   tempo  total  grave  médio  agudo voz  VAD  fluxo som letra")
    for k in range(J.i(a), J.i(b)):
        print(f"{J.t[k]:8.3f} {J.tot[k] - p['tot']:6.1f} {J.gra[k] - p['gra']:6.1f} {J.med[k] - p['med']:6.1f} "
              f"{J.agu[k] - p['agu']:6.1f}  {'v' if J.vozeado[k] else '.'}  {J.vad[k]:4.2f} {J.fluxo[k]:5.2f}  "
              f"{'#' if J.som[k] else ' '}  {''.join(letras.get(k, []))}")
    print("eventos:", ", ".join(f"{fmt(x)} a {fmt(y)} ({A.tipo(x, y)})" for x, y in A.ev if y > a and x < b))
    print("palavras alinhadas:", ", ".join(f"{A.nome(i)} {fmt(s['ini'])} a {fmt(s['fim'])} ({s['conf']})"
                                           for i, s in sorted(A.al.items()) if s and s["fim"] > a and s["ini"] < b))


# ---------------------------------------------------------------- linha de comando


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome in ("cortar", "qa"):
        s = sub.add_parser(nome)
        s.add_argument("--audio", action="append", required=True, help="CLIPE=arquivo (repita por clipe)")
        s.add_argument("--palavras", action="append", required=True, help="CLIPE=transcrição.json (Whisper)")
        s.add_argument("lista", help="trechos.json (cortar) ou cortes.json (qa)")
        s.add_argument("-o", "--saida")
    for nome in ("cortar", "qa"):
        sub.choices[nome].add_argument("--fps", type=float, required=True,
                                       help="fps do bruto principal (ex.: 29.97); obrigatório porque a casa não troca o fps")
        sub.choices[nome].add_argument("--canal", type=int, help="canal do áudio a analisar (1, 2…); sem ele, a média")
    sub.choices["cortar"].add_argument("--limpar-dentro", action="store_true",
                                       help="corta hesitação, fragmento e pausa longa no miolo dos trechos")
    sub.choices["qa"].add_argument("--ouvir", help="pasta onde gravar o áudio de cada emenda suspeita")
    sub.choices["qa"].add_argument("--sem-miolo", action="store_true", help="só as pontas, sem varrer o miolo")
    s = sub.add_parser("ver")
    s.add_argument("--audio", required=True)
    s.add_argument("--palavras", required=True)
    s.add_argument("inicio", type=float)
    s.add_argument("fim", type=float)
    a = ap.parse_args()
    if a.cmd == "ver":
        ver(sinais.Clipe("x", a.audio, a.palavras), a.inicio, a.fim)
        return
    au = dict(x.split("=", 1) for x in a.audio)
    pa = dict(x.split("=", 1) for x in a.palavras)
    lista = json.load(open(a.lista, encoding="utf-8"))
    clipes = {n: sinais.Clipe(n, au[n], pa.get(n), a.canal) for n in sorted({t["clipe"] for t in lista})}
    if a.cmd == "cortar":
        r = cortar(clipes, lista, a.fps, a.limpar_dentro)
    else:
        r = qa(clipes, lista, a.ouvir, not a.sem_miolo, a.fps)
        cont = {n: sum(x["nivel"] == n for x in r) for n in ("SUSPEITA FORTE", "conferir", "sujeira na ponta", "limpa")}
        print(f"{len(r)} emendas: " + ", ".join(f"{v} {k}" for k, v in cont.items()), file=sys.stderr)
    txt = json.dumps(r, ensure_ascii=False, indent=1)
    if a.saida:
        open(a.saida, "w", encoding="utf-8").write(txt + "\n")
    else:
        print(txt)


if __name__ == "__main__":
    main()
