"""Linha do tempo -> plano. Aqui se resolve tudo o que o motor da GPU precisa saber, quadro a quadro: que fonte entra,
de que retângulo para que retângulo, com que cor (LUT assada ou matriz) e com que opacidade. Toda escolha vem da
linha do tempo; o que falta e muda a imagem de forma visível vira pendência (o motor para e pede). O formato está em
FORMATO.md.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import math
import re
import subprocess
from fractions import Fraction
from pathlib import Path

import cor as C
from bruto import Bruto
from comum import VERSAO, DecisaoPendente, MotorErro, local

CODECS = {"h264": ("mp4", 8, "420"), "hevc": ("mp4", 8, "420"), "hevc10": ("mp4", 10, "420"),
          "prores422": ("mov", 10, "422"), "prores422hq": ("mov", 10, "422"), "prores4444": ("mov", 16, "444")}
ESCALAS_GPU = {"lanczos", "bilinear", "vizinho"}
FPS_MODOS = {"repetir", "misturar", "interpolar"}
LAYOUTS = {1: "mono", 2: "stereo", 6: "5.1", 8: "7.1"}


def fps_de(v) -> Fraction:
    try:
        f = Fraction(str(v))
    except (ValueError, ZeroDivisionError):
        raise MotorErro(f"fps inválido: {v}")
    if f <= 0:
        raise MotorErro(f"fps inválido: {v}")
    return f


def bitrate_de(v) -> int:
    t = str(v).strip().upper()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([KMG]?)", t)
    if not m:
        raise MotorErro(f"bitrate inválido: {v}")
    return int(float(m.group(1)) * {"": 1, "K": 1e3, "M": 1e6, "G": 1e9}[m.group(2)])


def arred(x: float) -> int:
    return int(math.floor(x + 0.5))


class Plano:
    def __init__(self, arq_linha: str, maquina: str = "mac", sonda=None):
        self.sonda = sonda
        self.arq = Path(arq_linha).expanduser().resolve()
        self.base = self.arq.parent
        try:
            self.L = json.loads(self.arq.read_text())
        except json.JSONDecodeError as e:
            raise MotorErro(f"linha do tempo não é JSON válido: {e}")
        self.maquina = maquina
        self.dec = self.L.get("decisoes") or {}
        self.pend: list[dict] = []
        self.avisos: list[str] = []
        self.notas: list[str] = []         # o que o motor fez na entrega (formato, padrões técnicos)
        self.brutos: dict[str, Bruto] = {}
        self.fontes: dict[str, dict] = {}
        self.luts: dict[str, dict] = {}
        self.itens: list[dict] = []
        self._entrega()
        self._apelidos()

    # ---------------------------------------------------------------- entrega
    def _entrega(self):
        e = self.L.get("entrega") or {}
        falta = [k for k in ("arquivo", "largura", "altura", "fps", "codec") if k not in e]
        if falta:
            raise MotorErro(f"entrega sem {', '.join(falta)} (o formato de entrega vem da linha do tempo; ver FORMATO.md)")
        self.W, self.H = int(e["largura"]), int(e["altura"])
        self.fps = fps_de(e["fps"])
        self.codec = e["codec"]
        if self.codec not in CODECS:
            raise MotorErro(f"codec {self.codec} sem suporte: {', '.join(CODECS)}")
        cont, bits, sub = CODECS[self.codec]
        self.cont, self.bits_saida, self.sub_saida = cont, bits, sub
        if (sub in ("420", "422") and self.W % 2) or (sub == "420" and self.H % 2):
            raise MotorErro(f"{self.W}×{self.H}: em {sub} a largura (e a altura no 4:2:0) tem de ser par")
        self.saida = Path(self.caminho(e["arquivo"]))
        suf = self.saida.suffix.lower()
        if cont == "mov" and suf != ".mov" or cont == "mp4" and suf not in (".mp4", ".mov", ".m4v"):
            raise MotorErro(f"{self.codec} sai em .{cont}: troque a extensão de {self.saida.name}")
        self.cor_saida = e.get("cor") or "rec709"
        if self.cor_saida not in C.SAIDAS:
            raise MotorErro(f"cor de entrega {self.cor_saida} sem suporte: {', '.join(C.SAIDAS)}")
        if "cor" not in e:
            self.notas.append("espaço de cor de entrega não informado: Rec.709 SDR (o padrão de entrega)")
        if self.cor_saida != "rec709" and bits < 10:
            raise MotorErro(f"entrega HDR pede 10 bits ou mais: {self.codec} é de 8 bits")
        self.esp_saida = dict(C.SAIDAS[self.cor_saida])
        if "bitrate" in e:
            self.bitrate = bitrate_de(e["bitrate"])
        elif cont == "mp4":
            bpp = 0.20 if self.codec == "h264" else 0.12
            self.bitrate = int(self.W * self.H * float(self.fps) * bpp * (1.25 if bits == 10 else 1))
            self.notas.append(f"bitrate não informado: {self.bitrate / 1e6:.1f} Mb/s ({bpp} bit por pixel; técnico, "
                              f"não estético)")
        else:
            self.bitrate = 0
        a = e.get("audio") or {}
        self.taxa = int(a.get("taxa", 48000))
        self.canais = int(a.get("canais", 2))
        self.codec_audio = a.get("codec") or ("aac" if cont == "mp4" else "pcm")
        self.bitrate_audio = a.get("bitrate", "320k")
        self.loudness = a.get("loudness")
        self.duracao_pedida = e.get("duracao")

    def _apelidos(self):
        self.apelidos = {}
        for k, v in (self.L.get("fontes") or {}).items():
            self.apelidos[k] = v if isinstance(v, dict) else {"arquivo": v}

    def caminho(self, p: str) -> str:
        q = Path(local(p)).expanduser()
        return str(q if q.is_absolute() else (self.base / q).resolve())

    def bruto(self, ref: str) -> Bruto:
        ap = self.apelidos.get(ref)
        arq = self.caminho(ap["arquivo"] if ap else ref)
        etq = (ap or {}).get("etiquetas")
        k = arq + json.dumps(etq, sort_keys=True)
        if k not in self.brutos:
            self.brutos[k] = Bruto(arq, etq)
        return self.brutos[k]

    def pede(self, o_que, onde, por_que, chave, opcoes, exemplo=None):
        self.pend.append({"o_que": o_que, "onde": onde, "por_que": por_que, "chave": chave, "opcoes": opcoes,
                          "exemplo": exemplo})

    # ---------------------------------------------------------------- tempo de um item
    def tempo(self, it: dict, onde: str, b: Bruto | None) -> tuple[float, float, float]:
        """(em, entrada, duração na linha) em segundos."""
        em = float(it.get("em", 0))
        ent = float(it.get("entrada", 0))
        vel = float(it.get("velocidade", 1))
        if vel <= 0:
            raise MotorErro(f"{onde}: velocidade tem de ser positiva")
        if "duracao" in it:
            dur = float(it["duracao"])
        elif "saida" in it:
            dur = (float(it["saida"]) - ent) / vel
        elif b is not None and not b.imagem:
            dur = (b.dur - ent) / vel
        else:
            raise MotorErro(f"{onde}: imagem parada pede duracao")
        if dur <= 0 or em < 0 or ent < 0:
            raise MotorErro(f"{onde}: em, entrada e duração têm de ser positivos")
        if b is not None and not b.imagem and b.dur and ent + dur * vel > b.dur + 0.5 / float(self.fps) + 1e-6:
            raise MotorErro(f"{onde}: o trecho vai até {ent + dur * vel:.3f} s e {Path(b.arq).name} tem {b.dur:.3f} s")
        return em, ent, dur

    # ---------------------------------------------------------------- vídeo
    def video(self):
        faixas = self.L.get("video") or []
        if faixas and isinstance(faixas[0], dict):
            faixas = [faixas]
        for fi, faixa in enumerate(faixas):
            for ii, it in enumerate(faixa):
                self.item_video(it, fi, ii)

    def item_video(self, it: dict, fi: int, ii: int):
        onde = it.get("nome") or f"vídeo faixa {fi + 1}, item {ii + 1}"
        if "fonte" not in it:
            raise MotorErro(f"{onde}: sem fonte")
        b = self.bruto(it["fonte"])
        if not b.v:
            raise MotorErro(f"{onde}: {Path(b.arq).name} não tem vídeo")
        em, ent, dur = self.tempo(it, onde, b)
        vel = float(it.get("velocidade", 1))
        n0, n1 = arred(em * float(self.fps)), arred((em + dur) * float(self.fps))
        if n1 <= n0:
            return
        nq = n1 - n0
        reserva: list[str] = []
        filtros_ff: list[str] = []
        # ---- entrelaçamento
        fps_src = b.fps
        if b.entrelacado:
            d = it.get("desentrelacar") or self.dec.get("desentrelacar")
            if not d:
                self.pede("desentrelaçar", onde, f"{Path(b.arq).name} é entrelaçado ({b.ordem_campos}); o método e a "
                          "cadência (um quadro por quadro ou um por campo) mudam o movimento",
                          "decisoes.desentrelacar (ou no item)", "{\"filtro\": \"bwdif\" | \"yadif\", \"modo\": \"quadro\" | \"campo\"}",
                          '"desentrelacar": {"filtro": "bwdif", "modo": "campo"}')
            else:
                d = d if isinstance(d, dict) else {"filtro": d}
                fl, modo = d.get("filtro", "bwdif"), d.get("modo", "quadro")
                if fl not in ("bwdif", "yadif"):
                    raise MotorErro(f"{onde}: desentrelaçador {fl} sem suporte (bwdif, yadif)")
                filtros_ff.append(f"{fl}=mode={'send_field' if modo == 'campo' else 'send_frame'}:parity=auto:deint=all")
                reserva.append("desentrelaçar no ffmpeg")
                if modo == "campo":
                    fps_src = fps_src * 2
                b.fez.append(f"desentrelaçado com {fl}, um quadro por {modo} (decisão da linha)")
        # ---- cadência
        modo_fps = None
        if not b.imagem:
            razao = self.fps / fps_src if fps_src else Fraction(1)
            igual = abs(float(razao) - 1) < 0.001
            pedido = it.get("fps_conversao") or self.dec.get("fps")
            if pedido and (pedido if isinstance(pedido, str) else "ffmpeg") not in FPS_MODOS | {"ffmpeg"}:
                raise MotorErro(f"{onde}: fps_conversao {pedido} (repetir, misturar, interpolar ou {{\"ffmpeg\": ...}})")
            if b.vfr:
                modo_fps = pedido or "repetir"
                b.avisos.append("quadro variável: cada quadro de saída mostra o quadro da fonte que estava na tela "
                                "naquele instante" + ("" if pedido else " (padrão mais fiel)"))
            elif igual and vel == 1:
                modo_fps = "igual"
            else:
                inteiro = razao.denominator == 1 or (1 / razao).denominator == 1
                if pedido:
                    modo_fps = pedido
                elif vel != 1:
                    modo_fps = "repetir"
                    b.avisos.append(f"velocidade {vel:g}: quadros repetidos ou pulados (sem mistura; peça fps_conversao)")
                elif inteiro:
                    modo_fps = "repetir"
                    b.avisos.append(f"{float(fps_src):.3f} → {float(self.fps):.3f} q/s: razão inteira, cada quadro "
                                    f"{'repetido' if razao > 1 else 'pulado'} por igual (padrão mais fiel)")
                else:
                    self.pede(f"cadência {float(fps_src):.3f} → {float(self.fps):.3f} q/s", onde,
                              "a razão não é inteira: repetir quadros dá tranco, misturar borra, interpolar inventa quadros",
                              "decisoes.fps (ou fps_conversao no item)", "repetir | misturar | interpolar | {\"ffmpeg\": \"...\"}",
                              '"fps": "repetir"')
            if modo_fps in ("misturar", "interpolar") or isinstance(modo_fps, dict):
                reserva.append(f"cadência por {modo_fps if isinstance(modo_fps, str) else 'filtro do ffmpeg'}")
        if it.get("filtros"):
            filtros_user = it["filtros"]
            reserva.append("filtros espaciais/temporais pedidos")
        else:
            filtros_user = None
        via, fmt = b.caminho(self.maquina, reserva)
        if via == "hw" and self.sonda and not self.sonda(b, fmt)["ok"]:
            via, fmt = "ff", "o decode por hardware não abriu este arquivo (teste de leitura)"
        # ---- dimensões como a fonte é vista
        sw, sh = (b.h, b.w) if b.rot in (90, 270) else (b.w, b.h)
        if via == "hw":
            sw, sh = b.w, b.h
        # ---- geometria
        geo = self.geometria(it, b, sw, sh, onde, nq, ent, vel)
        # ---- cor
        bits_gpu = 16 if (via == "ff" or fmt == "y416") else b.bits
        ent_cor = {"bits": bits_gpu, "faixa": b.cor["faixa"], "matriz": b.cor["matriz"],
                   "primarias": b.cor["primarias"], "curva": b.cor["curva"]}
        pico = getattr(b, "maxcll", None)
        if not pico and getattr(b, "mastering", None):
            ml = b.mastering.get("max_luminance")
            try:
                pico = float(Fraction(ml)) if ml else None
            except (ValueError, ZeroDivisionError):
                pico = None
        if pico:
            ent_cor["pico_nits"] = pico
        etapas = it.get("cor") or []
        if isinstance(etapas, dict):
            etapas = [etapas]
        n_pend = len(self.pend)
        cam = C.Caminho(ent_cor, etapas, self.esp_saida, self.dec, onde, self.pend, self.base)
        b.avisos += cam.avisos
        if b.log and not etapas:
            b.avisos.append(f"{b.log} sem cadeia de cor: sai como veio (log, imagem lavada). Se não for a intenção, "
                            "ponha a LUT de conversão em \"cor\"")
        if len(self.pend) > n_pend:
            return
        fid = self.fonte_plano(b, via, fmt, sw, sh)
        if cam.afim:
            cor_op = {"mat": C.matriz_afim(cam)}
            desc = "matriz e faixa" if (b.cor["matriz"] != self.esp_saida["matriz"] or b.cor["faixa"] != "tv") else "nenhuma"
            b.fez.append(f"cor: sem pedido; conversão {desc} para {self.cor_saida} (exata, sem LUT)")
        else:
            lid = "L" + cam.chave()
            if lid not in self.luts:
                self.luts[lid] = {"caminho": cam}
            cor_op = {"lut": lid}
            b.fez.append("cor: " + " → ".join(cam.descricao or ["conversão de espaço"]) + f" → {self.cor_saida} "
                         "(assada numa LUT 3D, consultada na GPU)")
        # ---- opacidade
        opac = float(it.get("opacidade", 1))
        fi_, fo_ = float(it.get("fade_in", 0)), float(it.get("fade_out", 0))
        alfa_q = None
        if fi_ or fo_ or opac != 1:
            alfa_q = []
            for k in range(nq):
                t = k / float(self.fps)
                a = opac
                if fi_:
                    a *= min(max((t + 0.5 / float(self.fps)) / fi_, 0), 1)
                if fo_:
                    a *= min(max((dur - t - 0.5 / float(self.fps)) / fo_, 0), 1)
                alfa_q.append(round(a, 5))
        usa_alfa = b.alfa and it.get("alfa", True)
        if b.alfa:
            b.fez.append("alfa da fonte usado na composição" if usa_alfa else "alfa da fonte ignorado (pedido da linha)")
        op = {"t": "fonte", "f": fid, "dst": geo["dst"], **({"rect_q": geo["rect_q"]} if "rect_q" in geo else {"rect": geo["rect"]}),
              **cor_op, "usa_alfa": bool(usa_alfa), "escala": geo["escala"]}
        if alfa_q:
            op["alfa_q"] = alfa_q
        if via == "hw":
            op.update(self.escolha(b, nq, ent, vel))
            b.fez.append(f"decode por hardware ({'AVFoundation/VideoToolbox' if self.maquina == 'mac' else 'NVDEC'}, "
                         f"formato {fmt}, sem conversão)")
        else:
            op["ff"] = self.comando_ff(b, ent, dur, vel, nq, filtros_ff, modo_fps, filtros_user)
            b.fez.append(f"decode pela reserva (ffmpeg → 4:4:4 16 bits na GPU): {fmt}")
        cobre = geo["dst"] == [0, 0, self.W, self.H] and not alfa_q and not usa_alfa and geo.get("cobre", True)
        self.itens.append({"nome": onde, "n0": n0, "n1": n1, "cobre": cobre, "ops": [op]})

    def fonte_plano(self, b: Bruto, via: str, fmt: str, sw: int, sh: int) -> str:
        fid = ("h" if via == "hw" else "f") + hashlib.sha1(b.arq.encode()).hexdigest()[:10]
        if fid not in self.fontes:
            if via == "hw":
                bits = 16 if fmt == "y416" else b.bits
                self.fontes[fid] = {"arq": b.arq, "via": "hw", "fmt": fmt, "bits": bits, "w": b.w, "h": b.h,
                                    "sub": list(b.sub), "siting": list(b.siting()), "fps": float(b.fps or self.fps),
                                    "codec": b.codec}
            else:
                self.fontes[fid] = {"arq": b.arq, "via": "ff", "bits": 16, "w": sw, "h": sh,
                                    "planos": [2, 0, 1, 3] if b.rgb else [0, 1, 2, 3]}
        return fid

    # ---------------------------------------------------------------- geometria
    def geometria(self, it, b: Bruto, sw: int, sh: int, onde: str, nq: int, ent: float, vel: float) -> dict:
        W, H = self.W, self.H
        dst = [int(x) for x in it.get("retangulo", [0, 0, W, H])]
        rec = it.get("recorte")
        if rec == "auto":
            rec = self.recorte_auto(b, ent, nq / float(self.fps) * vel, onde)
        r = [float(x) for x in rec] if rec else [0.0, 0.0, float(sw), float(sh)]
        if r[2] <= 0 or r[3] <= 0 or r[0] < 0 or r[1] < 0 or r[0] + r[2] > sw + 1e-6 or r[1] + r[3] > sh + 1e-6:
            raise MotorErro(f"{onde}: recorte {r} fora da fonte {sw}×{sh}")
        sar = float(b.sar) if b.sar else 1.0
        asp_f = r[2] * sar / r[3]
        asp_d = dst[2] / dst[3]
        enc = it.get("encaixe")
        foco = it.get("foco", [0.5, 0.5])
        if abs(asp_f / asp_d - 1) > 0.005:
            if not enc:
                self.pede("encaixe de proporção", onde, f"a fonte (recortada) é {asp_f:.3f}:1 e o retângulo de destino "
                          f"{asp_d:.3f}:1: cortar, caber com sobra ou esticar mudam o quadro",
                          "encaixe no item", "cobrir | conter | esticar", '"encaixe": "cobrir"')
                return {"dst": dst, "rect": r, "escala": "lanczos"}
            if enc == "cobrir":
                if asp_f > asp_d:
                    nw = r[3] * asp_d / sar
                    r = [r[0] + (r[2] - nw) * foco[0], r[1], nw, r[3]]
                else:
                    nh = r[2] * sar / asp_d
                    r = [r[0], r[1] + (r[3] - nh) * foco[1], r[2], nh]
                b.fez.append(f"encaixe cobrir: recorte {', '.join(f'{x:.1f}' for x in r)} da fonte (pedido da linha)")
            elif enc == "conter":
                if asp_f > asp_d:
                    nh = arred(dst[2] / asp_f / 2) * 2
                    dst = [dst[0], dst[1] + (dst[3] - nh) // 2, dst[2], nh]
                else:
                    nw = arred(dst[3] * asp_f / 2) * 2
                    dst = [dst[0] + (dst[2] - nw) // 2, dst[1], nw, dst[3]]
                b.fez.append(f"encaixe conter: destino {dst} (pedido da linha; o resto mostra o que está embaixo)")
            elif enc == "esticar":
                b.fez.append("encaixe esticar: proporção da fonte deformada (pedido da linha)")
            else:
                raise MotorErro(f"{onde}: encaixe {enc} (cobrir, conter, esticar)")
        elif sar != 1:
            b.fez.append(f"pixel não quadrado ({b.sar}): desenhado na proporção de exibição")
        # zoom fixo e animação: janela dentro do recorte
        base = list(r)

        def janela(z, f):
            w, h = base[2] / z, base[3] / z
            x = base[0] + min(max(f[0] * base[2] - w / 2, 0), base[2] - w)
            y = base[1] + min(max(f[1] * base[3] - h / 2, 0), base[3] - h)
            return [x, y, w, h]
        z = float(it.get("zoom", 1))
        if z < 1:
            raise MotorErro(f"{onde}: zoom menor que 1 (use retangulo para reduzir)")
        rects = None
        if it.get("anim"):
            kf = sorted(it["anim"], key=lambda x: x["t"])
            curva = it.get("anim_curva", "linear")
            rects = []
            for k in range(nq):
                t = k / float(self.fps)
                a = next((x for x in reversed(kf) if x["t"] <= t), kf[0])
                c = next((x for x in kf if x["t"] > t), kf[-1])
                p = 0.0 if c is a or c["t"] == a["t"] else (t - a["t"]) / (c["t"] - a["t"])
                p = min(max(p, 0), 1)
                if curva == "suave":
                    p = 0.5 - 0.5 * math.cos(math.pi * p)
                za, zc = float(a.get("zoom", z)), float(c.get("zoom", z))
                fa, fc = a.get("foco", foco), c.get("foco", foco)
                zz = za * (zc / za) ** p
                rects.append([round(v, 4) for v in janela(zz, [fa[0] + (fc[0] - fa[0]) * p, fa[1] + (fc[1] - fa[1]) * p])])
            b.fez.append(f"animação de enquadramento com {len(kf)} chaves, curva {curva} (pedido da linha)")
        elif z > 1.0001:
            r = janela(z, foco)
            b.fez.append(f"zoom {z:g} com foco {foco} (pedido da linha)")
        # escala
        amostra = rects or [r]
        fx = max(dst[2] / q[2] for q in amostra)
        fy = max(dst[3] / q[3] for q in amostra)
        igual = all(abs(q[2] - dst[2]) < 1e-6 and abs(q[3] - dst[3]) < 1e-6 and q[0] == int(q[0]) and q[1] == int(q[1])
                    for q in amostra) and sar == 1
        esc = it.get("escala") or self.dec.get("escala")
        if igual:
            esc_final = "nenhuma"
        else:
            if esc and esc not in ESCALAS_GPU:
                raise MotorErro(f"{onde}: escala {esc} sem suporte na GPU ({', '.join(sorted(ESCALAS_GPU))})")
            if not esc and max(fx, fy) > 1.5:
                self.pede(f"ampliação de {max(fx, fy):.2f}×", onde, "ampliar muito deixa a escolha do filtro à vista "
                          "(nitidez, serrilhado, halo)", "decisoes.escala (ou escala no item)", "lanczos | bilinear | vizinho",
                          '"escala": "lanczos"')
            esc_final = esc or "lanczos"
            if not esc:
                b.avisos.append(f"escala {'ampliando' if max(fx, fy) > 1 else 'reduzindo'} {max(fx, fy):.3f}× com "
                                "Lanczos-3 (padrão mais fiel; mude em decisoes.escala)")
            else:
                b.fez.append(f"escala {esc} ({max(fx, fy):.3f}×, pedido da linha)")
        out = {"dst": dst, "escala": esc_final}
        if rects:
            out["rect_q"] = rects
        else:
            out["rect"] = [round(v, 4) for v in r]
        return out

    def recorte_auto(self, b: Bruto, ent: float, dur: float, onde: str) -> list[float]:
        """Barra preta medida no trecho (cropdetect do ffmpeg); a medida vai para o relatório."""
        r = subprocess.run(["ffmpeg", "-v", "info", "-nostdin", "-ss", f"{ent:.6f}", "-t", f"{max(dur, 0.2):.6f}", "-i",
                            b.arq, "-vf", "cropdetect=limit=24:round=2:reset=0", "-f", "null", "-"],
                           capture_output=True, text=True)
        m = re.findall(r"crop=(\d+):(\d+):(\d+):(\d+)", r.stderr)
        if not m:
            raise MotorErro(f"{onde}: recorte auto não mediu barras")
        w, h, x, y = (int(v) for v in m[-1])
        b.fez.append(f"recorte auto (barra preta medida): {w}×{h} a partir de ({x}, {y})")
        return [x, y, w, h]

    # ---------------------------------------------------------------- que quadro da fonte em cada quadro
    def escolha(self, b: Bruto, nq: int, ent: float, vel: float) -> dict:
        """PTS do quadro da fonte para cada quadro k: o último quadro da fonte já na tela no instante
        entrada + v·k/fps (com ¼ de quadro de folga para o arredondamento da base de tempo)."""
        tb, P = b.tb, b.pts
        if not P:
            raise MotorErro(f"{b.arq}: sem quadros")
        p0 = b.inicio
        folga = Fraction(1, 4) / self.fps
        ent_f = Fraction(ent).limit_denominator(10 ** 6)
        vel_f = Fraction(vel).limit_denominator(10 ** 6)
        out = []
        for k in range(nq):
            t = ent_f + vel_f * k / self.fps + folga
            alvo = p0 + math.floor(t / tb)
            i = bisect.bisect_right(P, alvo) - 1
            out.append(P[max(i, 0)])
        return {"tb": [tb.numerator, tb.denominator], "pts_q": out}

    def comando_ff(self, b: Bruto, ent: float, dur: float, vel: float, nq: int, filtros: list[str], modo_fps,
                   filtros_user) -> list[str]:
        """O ffmpeg da reserva: entrega os quadros do item já na cadência de saída, em 4:4:4 de 16 bits."""
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-sws_flags", "bilinear+accurate_rnd+full_chroma_int"]
        if b.imagem:
            cmd += ["-loop", "1", "-framerate", f"{self.fps.numerator}/{self.fps.denominator}", "-i", b.arq]
            vf = list(filtros)
        else:
            cmd += ["-ss", f"{ent:.6f}", "-t", f"{dur * vel + 1:.6f}", "-i", b.arq]
            vf = list(filtros)
            if vel != 1:
                vf.append(f"setpts=PTS/{vel:.6f}")
            alvo = f"{self.fps.numerator}/{self.fps.denominator}"
            if isinstance(modo_fps, dict):
                vf.append(modo_fps["ffmpeg"])
            elif modo_fps == "misturar":
                vf.append(f"framerate=fps={alvo}")
            elif modo_fps == "interpolar":
                vf.append(f"minterpolate=fps={alvo}")
            vf.append(f"fps={alvo}")
        if filtros_user:
            vf.append(filtros_user)
        vf.append("format=" + ("gbrap16le" if b.rgb else "yuva444p16le"))
        cmd += ["-map", f"0:{b.v['index']}", "-vf", ",".join(vf), "-frames:v", str(1 if b.imagem else nq),
                "-f", "rawvideo", "pipe:1"]
        return cmd

    # ---------------------------------------------------------------- áudio
    def audio(self) -> dict | None:
        faixas = self.L.get("audio") or []
        if faixas and isinstance(faixas[0], dict):
            faixas = [faixas]
        itens = []
        for fi, faixa in enumerate(faixas):
            ant = None
            for ii, it in enumerate(faixa):
                onde = it.get("nome") or f"áudio faixa {fi + 1}, item {ii + 1}"
                b = self.bruto(it["fonte"])
                if not b.audios:
                    raise MotorErro(f"{onde}: {Path(b.arq).name} não tem áudio")
                em, ent, dur = self.tempo(it, onde, None if b.imagem else b)
                if float(it.get("velocidade", 1)) != 1:
                    raise MotorErro(f"{onde}: velocidade no áudio ainda não existe no motor")
                x = {"onde": onde, "b": b, "em": em, "ent": ent, "dur": dur, "it": it,
                     "fi": float(it.get("fade_in", 0)), "fo": float(it.get("fade_out", 0)),
                     "curva": it.get("curva", "tri")}
                if it.get("cruzamento"):
                    d = float(it["cruzamento"])
                    if not ant or abs((ant["em"] + ant["dur"] - em) - d) > 0.001:
                        raise MotorErro(f"{onde}: cruzamento de {d} s pede que o item anterior da faixa termine {d} s "
                                        f"depois do início deste")
                    ant["fo"] = ant["fo"] or d
                    x["fi"] = x["fi"] or d
                itens.append(x)
                ant = x
        return itens

    def comando_audio(self, itens: list[dict], total: float, wav: Path) -> list[str] | None:
        if not itens:
            return None
        cmd = ["ffmpeg", "-v", "error", "-y", "-nostdin"]
        partes = []
        lay_out = LAYOUTS.get(self.canais) or raise_(MotorErro(f"{self.canais} canais de saída sem layout"))
        for i, x in enumerate(itens):
            b, it, onde = x["b"], x["it"], x["onde"]
            if len(b.audios) > 1 and "trilha" not in it:
                self.pede("trilha de áudio", onde, f"{Path(b.arq).name} tem {len(b.audios)} trilhas de áudio",
                          "trilha no item (0, 1, ...)", ", ".join(str(k) for k in range(len(b.audios))), '"trilha": 0')
                continue
            tr = int(it.get("trilha", 0))
            if tr >= len(b.audios):
                raise MotorErro(f"{onde}: trilha {tr} não existe ({len(b.audios)} trilhas)")
            a = b.audios[tr]
            cmd += ["-ss", f"{x['ent']:.6f}", "-t", f"{x['dur'] + 0.05:.6f}", "-i", b.arq]
            f = []
            if int(a.get("sample_rate", self.taxa)) != self.taxa:
                f.append(f"aresample={self.taxa}:resampler=soxr:precision=28")
                b.avisos.append(f"áudio {a['sample_rate']} → {self.taxa} Hz pelo soxr (padrão mais fiel)")
            cin = int(a.get("channels") or 1)
            if it.get("canais"):
                f.append(f"pan={lay_out}|{it['canais']}")
                b.fez.append(f"canais mapeados pela linha: {it['canais']}")
            elif cin == self.canais:
                f.append(f"pan={lay_out}|" + "|".join(f"c{k}=c{k}" for k in range(cin)))
            elif cin == 1:
                f.append(f"pan={lay_out}|" + "|".join(f"c{k}=c0" for k in range(self.canais)))
                b.avisos.append(f"áudio mono posto em {lay_out} com o mesmo sinal em todos os canais, sem mudar o nível")
            elif cin > self.canais:
                d = self.dec.get("downmix")
                if not d:
                    self.pede(f"downmix {cin} → {self.canais} canais", onde, "os pesos de cada canal mudam o balanço e o nível",
                              "decisoes.downmix (ou canais no item, sintaxe do pan)", "\"ffmpeg\" (matriz padrão) | "
                              "expressão do pan, ex. \"c0=0.5*c0+0.5*c2|c1=0.5*c1+0.5*c2\"")
                    continue
                f.append(f"aformat=channel_layouts={lay_out}" if d == "ffmpeg" else f"pan={lay_out}|{d}")
                b.fez.append(f"downmix {cin} → {self.canais} por {d} (decisão da linha)")
            else:
                self.pede(f"{cin} → {self.canais} canais", onde, "espalhar canais muda a imagem sonora",
                          "canais no item (sintaxe do pan)", "ex. \"c0=c0|c1=c1|c2=0|c3=0|c4=0|c5=0\"")
                continue
            ns = arred(x["dur"] * self.taxa)
            f.append(f"atrim=end_sample={ns}")
            g = float(it.get("ganho_db", 0))
            if g:
                f.append(f"volume={g}dB")
            if x["fi"]:
                f.append(f"afade=t=in:st=0:d={x['fi']}:curve={x['curva']}")
            if x["fo"]:
                f.append(f"afade=t=out:st={max(x['dur'] - x['fo'], 0):.6f}:d={x['fo']}:curve={x['curva']}")
            f.append(f"adelay=delays={arred(x['em'] * self.taxa)}S:all=1")
            partes.append(f"[{len(partes)}:{a['index']}]" + ",".join(f) + f"[a{len(partes)}]")
            desc = [f"{x['ent']:.3f}–{x['ent'] + x['dur']:.3f} s em {x['em']:.3f} s"]
            if g:
                desc.append(f"ganho {g:+g} dB")
            if x["fi"] or x["fo"]:
                desc.append(f"fades {x['fi']:g}/{x['fo']:g} s ({x['curva']})")
            b.fez.append("áudio: " + ", ".join(desc) + " (pedido da linha)")
        if self.pend:
            return None
        # os índices de entrada são os das partes (itens pulados por pendência já pararam o motor)
        n = len(partes)
        tot = arred(total * self.taxa)
        mix = "".join(f"[a{k}]" for k in range(n)) + (f"amix=inputs={n}:normalize=0:duration=longest" if n > 1 else "anull")
        grafo = ";".join(partes) + f";{mix},apad=whole_len={tot},atrim=end_sample={tot}[mix]"
        return cmd + ["-filter_complex", grafo, "-map", "[mix]", "-c:a", "pcm_f32le", "-ar", str(self.taxa), str(wav)]

    # ---------------------------------------------------------------- tudo
    def resolver(self) -> dict:
        self.video()
        self.audio_itens = self.audio()
        fim_v = max((it["n1"] for it in self.itens), default=0) / float(self.fps)
        fim_a = max((x["em"] + x["dur"] for x in self.audio_itens), default=0)
        self.total = float(self.duracao_pedida) if self.duracao_pedida else max(fim_v, fim_a)
        if self.pend:
            raise DecisaoPendente(self.pend)
        if self.total <= 0:
            raise MotorErro("linha do tempo vazia")
        self.quadros = arred(self.total * float(self.fps))
        self.cmd_audio_args = None
        if self.pend:
            raise DecisaoPendente(self.pend)
        return self.plano()

    def assar(self):
        for lid, d in self.luts.items():
            if "arq" not in d:
                arq, n = C.assar(d["caminho"])
                self.luts[lid] = {"arq": arq, "n": n}

    def plano(self) -> dict:
        self.assar()
        itens = self.itens
        # um item que cobre o quadro esconde o que está embaixo
        return {"versao": VERSAO, "W": self.W, "H": self.H, "fps": [self.fps.numerator, self.fps.denominator],
                "quadros": self.quadros, "codec": self.codec, "bits": self.bits_saida, "sub": self.sub_saida,
                "bitrate": self.bitrate, "cor": self.cor_saida, "fontes": self.fontes,
                "luts": {k: v for k, v in self.luts.items()}, "itens": itens}

    def relatorio(self) -> str:
        e = ["# Relatório do motor de render", "", f"Linha do tempo: `{self.arq}`", "",
             f"Entrega: `{self.saida}` · {self.W}×{self.H} · {float(self.fps):.3f} q/s ({self.fps}) · {self.codec} · "
             f"{self.cor_saida}" + (f" · {self.bitrate / 1e6:.1f} Mb/s" if self.bitrate else "") +
             f" · áudio {self.taxa} Hz {LAYOUTS.get(self.canais)} {self.codec_audio}", ""]
        if self.pend:
            from comum import texto_pendencias
            e += ["## Decisões pendentes", "", texto_pendencias(self.pend), ""]
        if self.notas or self.avisos:
            e += ["## Entrega", ""] + [f"- {x}" for x in self.notas] + [f"- ⚠️ {x}" for x in self.avisos] + [""]
        e += ["## Brutos", ""]
        for b in self.brutos.values():
            e.append(b.relatorio())
        return "\n".join(e)


def raise_(e):
    raise e
