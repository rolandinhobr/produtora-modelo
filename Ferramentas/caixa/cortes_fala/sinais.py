"""Medidas acústicas para achar onde a voz começa e acaba de verdade.

Tudo em quadros de 5 ms (janela de 20 ms), em 16 kHz mono:
- energia por banda (dB): total 60–7800 Hz, grave 60–400, média 400–2500, aguda 3000–7800. A banda aguda é a que
  enxerga as fricativas ("s", "f", "x" e o [tʃ] do "-te" falado "tchi"), que têm pouca energia total e parecem vale;
- piso de ruído de cada banda (percentil 10 do clipe inteiro) e nível da voz (percentil 90 da energia total);
- sonoridade (vozeamento) e F0 pelo Praat (parselmouth), e harmonicidade (HNR): respiração é ruído sem harmônicos;
- probabilidade de fala do Silero VAD (quadros de 32 ms, interpolada);
- fluxo espectral (quanto o espectro muda de um quadro para o outro): marca a troca de som na fala corrida.

"Som" num quadro = qualquer um destes: energia total 10 dB acima do piso, banda aguda 12 dB acima do piso dela, ou
quadro vozeado 6 dB acima do piso. É de propósito mais sensível que o ouvido: o fim de uma palavra que morre devagar
continua sendo som até cair no ruído da sala.
"""
import functools
import json
import math

import numpy as np

TAXA = 16000
HOP = 0.005
JAN = 0.020
BANDAS = {"tot": (60, 7800), "gra": (60, 400), "med": (400, 2500), "agu": (3000, 7800)}
LIM_TOT, LIM_AGU, LIM_VOZ = 10.0, 12.0, 6.0


def carregar_audio(caminho, canal=None):
    """Áudio mono em 16 kHz, float32. Aceita WAV/FLAC/OGG (soundfile) em qualquer taxa. `canal` (1, 2…) escolhe um
    canal; sem ele, a média dos canais. Analise o mesmo som que vai para a montagem (no bruto de câmera, só o canal
    do microfone de lapela)."""
    import soundfile as sf
    x, taxa = sf.read(caminho, dtype="float32", always_2d=True)
    x = x[:, canal - 1] if canal else x.mean(axis=1)
    if taxa != TAXA:
        from scipy.signal import resample_poly
        g = math.gcd(int(taxa), TAXA)
        x = resample_poly(x, TAXA // g, int(taxa) // g).astype(np.float32)
    return x


def palavras_whisper(caminho):
    """Lista de palavras {word, start, end} de um JSON do Whisper (segmentos com words) ou de uma lista pronta."""
    d = json.load(open(caminho, encoding="utf-8"))
    if isinstance(d, list):
        return [w for w in d if "start" in w]
    return [w for s in d["segments"] for w in s.get("words", []) if "start" in w]


def _bandas(x):
    n, h = int(JAN * TAXA), int(HOP * TAXA)
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    q = (len(x) - n) // h + 1
    win = np.hanning(n).astype(np.float32)
    f = np.fft.rfftfreq(512, 1 / TAXA)
    mascaras = {k: (f >= a) & (f < z) for k, (a, z) in BANDAS.items()}
    saida = {k: np.empty(q, np.float32) for k in BANDAS}
    passo = 20000
    for i in range(0, q, passo):
        idx = np.arange(i, min(q, i + passo))[:, None] * h + np.arange(n)[None, :]
        S = np.abs(np.fft.rfft(x[idx] * win, 512)) ** 2
        for k, m in mascaras.items():
            saida[k][i:i + len(idx)] = 10 * np.log10(S[:, m].sum(1) + 1e-12)
    return saida


class Clipe:
    """Um áudio de fala inteiro: medidas por banda do clipe todo (baratas) e o resto por trecho, sob demanda."""

    def __init__(self, nome, caminho_audio, caminho_palavras=None, canal=None):
        self.nome = nome
        self.x = carregar_audio(caminho_audio, canal)
        self.dur = len(self.x) / TAXA
        # centro do quadro k = k*HOP + JAN/2
        self.b = _bandas(self.x)
        self.piso = {k: float(np.percentile(v, 10)) for k, v in self.b.items()}
        self.voz = float(np.percentile(self.b["tot"], 90))
        self.palavras = palavras_whisper(caminho_palavras) if caminho_palavras else []

    def sala_perto(self, t, dur, raio=30.0):
        """Um pedaço de som de sala (sem voz, sem respiração, sem estalo) de `dur` s, o mais perto de t: para
        completar uma pausa curta na emenda. (início, fim) ou None."""
        p = self.piso
        quieto = (self.b["tot"] < p["tot"] + 4) & (self.b["agu"] < p["agu"] + 6)
        precisa = int((dur + 0.1) / HOP)
        k0, k1 = max(0, self.k(t - raio)), min(len(quieto), self.k(t + raio))
        melhor, ini = None, None
        for k in range(k0, k1 + 1):
            q = k < k1 and quieto[k]
            if q and ini is None:
                ini = k
            if not q and ini is not None:
                if k - ini >= precisa:
                    meio = self.t((ini + k) // 2)
                    if melhor is None or abs(meio - t) < abs(melhor[2] - t):
                        melhor = (ini, k, meio)
                ini = None
        if melhor is None:
            return None
        a = self.t(melhor[0]) + 0.05
        return round(a, 3), round(a + dur, 3)

    def k(self, t):
        return int(round((t - JAN / 2) / HOP))

    def t(self, k):
        return k * HOP + JAN / 2

    def janela(self, t0, t1):
        return Janela(self, max(0.0, t0), min(self.dur, t1))


@functools.lru_cache(maxsize=1)
def _silero():
    from silero_vad import load_silero_vad
    return load_silero_vad()


class Janela:
    """Medidas de um pedaço do clipe, quadro a quadro (5 ms)."""

    def __init__(self, clipe, t0, t1):
        self.c = clipe
        n = len(clipe.b["tot"])
        self.k0 = int(np.clip(clipe.k(t0), 0, n - 1))
        self.k1 = int(np.clip(clipe.k(t1), self.k0 + 1, n))
        self.t = np.array([clipe.t(k) for k in range(self.k0, self.k1)])
        for nome, v in clipe.b.items():
            setattr(self, nome, v[self.k0:self.k1].astype(np.float64))
        self.vozeado, self.f0, self.hnr = self._praat(t0, t1)
        self.vad = self._vad(t0, t1)
        self.fluxo = self._fluxo(t0, t1)
        p = clipe.piso
        self.som = ((self.tot > p["tot"] + LIM_TOT) | (self.agu > p["agu"] + LIM_AGU)
                    | (self.vozeado & (self.tot > p["tot"] + LIM_VOZ)))
        self.som = _limpar(self.som, 3)
        # chiado: energia aguda muito acima da média, o retrato de "s", "x", "ch" e do [tʃ] de "-te". A respiração
        # também tem agudo, mas espalhado pelo espectro (a média fica no nível do agudo ou acima).
        self.chiado = (self.agu > p["agu"] + LIM_AGU) & (self.agu - self.med > 3.0)
        # quieto: silêncio relativo, como o fechamento de uma oclusiva ("k" de "com") numa sala com reverberação, que
        # fica acima do piso do clipe mas 25 dB abaixo da voz em volta. Sem vozeamento, sem chiado e sem ataque
        # (o estouro da oclusiva tem fluxo espectral alto).
        nivel = float(np.percentile(self.tot, 95))
        fl = self.fluxo
        mad = float(np.median(np.abs(fl - np.median(fl)))) * 1.4826
        self.quieto = (~self.vozeado) & (~self.chiado) & (self.tot < nivel - 25) & (fl < np.median(fl) + 2.5 * mad)

    def _praat(self, t0, t1):
        import parselmouth
        a, z = int(max(0, t0 - 0.1) * TAXA), int(min(self.c.dur, t1 + 0.1) * TAXA)
        snd = parselmouth.Sound(self.c.x[a:z].astype(np.float64), sampling_frequency=TAXA, start_time=a / TAXA)
        pitch = snd.to_pitch_ac(time_step=HOP, pitch_floor=60, pitch_ceiling=500, voicing_threshold=0.45)
        f0 = np.array([pitch.get_value_at_time(t) or np.nan for t in self.t], dtype=np.float64)
        harm = snd.to_harmonicity_cc(time_step=HOP, minimum_pitch=60)
        hnr = np.array([harm.get_value(t) or -200.0 for t in self.t], dtype=np.float64)
        f0 = np.where(np.isfinite(f0), f0, np.nan)
        return np.isfinite(f0), f0, hnr

    def _vad(self, t0, t1):
        import torch
        m = _silero()
        m.reset_states()
        a = int(max(0, t0 - 1.0) * TAXA)
        z = int(min(self.c.dur, t1 + 0.1) * TAXA)
        x = torch.from_numpy(self.c.x[a:z].copy())
        probs, ts = [], []
        with torch.no_grad():
            for i in range(0, len(x) - 512 + 1, 512):
                probs.append(float(m(x[i:i + 512], TAXA)))
                ts.append((a + i + 256) / TAXA)
        if not probs:
            return np.zeros(len(self.t))
        return np.interp(self.t, ts, probs)

    def _fluxo(self, t0, t1):
        n, h = int(JAN * TAXA), int(HOP * TAXA)
        idx = np.arange(self.k0, self.k1)[:, None] * h + np.arange(n)[None, :]
        idx = np.clip(idx, 0, len(self.c.x) - 1)
        S = np.log(np.abs(np.fft.rfft(self.c.x[idx] * np.hanning(n), 512))[:, 4:240] + 1e-6)
        d = np.r_[0, np.sqrt((np.diff(S, axis=0).clip(min=0) ** 2).mean(1))]
        return d

    def i(self, t):
        return int(np.clip(round((t - self.t[0]) / HOP), 0, len(self.t) - 1))

    def eventos(self):
        """Trechos contínuos de som: lista de (início, fim) em segundos."""
        ev, ini = [], None
        for j, s in enumerate(self.som):
            if s and ini is None:
                ini = j
            if not s and ini is not None:
                ev.append((self.t[ini] - HOP / 2, self.t[j - 1] + HOP / 2))
                ini = None
        if ini is not None:
            ev.append((self.t[ini] - HOP / 2, self.t[-1] + HOP / 2))
        return ev

    def resumo(self, a, b):
        """Como é o som entre a e b: duração, fração vozeada, HNR, pico, fração aguda, VAD médio."""
        i, j = self.i(a), max(self.i(b), self.i(a) + 1)
        p = self.c.piso
        sl = slice(i, j)
        f0 = self.f0[sl][np.isfinite(self.f0[sl])]
        return {"dur": round(b - a, 3),
                "f0_var_st": float(np.std(12 * np.log2(f0 / np.median(f0)))) if len(f0) > 3 else None,
                "vozeado": float(np.mean(self.vozeado[sl])),
                "hnr": float(np.median(self.hnr[sl])),
                "pico_db": float(np.max(self.tot[sl]) - p["tot"]),
                "pico_rel_voz": float(np.max(self.tot[sl]) - self.c.voz),
                "agudo": float(np.mean(self.agu[sl] > p["agu"] + LIM_AGU)),
                "chiado": float(np.mean(self.chiado[sl])),
                "vad": float(np.mean(self.vad[sl]))}

    def vao_relativo(self, a, b, minimo=0.025):
        """Maior trecho quieto (ver acima) entre a e b, com pelo menos `minimo` s: (início, fim) ou None."""
        i, j = self.i(a), self.i(b)
        melhor, ini = None, None
        for k in range(i, j + 2):
            q = k <= j and self.quieto[k]
            if q and ini is None:
                ini = k
            if not q and ini is not None:
                if (k - ini) * HOP >= minimo and (melhor is None or k - ini > melhor[1] - melhor[0]):
                    melhor = (ini, k)
                ini = None
        if melhor is None:
            return None
        return self.t[melhor[0]] - HOP / 2, self.t[melhor[1] - 1] + HOP / 2

    def fim_chiado(self, a, b):
        """Fim do chiado (consoante surda final) que começa até 30 ms depois de a; sem chiado, devolve a."""
        i, j = self.i(a), self.i(b)
        k = next((k for k in range(i, min(j, i + 6) + 1) if self.chiado[k]), None)
        if k is None:
            return a
        buraco = 0
        while k + 1 <= j and (self.chiado[k + 1] or (buraco < 1 and k + 2 <= j and self.chiado[k + 2])):
            buraco = 0 if self.chiado[k + 1] else buraco + 1
            k += 1
        return self.t[k] + HOP / 2

    def _espectral(self, k):
        """Quadro com cara de fala: energia na banda média ou na aguda (12 dB acima do piso dela) ou vozeado.
        Pancada, boca e ronco de sala ficam só no grave."""
        p = self.c.piso
        return bool(self.med[k] > p["med"] + 12 or self.agu[k] > p["agu"] + 12
                    or (self.vozeado[k] and self.tot[k] > p["tot"] + LIM_VOZ))

    def ini_espectral(self, a, b):
        """Primeiro instante entre a e b em que começam 15 ms seguidos com cara de fala (ou b)."""
        i, j = self.i(a), self.i(b)
        for k in range(i, j - 1):
            if all(self._espectral(q) for q in range(k, k + 3)):
                return self.t[k] - HOP / 2
        return b

    def fim_espectral(self, a, b):
        """Último instante entre a e b em que acabam 15 ms seguidos com cara de fala (ou a)."""
        i, j = self.i(a), self.i(b)
        for k in range(j, i + 1, -1):
            if all(self._espectral(q) for q in range(k - 2, k + 1)):
                return self.t[k] + HOP / 2
        return a

    def _voz(self, k):
        return bool(self.vozeado[k] and self.tot[k] > self.c.piso["tot"] + LIM_VOZ)

    def fim_vozeado(self, t, b):
        """Fim do trecho vozeado que contém t (ou do último antes de t), seguindo para a frente até b e aceitando
        buracos de até 20 ms. None se não houver voz em até 0,3 s antes de t."""
        i, j = self.i(t), self.i(b)
        k = i
        while k > max(0, i - 60) and not self._voz(k):
            k -= 1
        if not self._voz(k):
            return None
        ult, buraco = k, 0
        while k + 1 <= j:
            k += 1
            if self._voz(k):
                ult, buraco = k, 0
            else:
                buraco += 1
                if buraco > 4:
                    break
        return self.t[ult] + HOP / 2

    def ini_vozeado(self, t, a):
        """Começo do trecho vozeado que contém t (ou do primeiro depois de t), seguindo para trás até a."""
        i, j = self.i(a), self.i(t)
        k = j
        while k < min(len(self.t) - 1, j + 60) and not self._voz(k):
            k += 1
        if not self._voz(k):
            return None
        pri, buraco = k, 0
        while k - 1 >= i:
            k -= 1
            if self._voz(k):
                pri, buraco = k, 0
            else:
                buraco += 1
                if buraco > 4:
                    break
        return self.t[pri] - HOP / 2


def _limpar(m, minimo):
    """Fecha buracos e tira ilhas menores que `minimo` quadros."""
    m = m.copy()
    for alvo in (False, True):
        j = 0
        while j < len(m):
            if m[j] == alvo:
                k = j
                while k < len(m) and m[k] == alvo:
                    k += 1
                if k - j < minimo and j > 0 and k < len(m):
                    m[j:k] = not alvo
                j = k
            else:
                j += 1
    return m


def parece_respiracao(r):
    """Ruído sem vozeamento, fraco perto da voz e sem o chiado agudo de "s"/"x" (que é consoante, não respiro)."""
    return r["vozeado"] < 0.3 and r["pico_rel_voz"] < -12 and r["chiado"] < 0.4


def classificar(r, tem_letras):
    """Tipo de um evento sonoro sem palavra: respiração, hesitação ("é…", "ã…", vogal arrastada), estalo (lábio,
    língua, clique) ou fragmento (começo de palavra abandonado, "s-"). Com letras alinhadas, é fala."""
    if tem_letras:
        return "fala"
    if r["dur"] <= 0.035:
        return "estalo"
    if r["vozeado"] >= 0.5 and r["dur"] >= 0.15:
        return "hesitação"
    if r["dur"] >= 0.10 and parece_respiracao(r):
        return "respiração"
    return "fragmento"
