"""Alinhamento forçado letra a letra (wav2vec2 CTC em português) num pedaço curto de áudio.

O Whisper diz quais palavras foram ditas, mas erra o tempo delas por dezenas a centenas de ms. Aqui o texto já é
conhecido e o modelo acústico só decide onde cada letra cai, em quadros de 20 ms (Viterbi de CTC em numpy, sem
depender do `forced_align` do torchaudio, que está sendo descontinuado). É o mesmo princípio do WhisperX, que usa
este mesmo modelo para o português.

Modelo padrão: jonatasgrosman/wav2vec2-large-xlsr-53-portuguese (1,2 GB, baixa uma vez para o cache do Hugging Face).
Troca pela variável CORTES_FALA_MODELO. Roda em CPU; usa GPU (CUDA ou MPS) se houver.
"""
import functools
import os
import re
import unicodedata

import numpy as np

MODELO = os.environ.get("CORTES_FALA_MODELO", "jonatasgrosman/wav2vec2-large-xlsr-53-portuguese")
QUADRO = 0.02


@functools.lru_cache(maxsize=1)
def _modelo():
    import torch
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
    proc = Wav2Vec2Processor.from_pretrained(MODELO)
    mod = Wav2Vec2ForCTC.from_pretrained(MODELO).eval()
    dev = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    return proc, mod.to(dev), dev


def _numero(n):
    try:
        from num2words import num2words
        return num2words(int(n), lang="pt_BR")
    except Exception:
        return ""


def normalizar(palavra, vocab):
    """Letras que o modelo conhece (minúsculas, com acento). Número vira extenso se o num2words estiver instalado
    ("2.000" dois mil, "1,5" um vírgula cinco, "100%" cem por cento, "R$ 30" trinta reais, "8h" oito horas)."""
    w = palavra.lower().strip()
    w = re.sub(r"r\$\s*(\d[\d.,]*)", r"\1 reais", w)
    w = re.sub(r"(\d)\.(?=\d{3}\b)", r"\1", w)
    w = re.sub(r"(\d),(\d)", r"\1 vírgula \2", w)
    w = w.replace("%", " por cento")
    w = re.sub(r"(\d)h\b", r"\1 horas", w)
    w = re.sub(r"\d+", lambda m: " " + _numero(m.group()) + " ", w)
    w = unicodedata.normalize("NFC", w)
    return "".join(ch for ch in w if ch in vocab and ch not in "|-'")


def emissoes(x, taxa=16000):
    """Log-probabilidades por quadro de 20 ms (T × V)."""
    import torch
    proc, mod, dev = _modelo()
    ent = proc(x, sampling_rate=taxa, return_tensors="pt").input_values.to(dev)
    with torch.no_grad():
        lg = mod(ent).logits[0]
    return torch.log_softmax(lg.float(), dim=-1).cpu().numpy()


def vocab():
    return _modelo()[0].tokenizer.get_vocab()


def _viterbi(em, tokens, branco=0):
    """Caminho CTC mais provável para a sequência `tokens`. Devolve, para cada quadro, o índice do token (ou -1 se
    branco) e o log-prob do caminho."""
    T, L = em.shape[0], len(tokens)
    S = 2 * L + 1
    rotulo = np.full(S, branco)
    rotulo[1::2] = tokens
    NEG = -1e18
    dp = np.full((T, S), NEG)
    de = np.zeros((T, S), dtype=np.int8)
    dp[0, 0] = em[0, branco]
    if S > 1:
        dp[0, 1] = em[0, rotulo[1]]
    pode_pular = np.zeros(S, bool)
    pode_pular[3::2] = np.array(tokens[1:]) != np.array(tokens[:-1]) if L > 1 else []
    for t in range(1, T):
        a = dp[t - 1]
        b = np.r_[NEG, a[:-1]]
        c = np.where(pode_pular, np.r_[NEG, NEG, a[:-2]], NEG)
        m = np.stack([a, b, c])
        arg = m.argmax(0)
        dp[t] = m[arg, np.arange(S)] + em[t, rotulo]
        de[t] = arg
    fim = S - 1 if S == 1 or dp[-1, S - 1] >= dp[-1, S - 2] else S - 2
    estados = np.empty(T, dtype=np.int64)
    s = fim
    for t in range(T - 1, -1, -1):
        estados[t] = s
        s -= int(de[t, s])
    tok = np.where(estados % 2 == 1, (estados - 1) // 2, -1)
    return tok, float(dp[-1, fim])


def alinhar(x, t0, palavras):
    """Alinha `palavras` (dicts com "word") ao áudio x (16 kHz) que começa em t0. Devolve uma lista paralela com
    {"ini", "fim", "letras": [(letra, ini, fim)], "conf"} ou None para palavra sem letras alinháveis. `conf` é a
    probabilidade média das letras no caminho (0 a 1): baixa quer dizer que o modelo não achou aquela palavra ali."""
    voc = vocab()
    em = emissoes(x)
    textos = [normalizar(w["word"], voc) for w in palavras]
    # "|" entre as palavras, como no WhisperX: o modelo aprendeu a fronteira de palavra e para de esticar uma
    # palavra por cima da pausa (ou de uma hesitação não transcrita) até a seguinte
    tokens, dono = [], []
    for i, tx in enumerate(textos):
        if tx and tokens and "|" in voc:
            tokens.append(voc["|"])
            dono.append(-1)
        for ch in tx:
            tokens.append(voc[ch])
            dono.append(i)
    if not tokens or len(tokens) > em.shape[0]:
        return [None] * len(palavras)
    tok, _ = _viterbi(em, tokens, branco=voc.get("<pad>", 0))
    letras = {}
    for q, j in enumerate(tok):
        if j >= 0:
            letras.setdefault(j, []).append(q)
    saida = []
    for i, tx in enumerate(textos):
        js = [j for j in range(len(tokens)) if dono[j] == i]
        if not js:
            saida.append(None)
            continue
        ls = [(tx[n], t0 + letras[j][0] * QUADRO, t0 + (letras[j][-1] + 1) * QUADRO) for n, j in enumerate(js)]
        ps = [float(np.exp(em[q, tokens[j]])) for j in js for q in letras[j]]
        conf = round(float(np.mean(ps)), 3)
        # buraco de mais de 0,15 s entre duas letras da mesma palavra: o caminho atravessou uma pausa ou uma
        # hesitação que não está no texto ("né" com o "é" posto no meio de um "ééé"); não serve de referência
        gaps = [n for n in range(len(ls) - 1) if ls[n + 1][1] - ls[n][2] > 0.15]
        buraco = bool(gaps)
        # com buraco, as letras de antes do primeiro buraco (para a saída) e as de depois do último (para a entrada)
        # ainda são as mais confiáveis
        saida.append({"ini": ls[0][1], "fim": ls[-1][2], "letras": ls, "conf": min(conf, 0.2) if buraco else conf,
                      "buraco": buraco, "fim_seguro": ls[gaps[0]][2] if gaps else ls[-1][2],
                      "ini_seguro": ls[gaps[-1] + 1][1] if gaps else ls[0][1]})
    return saida


def ouvir(x):
    """Transcrição gulosa letra a letra (sem modelo de língua): não inventa frase plausível como o Whisper, só diz
    as letras que o som tem. Serve de segunda opinião no QA."""
    voc = vocab()
    inv = {v: k for k, v in voc.items()}
    em = emissoes(x)
    ids = em.argmax(1)
    txt, ant = [], -1
    for i in ids:
        if i != ant and i != voc.get("<pad>", 0):
            txt.append(inv.get(int(i), ""))
        ant = i
    return "".join(txt).replace("|", " ").strip()
