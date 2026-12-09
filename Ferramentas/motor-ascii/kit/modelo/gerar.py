#!/usr/bin/env python3
# Molde de gerar.py de um episódio: duas cenas com tudo do formato. Mude o mundo, a voz e os textos; a cena não leva palavra escrita à mão.
#   gerar.py <trabalho do episódio> [pt|en]        grava <trabalho>/cenas_<lingua>/*.json, montagem.json e extras.json
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from formato import *
from mundos import *
trab = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__)); lingua = sys.argv[2] if len(sys.argv) > 2 else "pt"
ep = Episodio(trab, lingua, tema="andes", semente=1532); T = ep.t
E_ = [{"esq": pag(11, mao(*T("lapis"), tam=76), topo=500), "dir": pag(12, txt(T("pagina_fato")), txt(T("pagina_frase")), topo=520)},
      {"esq": pag(13, topo=500), "dir": pag(14, mao(*T("lapis_fim"), tam=76), topo=520)}]
extra, mun = cajamarca()
P, dur = 4.5, 26.0
t_sai = tau(dur, P) - SAI["fim"]
batalha = {"centro": [0, 2], "dir": [0, 1], "gap": 14, "espaco": 0.9, "escala": 1.35, "inicio": 0, "limpo": [34, 26], "A": dict(ESPANHOIS, fileiras=2, colunas=24, melee=0, avancoFuzil=0), "B": dict(INCAS, fileiras=10, colunas=40, melee=0, avancoFuzil=0)}
nome = "01_praca"; ep.janela_e_se(nome, P, dur)
c = ep.cena(POENTE, dur, filtro={"palavra": {"classe": 9, "classe2": 8, "texto": T("palavra_cidade").upper(), "forca": 0.85}}, mundo={**ANDES, **mun},
    ceuMolhaCurva=ceu_e_se(t_sai), batalha=batalha, inscricoes=lados(batalha, (T("lado_a"), T("lado_b")), 3) + [placar(T("numero"), T("numero_b"), [30, 40], 24, 6, T("placar_sub"), e_se=True)],
    camera=cam(K(0, [0, 0], 120, 14, 28), K(8, [0, 2], 60, 10, 20), K(tau(dur, P) + 1, [0, 10], 70, -10, 22)),
    livro=L_livro(P, E_), abertura=palavra_mundo(P, 0, T("palavra_entra"), T("pagina_frase"), {"espalhoIndice": 1, "lado": "dir", "palavra": T("palavra_sai"), "fraseTexto": T("frase_sai")}), **extra)
T("etiqueta")   # vai para kit/etiqueta.mjs, na montagem
ep.gravar(nome, c, [])
ep.fechar()
