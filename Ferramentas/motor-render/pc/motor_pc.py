"""Motor do PC (NVIDIA): o plano do motor.py vira vídeo numa passada, com o quadro na GPU do decode ao encode.

NVDEC (PyNvVideoCodec) decodifica H.264 e HEVC direto para a memória da placa; o resto chega pela reserva (um ffmpeg
que entrega 4:4:4 de 16 bits por um pipe, com o desentrelaçamento, a cadência e os filtros pedidos). PyTorch CUDA faz
escala (Lanczos-3, bilinear ou vizinho, como o plano mandar), cor (LUT 3D tetraédrica assada pelo motor.py, ou
matriz) e composição em ponto flutuante. O encode segue o veredito do /gpu que o motor.py leu: NVENC com o quadro
ainda na placa, ou um ffmpeg que recebe os planos prontos (libx264/libx265/prores_ks na CPU, prores_ks_vulkan na
GPU). Mesmas regras de quadro, cor e geometria do motor do Mac (mac/motor.swift). Validado em 28/10/2026 (SKILL.md).
Uso: python motor_pc.py <plano.json> --de A --ate B --saida parte.mp4   (Python motor-gpu da Ponte no PC)
"""
from __future__ import annotations

import argparse
import json
import math
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

torch.backends.cuda.matmul.allow_tf32 = False
DEV = torch.device("cuda")
ANTES = 20


# ------------------------------------------------------------------ leitura por NVDEC
class _PlanoNV:
    """Plano do NVDEC com passos em bytes (o PyNvVideoCodec descreve os quadros de 16 bits com passos em elementos)."""
    def __init__(self, cai: dict):
        d = dict(cai)
        if "2" in d["typestr"]:
            d["typestr"] = "<u2"
            if d.get("strides") and d["strides"][-1] == 1:
                d["strides"] = tuple(x * 2 for x in d["strides"])
        self.__cuda_array_interface__ = d


def quadro_nv(q) -> torch.Tensor:
    """Quadro decodificado -> tensor (H + H_croma, W) próprio (cópia: a superfície do NVDEC é reaproveitada)."""
    pl = q.cuda()
    Y = torch.as_tensor(_PlanoNV(pl[0].__cuda_array_interface__), device=DEV)
    C = torch.as_tensor(_PlanoNV(pl[1].__cuda_array_interface__), device=DEV)
    return torch.cat([Y.reshape(Y.shape[0], Y.shape[1]), C.reshape(C.shape[0], Y.shape[1])], 0).clone()


class LeitorNV:
    """Para cada quadro k do item, o quadro cujo PTS o plano escolheu; depois do fim segura o último, antes do
    primeiro repete o primeiro."""

    def __init__(self, f: dict, op: dict):
        import PyNvVideoCodec as nvc
        self.nvc, self.f = nvc, f
        self.pts_q, (self.tbn, self.tbd) = op["pts_q"], op["tb"]
        self.fps = f.get("fps") or 30.0
        self.atual = self.prox = None
        self.fim, self.aberto, self.ultimo = False, False, -1e9
        self.parar = None

    def seg(self, t: int) -> float:
        return t * self.tbn / self.tbd

    def alvo(self, k: int) -> int:
        return self.pts_q[min(max(k, 0), len(self.pts_q) - 1)]

    def abre(self, t: float):
        self.fecha()
        nvc = self.nvc
        self.ini = max(0.0, t - 4 / self.fps)
        dem = nvc.CreateDemuxer(filename=self.f["arq"])
        dec = nvc.CreateDecoder(gpuid=0, codec=dem.GetNvCodecId(), cudacontext=0, cudastream=0, usedevicememory=True)
        pend = dem.Seek(max(0, int(self.ini * self.fps) - 2)) if self.ini > 0 else None
        self.parar, self.fila = threading.Event(), queue.Queue(maxsize=4)
        parar, fila = self.parar, self.fila

        def decodifica():
            try:
                it, p = iter(dem), pend
                while not parar.is_set():
                    pkt = p if p is not None else next(it, None)
                    p = None
                    fr = dec.Decode(pkt if pkt is not None else nvc.PacketData())
                    for q in fr:
                        fila.put((quadro_nv(q), int(q.getPTS())))
                    if pkt is None and not fr:
                        break
            finally:
                fila.put(None)
        self.th = threading.Thread(target=decodifica, daemon=True)
        self.th.start()
        self.aberto, self.fim, self.atual, self.prox = True, False, None, None
        self.ultimo = t - 4 / self.fps

    def le(self):
        while True:
            x = self.fila.get()
            if x is None:
                self.fim = True
                return None
            if self.seg(x[1]) < self.ini - 1e-4:
                continue
            self.ultimo = self.seg(x[1])
            return x

    def quadro(self, k: int):
        T = self.alvo(k)
        if not self.aberto or (not self.fim and self.seg(T) - self.ultimo > 1.5):
            self.abre(self.seg(T))
        while not self.fim and (self.prox is None or self.prox[1] <= T):
            if self.prox is not None and self.prox[1] <= T:
                self.atual, self.prox = self.prox, None
            r = self.le()
            if r is None:
                break
            self.prox = r
        if self.prox is not None and self.prox[1] <= T:
            self.atual, self.prox = self.prox, None
        if self.atual is None and self.prox is not None:
            return self.prox[0]
        if self.atual is None:
            raise RuntimeError(f"sem quadro: {self.f['arq']} k={k}")
        return self.atual[0]

    def fecha(self):
        if self.parar is not None:
            self.parar.set()
            while self.th.is_alive():
                try:
                    self.fila.get_nowait()
                except queue.Empty:
                    pass
                self.th.join(0.01)
        self.parar = None


class LeitorFF:
    """Reserva: o ffmpeg do plano entrega os quadros do item em ordem (4 planos de 16 bits)."""

    def __init__(self, f: dict, op: dict):
        self.f, self.cmd = f, op["ff"]
        self.tam = f["w"] * f["h"] * 2 * 4
        self.proc, self.ult, self.lidos, self.fim = None, None, 0, False

    def abre(self, *_):
        self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)

    def quadro(self, k: int) -> torch.Tensor:
        if self.proc is None:
            self.abre()
        while not self.fim and self.lidos <= k:
            b = self.proc.stdout.read(self.tam)
            if len(b) < self.tam:
                self.fim = True
                break
            a = torch.from_numpy(np.frombuffer(b, "<u2").astype(np.int32).reshape(4, self.f["h"], self.f["w"]))
            self.ult = a.to(DEV)
            self.lidos += 1
        if self.ult is None:
            raise RuntimeError(f"a reserva não entregou quadro de {self.f['arq']}: {self.proc.stderr.read()[-1500:]}")
        return self.ult

    def fecha(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        self.proc = None


# ------------------------------------------------------------------ desempacotar e escalar
def interp2(P: torch.Tensor, ys: torch.Tensor, xs: torch.Tensor) -> torch.Tensor:
    """Bilinear com borda repetida: P (h, w), ys/xs em coordenadas de amostra (centro = inteiro)."""
    h, w = P.shape
    y0 = ys.floor().clamp(0, h - 1)
    x0 = xs.floor().clamp(0, w - 1)
    fy = (ys - ys.floor()).clamp(0, 1)[:, None] * (ys >= 0)[:, None]
    fx = (xs - xs.floor()).clamp(0, 1)[None, :] * (xs >= 0)[None, :]
    y0i, x0i = y0.long(), x0.long()
    y1i, x1i = (y0i + 1).clamp(max=h - 1), (x0i + 1).clamp(max=w - 1)
    a, b, c, d = P[y0i][:, x0i], P[y0i][:, x1i], P[y1i][:, x0i], P[y1i][:, x1i]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def desempacota(f: dict, q: torch.Tensor, bx: int, by: int, bw: int, bh: int) -> torch.Tensor:
    """Região da fonte em (4, bh, bw): c0, c1, c2 em coordenada = código/máximo, e alfa."""
    if f["via"] == "ff":
        pl = f.get("planos", [0, 1, 2, 3])
        return q[pl, by:by + bh, bx:bx + bw].float() / 65535
    w, h = f["w"], f["h"]
    dez = f["fmt"].startswith("x")
    esc = 1 / (64 * 1023) if dez else 1 / 255
    sx, sy = f.get("sub", [2, 2])
    stx, sty = f.get("siting", [0, 0.5])
    y = q[by:by + bh, bx:bx + bw].float() * esc
    hc = h // sy
    C = q[h:h + hc].view(hc, w // 2, 2).float() * esc
    xs = (torch.arange(bx, bx + bw, device=DEV, dtype=torch.float32) - stx) / sx
    ys = (torch.arange(by, by + bh, device=DEV, dtype=torch.float32) - sty) / sy
    return torch.stack([y, interp2(C[..., 0], ys, xs), interp2(C[..., 1], ys, xs), torch.ones_like(y)])


_PESOS: dict = {}


def pesos(x0: float, w: float, base: int, n_in: int, n_out: int) -> torch.Tensor:
    """Matriz (n_out, n_in) de Lanczos-3: a saída j mostra a fonte em x0 + (j+0,5)·w/n_out. Na redução o núcleo
    alarga (sem serrilhado)."""
    k = (round(x0, 4), round(w, 4), base, n_in, n_out)
    if k in _PESOS:
        return _PESOS[k]
    esc = w / n_out
    s = max(esc, 1.0)
    c = x0 + (torch.arange(n_out, device=DEV, dtype=torch.float64) + 0.5) * esc - 0.5 - base
    d = (torch.arange(n_in, device=DEV, dtype=torch.float64)[None, :] - c[:, None]) / s
    lz = torch.where(d.abs() < 3, torch.sinc(d) * torch.sinc(d / 3), torch.zeros_like(d))
    m = (lz / lz.sum(1, keepdim=True).clamp(min=1e-12)).float()
    if len(_PESOS) > 64:
        _PESOS.clear()
    _PESOS[k] = m
    return m


def escala(reg: torch.Tensor, r: list[float], bx: int, by: int, dw: int, dh: int, modo: str) -> torch.Tensor:
    x, y, w, h = r
    if modo == "nenhuma":
        return reg[:, int(y) - by:int(y) - by + dh, int(x) - bx:int(x) - bx + dw]
    if modo == "lanczos":
        t = torch.matmul(reg, pesos(x, w, bx, reg.shape[2], dw).T)
        return torch.matmul(pesos(y, h, by, reg.shape[1], dh), t)
    c, ph, pw = reg.shape
    cx = x + (torch.arange(dw, device=DEV, dtype=torch.float64) + 0.5) * w / dw - 0.5 - bx
    cy = y + (torch.arange(dh, device=DEV, dtype=torch.float64) + 0.5) * h / dh - 0.5 - by
    gx = (2 * (cx + 0.5) / pw - 1).float()
    gy = (2 * (cy + 0.5) / ph - 1).float()
    grade = torch.stack(torch.broadcast_tensors(gx[None, :], gy[:, None]), -1)[None]
    return F.grid_sample(reg[None], grade, mode="bilinear" if modo == "bilinear" else "nearest",
                         padding_mode="border", align_corners=False)[0]


# ------------------------------------------------------------------ cor
def lut_tetra(L: torch.Tensor, n: int, c: torch.Tensor) -> torch.Tensor:
    """LUT 3D tetraédrica. L (n, n, n, 3) indexada [cr][cb][y]; c (3, N) em 0–1 (Y, Cb, Cr) -> (3, N)."""
    out = []
    for i in range(0, c.shape[1], 2_000_000):
        s = c[:, i:i + 2_000_000].clamp(0, 1) * (n - 1)
        i0 = s.floor().clamp(max=n - 2)
        d = s - i0
        i0 = i0.long()
        dx, dy, dz = d[0], d[1], d[2]
        sx, sy, sz = 1, n, n * n
        a, b, cc = dx >= dy, dy >= dz, dx >= dz
        p1 = torch.where(a & cc, sx, torch.where(~a & b, sy, sz))
        p3 = torch.where(b & cc, sz, torch.where(a & ~b, sy, sx))
        p2 = (sx + sy + sz) - p1 - p3
        d1 = torch.maximum(torch.maximum(dx, dy), dz)
        d3 = torch.minimum(torch.minimum(dx, dy), dz)
        d2 = dx + dy + dz - d1 - d3
        base = (i0[2] * n + i0[1]) * n + i0[0]
        Lf = L.reshape(-1, 3)
        v0, v1, v2, v3 = Lf[base], Lf[base + p1], Lf[base + p1 + p2], Lf[base + sx + sy + sz]
        out.append(((1 - d1)[:, None] * v0 + (d1 - d2)[:, None] * v1 + (d2 - d3)[:, None] * v2 + d3[:, None] * v3).T)
    return torch.cat(out, 1)


# ------------------------------------------------------------------ escrita
ETQ = {"rec709": (1, 1, 1), "rec2020-pq": (9, 16, 9), "rec2020-hlg": (9, 18, 9)}


class _Plano:
    def __init__(self, t: torch.Tensor):
        self.t = t

    @property
    def __cuda_array_interface__(self):
        d = dict(self.t.__cuda_array_interface__)
        if d["typestr"] == "<i2":
            d["typestr"] = "|u2"
        return d


class _Quadro:
    def __init__(self, buf: torch.Tensor, H: int, W: int):
        self.planos = [_Plano(buf[:H].view(H, W, 1)), _Plano(buf[H:].view(H // 2, W // 2, 2))]

    def cuda(self):
        return self.planos


class Escritor:
    """Encode pela via que o motor.py escolheu com o veredito do /gpu: "nativo" = NVENC (PyNvVideoCodec) com o quadro
    ainda na placa, na receita do GPU.md (p7, alta qualidade, multipass); "ff" = um ffmpeg que recebe os planos
    prontos pela entrada padrão (libx264, libx265, prores_ks, ou prores_ks_vulkan na GPU). Quantização igual à do Mac
    (u·2^bits)."""

    def __init__(self, pl: dict, saida: Path):
        self.W, self.H, self.pl, self.saida = pl["W"], pl["H"], pl, saida
        self.bits, self.sub, self.codec = pl["bits"], pl["sub"], pl["codec"]
        enc = pl.get("saida_enc") or {"via": "nativo", "encoder": "nvenc"}
        fps = pl["fps"][0] / pl["fps"][1]
        self.n = 0
        self.ff = None
        if enc["via"] == "ff":
            cmd = [str(saida) if x == "{saida}" else x for x in enc["ff"]]
            self.err = saida.with_suffix(".enc.log")
            self.ff = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=open(self.err, "wb"))
            # bits por amostra do pipe: 8 só no H.264/HEVC de 8 bits; ProRes e 10 bits vão em 16 bits (código de 10)
            self.bits_ff = 8 if self.codec in ("h264", "hevc") else 10
            return
        import PyNvVideoCodec as nvc
        self.es = saida.with_suffix(".hevc" if self.codec.startswith("hevc") else ".h264")
        self.arq = open(self.es, "wb")
        params = {"codec": "hevc" if self.codec.startswith("hevc") else "h264", "bitrate": pl["bitrate"], "fps": fps,
                  "preset": "P7", "tuning_info": "high_quality", "rc": "vbr", "multipass": "fullres",
                  "maxbitrate": int(pl["bitrate"] * 1.5), "bf": 0, "gop": int(round(fps)) * 2,
                  "idrperiod": int(round(fps)) * 2,
                  "profile": "main10" if self.bits == 10 else ("main" if self.codec == "hevc" else "high")}
        self.enc = nvc.CreateEncoder(self.W, self.H, "P010" if self.bits == 10 else "NV12", False, **params)
        dt = torch.int16 if self.bits == 10 else torch.uint8
        self.anel = [torch.empty(self.H * 3 // 2, self.W, dtype=dt, device=DEV) for _ in range(8)]

    def croma(self, C: torch.Tensor, escalado: bool, linhas: int) -> torch.Tensor:
        """Croma co-situado à esquerda: amostra do pixel par (exata sem escala) ou [1 2 1]/4 com escala; no 4:2:0,
        média das duas linhas."""
        if escalado:
            Cp = F.pad(C[None], (1, 1, 0, 0), mode="replicate")[0]
            Ch = 0.25 * Cp[:, :, 0:-2:2] + 0.5 * Cp[:, :, 1:-1:2] + 0.25 * Cp[:, :, 2::2]
        else:
            Ch = C[:, :, 0::2]
        if linhas == 2:
            Ch = 0.5 * (Ch[:, 0::2] + Ch[:, 1::2])
        return Ch

    def escreve(self, acc: torch.Tensor, escalado: bool):
        q = lambda u, b: (u * (1 << b)).round().clamp(0, (1 << b) - 1)     # noqa: E731
        if self.ff is not None:
            b = self.bits_ff
            Y = q(acc[0], b)
            if self.sub == "444":
                C = acc[1:]
            else:
                C = self.croma(acc[1:], escalado, 2 if self.sub == "420" else 1)
            C = q(C, b)
            tipo = torch.uint8 if b == 8 else torch.int16
            dados = torch.cat([Y.reshape(-1), C.reshape(-1)]).to(tipo).cpu().numpy()
            try:
                self.ff.stdin.write(dados.astype(np.uint8 if b == 8 else "<u2").tobytes())
            except OSError:
                raise RuntimeError("o ffmpeg do encode parou: " + self.err.read_text(errors="replace")[-1500:])
            return
        Y = q(acc[0], self.bits)
        C = q(self.croma(acc[1:], escalado, 2), self.bits)
        buf = self.anel[self.n % len(self.anel)]
        if self.bits == 10:
            buf[:self.H] = (Y.to(torch.int32) * 64).to(torch.int16)
            buf[self.H:] = (C.to(torch.int32) * 64).permute(1, 2, 0).reshape(self.H // 2, self.W).to(torch.int16)
        else:
            buf[:self.H] = Y.to(torch.uint8)
            buf[self.H:] = C.to(torch.uint8).permute(1, 2, 0).reshape(self.H // 2, self.W)
        torch.cuda.current_stream().synchronize()
        for p in self.enc.Encode(_Quadro(buf, self.H, self.W)):
            self.arq.write(p["data"] if isinstance(p, dict) else bytes(p))
        self.n += 1

    def fecha(self):
        if self.ff is not None:
            self.ff.stdin.close()
            if self.ff.wait():
                raise RuntimeError("o ffmpeg do encode falhou: " + self.err.read_text(errors="replace")[-1500:])
            self.err.unlink(missing_ok=True)
            return
        for p in self.enc.EndEncode():
            self.arq.write(p["data"] if isinstance(p, dict) else bytes(p))
        self.arq.close()
        hevc = self.codec.startswith("hevc")
        cp, tc, mc = ETQ[self.pl["cor"]]
        bsf = (("hevc_metadata" if hevc else "h264_metadata") + f"=colour_primaries={cp}:transfer_characteristics={tc}:"
               f"matrix_coefficients={mc}:video_full_range_flag=0:chroma_sample_loc_type=0")
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", "-framerate", f"{self.pl['fps'][0]}/{self.pl['fps'][1]}",
                            "-i", str(self.es), "-c", "copy", "-bsf:v", bsf] + (["-tag:v", "hvc1"] if hevc else [])
                           + [str(self.saida)], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("mux da parte falhou: " + r.stderr[-1500:])
        self.es.unlink(missing_ok=True)


# ------------------------------------------------------------------ render
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plano")
    ap.add_argument("--de", type=int, default=0)
    ap.add_argument("--ate", type=int, default=None)
    ap.add_argument("--saida", required=True)
    a = ap.parse_args()
    pl = json.loads(Path(a.plano).read_text(encoding="utf-8"))
    W, H = pl["W"], pl["H"]
    de, ate = a.de, a.ate if a.ate is not None else pl["quadros"]
    fontes, itens = pl["fontes"], pl["itens"]
    luts = {lid: (torch.from_numpy(np.fromfile(li["arq"], np.float32).reshape(li["n"], li["n"], li["n"], 3)).to(DEV), li["n"])
            for lid, li in pl["luts"].items()}
    esc = Escritor(pl, Path(a.saida))
    preto = torch.tensor([4096 / 65536, 0.5, 0.5], device=DEV)[:, None, None]
    leitores: dict[str, object] = {}
    t0 = time.time()

    def leitor(i, j):
        ch = f"{i}.{j}"
        if ch not in leitores:
            op = itens[i]["ops"][j]
            f = fontes[op["f"]]
            leitores[ch] = LeitorNV(f, op) if f["via"] == "hw" else LeitorFF(f, op)
        return leitores[ch]

    for n in range(de, ate):
        for i, it in enumerate(itens):
            if n < it["n0"] <= n + ANTES and it["n0"] < ate:
                for j, _ in enumerate(it["ops"]):
                    l = leitor(i, j)
                    if isinstance(l, LeitorNV) and not l.aberto:
                        l.abre(l.seg(l.alvo(0)))
                    elif isinstance(l, LeitorFF) and l.proc is None:
                        l.abre()
        ativos = [i for i, it in enumerate(itens) if it["n0"] <= n < it["n1"]]
        cob = [k for k, i in enumerate(ativos) if itens[i]["cobre"]]
        if cob:
            ativos = ativos[cob[-1]:]
        for k in list(leitores):
            i = int(k.split(".")[0])
            if not (itens[i]["n0"] - ANTES <= n < itens[i]["n1"]):
                leitores.pop(k).fecha()
        acc = preto.expand(3, H, W).clone()
        escalado = False
        for i in ativos:
            it = itens[i]
            k = n - it["n0"]
            for j, op in enumerate(it["ops"]):
                f = fontes[op["f"]]
                r = op["rect_q"][min(k, len(op["rect_q"]) - 1)] if "rect_q" in op else op["rect"]
                dx0, dy0, dw, dh = op["dst"]
                al = op["alfa_q"][min(k, len(op["alfa_q"]) - 1)] if "alfa_q" in op else 1.0
                if dw <= 0 or dh <= 0 or al <= 0:
                    continue
                modo = op["escala"]
                escalado |= modo != "nenhuma"
                if modo == "nenhuma":
                    bx, by, bx1, by1 = int(r[0]), int(r[1]), int(r[0]) + dw, int(r[1]) + dh
                else:
                    mx, my = int(math.ceil(3 * max(r[2] / dw, 1))) + 2, int(math.ceil(3 * max(r[3] / dh, 1))) + 2
                    bx, by = max(0, int(math.floor(r[0])) - mx), max(0, int(math.floor(r[1])) - my)
                    bx1, by1 = min(f["w"], int(math.ceil(r[0] + r[2])) + mx), min(f["h"], int(math.ceil(r[1] + r[3])) + my)
                q = leitor(i, j).quadro(k)
                cam = escala(desempacota(f, q, bx, by, bx1 - bx, by1 - by), r, bx, by, dw, dh, modo)
                cv = cam[:3].reshape(3, -1)
                if op.get("lut"):
                    L, nl = luts[op["lut"]]
                    col = lut_tetra(L, nl, cv)
                else:
                    m = torch.tensor(op["mat"], device=DEV)
                    col = m[:, :3] @ cv + m[:, 3:]
                col = col.view(3, dh, dw).clamp(0, 65535 / 65536)
                x1, y1, x2, y2 = max(dx0, 0), max(dy0, 0), min(dx0 + dw, W), min(dy0 + dh, H)
                if x2 <= x1 or y2 <= y1:
                    continue
                sub = col[:, y1 - dy0:y2 - dy0, x1 - dx0:x2 - dx0]
                aa = al * (cam[3:4, y1 - dy0:y2 - dy0, x1 - dx0:x2 - dx0].clamp(0, 1) if op.get("usa_alfa") else 1.0)
                acc[:, y1:y2, x1:x2] = acc[:, y1:y2, x1:x2] * (1 - aa) + sub * aa
        esc.escreve(acc, escalado)
        if (n - de) % 300 == 0 and n > de:
            print(f"[{de}-{ate}] {n - de}/{ate - de} {(n - de) / max(time.time() - t0, 1e-3):.1f} q/s", file=sys.stderr, flush=True)
    for l in leitores.values():
        l.fecha()
    esc.fecha()
    dt = time.time() - t0
    print(f"[{de}-{ate}] {ate - de} quadros em {dt:.1f} s ({(ate - de) / max(dt, 1e-3):.1f} q/s)")


if __name__ == "__main__":
    main()
