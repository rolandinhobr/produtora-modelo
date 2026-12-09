#!/usr/bin/env python3
"""Margem: impede que trabalho pesado trave o computador principal (só Mac).

Quando o uso total de CPU passa do limite, pausa em pulsos curtos (SIGSTOP/SIGCONT, a cada 0,1 s) os processos de trabalho
mais pesados. Nada é encerrado: eles só andam mais devagar até sobrar folga. Apps em /Applications, o sistema e o Claude
ficam de fora. O PC que recebe tarefas pela Ponte não usa isto: lá pode ir no talo.

  margem ligar [--limite 80]    liga, inclusive a cada login
  margem desligar               desliga e solta tudo
  margem estado                 diz se está ligada e o limite
  margem rodar                  o vigia em si (quem chama é o sistema)
"""
import json, os, plistlib, re, signal, subprocess, sys, threading, time
from pathlib import Path

ROTULO = "br.produtora.margem"
PLIST = Path.home() / "Library/LaunchAgents" / f"{ROTULO}.plist"
CASA = Path.home() / ".local/state/margem"
CONFIG = CASA / "config.json"
PARADOS = CASA / "parados.json"
PADRAO = 80
FORA_PREFIXOS = ("/Applications/", "/System/", "/usr/libexec/", "/usr/sbin/", "/sbin/", "/Library/Apple/")
FORA_TEXTO = ("Application Support/Claude", "/Claude.app/", "/claude", "WindowServer", "/launchd", "/Library/LaunchDaemons")
MINIMO_PROCESSO = 30.0  # % de um núcleo: abaixo disso, o processo não é trabalho pesado
FATIA = 0.1


def limite():
    try:
        return int(json.loads(CONFIG.read_text())["limite"])
    except (OSError, ValueError, KeyError):
        return PADRAO


def uso_total():
    """Uso total da máquina, em %. `top` precisa de duas amostras: a primeira não vale."""
    saida = subprocess.run(["top", "-l", "2", "-s", "1", "-n", "0"], capture_output=True, text=True).stdout
    achados = re.findall(r"CPU usage:.*?([\d.]+)% idle", saida)
    return 100.0 - float(achados[-1]) if achados else 0.0


def pesados():
    saida = subprocess.run(["ps", "-A", "-o", "pid=,uid=,pcpu=,comm="], capture_output=True, text=True).stdout
    eu, uid, achados = os.getpid(), os.getuid(), []
    for linha in saida.splitlines():
        partes = linha.split(None, 3)
        if len(partes) < 4 or int(partes[1]) != uid or int(partes[0]) == eu:
            continue
        pid, _, cpu, comando = partes
        if float(cpu) < MINIMO_PROCESSO or comando.startswith(FORA_PREFIXOS) or any(t in comando for t in FORA_TEXTO):
            continue
        achados.append(int(pid))
    return achados


def sinal(pids, s):
    for pid in pids:
        try:
            os.kill(pid, s)
        except (ProcessLookupError, PermissionError):
            pass


def soltar_sobras():
    """Se o vigia morreu no meio de um pulso, solta quem ficou pausado."""
    try:
        sinal(json.loads(PARADOS.read_text()), signal.SIGCONT)
    except (OSError, ValueError):
        pass


def rodar():
    if sys.platform != "darwin":
        sys.exit("a margem é só para o Mac principal")
    CASA.mkdir(parents=True, exist_ok=True)
    soltar_sobras()
    estado = {"fracao": 0.0, "alvos": [], "fim": False}

    def sair(*_):
        estado["fim"] = True

    signal.signal(signal.SIGTERM, sair)
    signal.signal(signal.SIGINT, sair)

    def medir():
        while not estado["fim"]:
            uso, teto = uso_total(), limite()
            f = estado["fracao"]
            if uso > teto:
                f = min(0.9, f + max(0.05, (uso - teto) / 100))
            elif uso < teto - 8:
                f = max(0.0, f - 0.1)
            novos = pesados() if f > 0 else []
            alvos = sorted(set(novos) | (set(estado["alvos"]) if f > 0 else set()))
            alvos = [p for p in alvos if existe(p)]
            estado.update(fracao=f if alvos else 0.0, alvos=alvos)
            PARADOS.write_text(json.dumps(alvos))
            time.sleep(1)

    threading.Thread(target=medir, daemon=True).start()
    try:
        while not estado["fim"]:
            f, alvos = estado["fracao"], list(estado["alvos"])
            if f > 0 and alvos:
                sinal(alvos, signal.SIGSTOP)
                time.sleep(FATIA * f)
                sinal(alvos, signal.SIGCONT)
                time.sleep(FATIA * (1 - f))
            else:
                time.sleep(FATIA * 5)
    finally:
        sinal(estado["alvos"], signal.SIGCONT)
        PARADOS.write_text("[]")


def existe(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def dominio():
    return f"gui/{os.getuid()}"


def descarregar():
    subprocess.run(["launchctl", "bootout", f"{dominio()}/{ROTULO}"], capture_output=True)


def ligar(valor):
    if sys.platform != "darwin":
        sys.exit("a margem é só para o Mac principal; o PC que recebe tarefas pode usar tudo")
    if not 50 <= valor <= 95:
        sys.exit("use um limite entre 50 e 95")
    CASA.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps({"limite": valor}))
    python = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    PLIST.write_bytes(plistlib.dumps({
        "Label": ROTULO, "ProgramArguments": [python, str(Path(__file__).resolve()), "rodar"],
        "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 5, "ProcessType": "Interactive",
    }))
    descarregar()
    r = subprocess.run(["launchctl", "bootstrap", dominio(), str(PLIST)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"não consegui ligar: {r.stderr.strip()}")
    print(f"margem ligada: limite de {valor}% neste computador")


def desligar():
    descarregar()
    PLIST.unlink(missing_ok=True)
    print("margem desligada")


def mostrar():
    ativa = subprocess.run(["launchctl", "print", f"{dominio()}/{ROTULO}"], capture_output=True).returncode == 0
    print(f"margem {'ligada' if ativa else 'desligada'}: limite de {limite()}%")


def main(a):
    if not a:
        sys.exit(__doc__)
    if a[0] == "ligar":
        ligar(int(a[a.index("--limite") + 1]) if "--limite" in a else limite())
    elif a[0] == "desligar":
        desligar()
    elif a[0] == "estado":
        mostrar()
    elif a[0] == "rodar":
        rodar()
    else:
        sys.exit(__doc__)


main(sys.argv[1:])
