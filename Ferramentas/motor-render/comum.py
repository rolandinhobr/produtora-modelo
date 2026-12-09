"""Caminhos e erros comuns do motor de render. Tudo de cada máquina mora em .ferramentas/motor-render/ (fora do Git)."""
from __future__ import annotations

import os
import re
import sys
import unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent                       # a pasta da produtora
VERSAO = 1
NAS_MAC = "/Volumes/NAS ROLANDINHO"
NAS_PC = os.environ.get("MOTOR_NAS_PC") or r"\\<IP-DO-NAS>\NAS ROLANDINHO"
DRIVE_MAC = re.compile(r"^/Users/[^/]+/Library/CloudStorage/GoogleDrive-[^/]+/(?:Meu Drive|My Drive)/")
DRIVE_PC = os.environ.get("MOTOR_DRIVE_PC") or "G:\\Meu Drive\\"   # o Drive para computador do PC


def local(p: str) -> str:
    """Caminho do Mac valendo nesta máquina: no PC, o NAS vira o caminho de rede e o Google Drive vira o Drive do PC
    (o resto do disco do Mac é o espelho da Ponte, no mesmo caminho, em C:\\Users\\<pasta> do disco do sistema)."""
    if sys.platform == "win32" and str(p).replace("\\", "/").startswith(NAS_MAC):
        # o servidor guarda os nomes em NFC; o Mac pode ter escrito o caminho em NFD (o SMB do macOS, 30/10/2026)
        return NAS_PC + unicodedata.normalize("NFC", str(p).replace("\\", "/")[len(NAS_MAC):]).replace("/", "\\")
    m = DRIVE_MAC.match(str(p).replace("\\", "/")) if sys.platform == "win32" else None
    if m:  # o mesmo arquivo do Google Drive, lido pelo Drive do PC
        return DRIVE_PC + unicodedata.normalize("NFC", str(p).replace("\\", "/")[m.end():]).replace("/", "\\")
    if sys.platform == "win32" and str(p).replace("\\", "/").startswith("/Users/"):
        # caminho do Mac sem letra de disco: o Windows o completaria com o disco do processo, e a raiz do espelho
        # pode ser um link para outro disco. O espelho mora em C:\Users\<pasta> do disco do sistema.
        return os.environ.get("SystemDrive", "C:") + str(p).replace("/", "\\")
    return str(p)


FERR = Path(local(os.environ.get("MOTOR_RENDER_FERRAMENTAS") or str(RAIZ / ".ferramentas" / "motor-render")))
CACHE = FERR / "cache"


class MotorErro(Exception):
    """Linha do tempo ou bruto que o motor não consegue tratar (código de saída 2)."""


class DecisaoPendente(Exception):
    """Conversão que muda a imagem ou o som de forma visível e que a linha do tempo não decidiu (código de saída 3).
    O motor para e lista o que precisa ser decidido, com as opções e a chave a acrescentar."""

    def __init__(self, pendencias: list[dict]):
        self.pendencias = pendencias
        super().__init__(texto_pendencias(pendencias))


def texto_pendencias(pend: list[dict]) -> str:
    linhas = ["O motor parou: estas conversões mudam o resultado de forma visível (ou audível) e a linha do tempo não "
              "decidiu. Acrescente a decisão e rode de novo.", ""]
    for p in pend:
        linhas.append(f"- **{p['o_que']}** ({p['onde']})")
        linhas.append(f"  por quê: {p['por_que']}")
        linhas.append(f"  decida em: `{p['chave']}`; opções: {p['opcoes']}")
        if p.get("exemplo"):
            linhas.append(f"  exemplo: `{p['exemplo']}`")
    return "\n".join(linhas)
