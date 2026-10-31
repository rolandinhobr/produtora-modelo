#!/usr/bin/env python3
"""NAS da Produtora: rotina mensal de limpeza e passagem do trabalho/ na aprovação.

Regra em `Gestão de Arquivos/CLAUDE.md` (Padrão, passos 5 e 6) e passo a passo em `ROTINA.md`, aqui ao lado.

    nas.py estado                                   tarefa do Cloud Sync, espaço, tamanho de ACERVO e BANCADA
    nas.py candidatos [--dias 30]                   o que está parado no ACERVO; grava o plano do mês
    nas.py conferir --plano P [--itens 1,3]         confere no Drive, arquivo por arquivo (tamanho e md5)
    nas.py limpar --plano P --itens 1,3 --sim       move para a Lixeira do NAS o que o dono aprovou e foi conferido
    nas.py aprovar "<Projetos/.../EDIÇÃO/<ENTREGA>>"  passa o trabalho/ da BANCADA ao ACERVO e troca o atalho
    nas.py repetidas                                pasta ou arquivo repetido no Drive, e qual cópia o NAS usa

Nada aqui apaga: o que sai do ACERVO vai para `#recycle` do compartilhamento, no mesmo caminho.
"""
import argparse, datetime, json, os, re, subprocess, sys, unicodedata
from pathlib import Path

NAS = "rolandinho@<IP-DO-NAS>"
TAREFA = 22                                    # Cloud Sync: ACERVO -> Drive/TRABALHO/PRODUTORA ROLANDINHO
VOL = "/volume1/NAS ROLANDINHO"
RAIZ_NAS = VOL + "/PRODUTORA ROLANDINHO"       # no NAS (SSH)
RAIZ_MAC = "/Volumes/NAS ROLANDINHO/PRODUTORA ROLANDINHO"
LIXEIRA = VOL + "/#recycle/PRODUTORA ROLANDINHO"
PRODUTORA = Path(__file__).resolve().parents[2]
PROJETOS = PRODUTORA / "Projetos"
DRIVE = Path.home() / "Library/CloudStorage/GoogleDrive-<SEU-EMAIL-DO-DRIVE>/Meu Drive/TRABALHO/PRODUTORA ROLANDINHO"
PLANOS = PRODUTORA / "Gestão de Arquivos" / "rotina-nas"
MIDIA = ("BRUTOS", "ARTE", "ROTEIRO", "[COMPARTILHADO] ENTREGAS")

# Roda no NAS (python3 do DSM). Lê o registro do Cloud Sync numa cópia, nunca no original.
REMOTO = r'''
import json, os, shutil, sqlite3, subprocess, sys, tempfile, time
a = json.loads(sys.argv[1]); RAIZ = a["raiz"]; ACERVO = RAIZ + "/ACERVO"
IGNORA = (".DS_Store", "Thumbs.db", "desktop.ini")
def ignora(nome): return nome in IGNORA or nome.startswith("._") or nome.endswith("@SynoEAStream")
def arquivos(base):
    for d, ds, fs in os.walk(base):
        ds[:] = [x for x in ds if x not in ("@eaDir", "#recycle")]
        for f in fs:
            p = os.path.join(d, f)
            if not ignora(f) and not os.path.islink(p): yield p
def tarefa():
    t = tempfile.mkdtemp(); src = "/volume1/@cloudsync/db/config.sqlite"
    for x in ("", "-wal", "-shm"):
        if os.path.exists(src + x): shutil.copy(src + x, t)
    c = sqlite3.connect(os.path.join(t, "config.sqlite"))
    r = c.execute("select share_name, sync_folder, server_folder_path, sync_direction, status from session_table where id=?", (a["tarefa"],)).fetchone()
    shutil.rmtree(t); return r
def registro():
    t = tempfile.mkdtemp(); src = "/volume1/@cloudsync/session/%d/event-db.sqlite" % a["tarefa"]
    for x in ("", "-wal", "-shm"):
        if os.path.exists(src + x): shutil.copy(src + x, t)
    c = sqlite3.connect(os.path.join(t, "event-db.sqlite"))
    reg = {p: (s, h, i) for p, s, h, i in c.execute("select path, file_size, file_hash, file_id from event_info where file_type=0 and is_exist=1")}
    shutil.rmtree(t); return reg
out = {}
if a["acao"] == "estado":
    out["tarefa"] = tarefa()
    out["df"] = subprocess.run(["df", "-h", "/volume1"], capture_output=True, text=True).stdout.splitlines()[-1]
    out["du"] = subprocess.run(["du", "-sh", ACERVO, RAIZ + "/BANCADA"], capture_output=True, text=True).stdout
elif a["acao"] == "candidatos":
    agora = time.time(); itens = []
    for proj in sorted(os.listdir(ACERVO)):
        for ano in sorted(os.listdir(os.path.join(ACERVO, proj))) if os.path.isdir(os.path.join(ACERVO, proj)) else []:
            for fr in sorted(os.listdir(os.path.join(ACERVO, proj, ano))) if os.path.isdir(os.path.join(ACERVO, proj, ano)) else []:
                base = os.path.join(ACERVO, proj, ano, fr)
                if not os.path.isdir(base): continue
                unidades = [os.path.join(base, m) for m in a["midia"] if os.path.isdir(os.path.join(base, m))]
                ed = os.path.join(base, "EDIÇÃO")
                if os.path.isdir(ed): unidades += [os.path.join(ed, e) for e in sorted(os.listdir(ed)) if os.path.isdir(os.path.join(ed, e)) and e != "@eaDir"]
                for u in unidades:
                    n, tam, ult = 0, 0, 0
                    for p in arquivos(u):
                        st = os.stat(p); n += 1; tam += st.st_size; ult = max(ult, st.st_mtime)
                    if n and agora - ult >= a["dias"] * 86400:
                        itens.append({"rel": os.path.relpath(u, ACERVO), "arquivos": n, "bytes": tam, "ultima": ult})
    out["itens"] = itens
elif a["acao"] == "conferir":
    t = tarefa(); out["tarefa"] = t; reg = registro(); res = {}
    for rel in a["itens"]:
        falhas, n = [], 0
        for p in arquivos(os.path.join(ACERVO, rel)):
            n += 1; chave = "/" + os.path.relpath(p, ACERVO); r = reg.get(chave); tam = os.path.getsize(p)
            if not r: falhas.append([chave, "não está no registro do Cloud Sync"]); continue
            if r[0] != tam: falhas.append([chave, "tamanho %s no Drive, %s no NAS" % (r[0], tam)]); continue
            if not r[2]: falhas.append([chave, "sem id no Drive"]); continue
            md5 = subprocess.run(["md5sum", p], capture_output=True, text=True).stdout.split(" ")[0]
            if md5 != r[1]: falhas.append([chave, "md5 diferente do Drive"])
            if len(falhas) > 20: break
        res[rel] = {"arquivos": n, "falhas": falhas}
    out["res"] = res
elif a["acao"] == "limpar":
    feitos = []
    for rel in a["itens"]:
        src = os.path.join(ACERVO, rel); dst = os.path.join(a["lixeira"], "ACERVO", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst): dst += time.strftime("_%Y%m%d-%H%M%S")
        os.rename(src, dst); feitos.append([rel, dst])
    out["feitos"] = feitos
elif a["acao"] == "ids":
    t = tempfile.mkdtemp(); src = "/volume1/@cloudsync/session/%d/event-db.sqlite" % a["tarefa"]
    for x in ("", "-wal", "-shm"):
        if os.path.exists(src + x): shutil.copy(src + x, t)
    c = sqlite3.connect(os.path.join(t, "event-db.sqlite"))
    out["ids"] = [i for (i,) in c.execute("select file_id from event_info where is_exist=1 and file_id != ''")]
    shutil.rmtree(t)
elif a["acao"] == "aprovar":
    src = os.path.join(RAIZ, "BANCADA", a["rel"]); dst = os.path.join(ACERVO, a["rel"])
    if not os.path.isdir(src): out["erro"] = "não há trabalho/ na BANCADA: " + src
    elif os.path.exists(dst): out["erro"] = "já existe no ACERVO: " + dst
    else:
        os.makedirs(os.path.dirname(dst), exist_ok=True); os.rename(src, dst); out["ok"] = dst
print(json.dumps(out, ensure_ascii=False))
'''


def remoto(acao, **kw):
    arg = json.dumps(dict(acao=acao, raiz=RAIZ_NAS, tarefa=TAREFA, midia=MIDIA, lixeira=LIXEIRA, **kw), ensure_ascii=False)
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", NAS, "python3 - " + sh(arg)], input=REMOTO,
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("erro no NAS: " + r.stderr.strip()[-800:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def sh(s):
    return "'" + s.replace("'", "'\\''") + "'"


def checar_tarefa(t):
    """A limpeza só é segura com a tarefa 22 em 'só envio, sem apagar no destino' (sync_direction 4)."""
    share, pasta, remota, direcao, _ = t
    ok = (share, pasta, remota, direcao) == ("NAS ROLANDINHO", "/PRODUTORA ROLANDINHO/ACERVO",
                                             "/TRABALHO/PRODUTORA ROLANDINHO", 4)
    if not ok:
        sys.exit("PARE: a tarefa %d do Cloud Sync não está como deveria (%s). Apagar do NAS poderia apagar do Drive. "
                 "Mostre ao dono antes de qualquer coisa." % (TAREFA, t))


def gb(b):
    return "%.1f GB" % (b / 1e9)


def estado_entrega(rel):
    """Primeiras linhas do ENTREGA.md que falam de estado (aprovado, publicado, entregue)."""
    f = PROJETOS / rel / "ENTREGA.md"
    if not f.exists():
        return "sem ENTREGA.md" if "/EDIÇÃO/" in "/" + rel else "pasta de mídia da frente"
    linhas = [l.strip() for l in f.read_text(errors="ignore").splitlines()
              if re.search(r"(?i)estado|status|aprovad|publicad|entregue|vfinal", l)]
    return " · ".join(linhas[:2])[:200] or "ENTREGA.md sem estado escrito"


def cmd_estado(a):
    o = remoto("estado")
    print("tarefa %d:" % TAREFA, o["tarefa"])
    checar_tarefa(o["tarefa"])
    print("tarefa ok: só envio, sem apagar no destino")
    print(o["df"]); print(o["du"])


def cmd_candidatos(a):
    o = remoto("candidatos", dias=a.dias)
    itens = []
    for k, it in enumerate(sorted(o["itens"], key=lambda x: -x["bytes"]), 1):
        it.update(n=k, estado=estado_entrega(it["rel"]), aprovado_pelo_bruno=False)
        itens.append(it)
    PLANOS.mkdir(parents=True, exist_ok=True)
    plano = PLANOS / ("%s.json" % datetime.date.today().isoformat())
    plano.write_text(json.dumps({"dias": a.dias, "itens": itens}, ensure_ascii=False, indent=1))
    print("plano: %s" % plano)
    for it in itens:
        print("%3d. %-9s %6d arq.  parado desde %s  %s\n      %s" % (
            it["n"], gb(it["bytes"]), it["arquivos"], datetime.date.fromtimestamp(it["ultima"]), it["rel"], it["estado"]))
    print("total: %s em %d itens" % (gb(sum(i["bytes"] for i in itens)), len(itens)))


def carregar(p):
    return json.loads(Path(p).read_text())


def escolhidos(plano, itens):
    ns = {int(x) for x in itens.split(",")} if itens else {i["n"] for i in plano["itens"]}
    return [i for i in plano["itens"] if i["n"] in ns]


def cmd_conferir(a):
    plano = carregar(a.plano)
    alvo = escolhidos(plano, a.itens)
    o = remoto("conferir", itens=[i["rel"] for i in alvo])
    checar_tarefa(o["tarefa"])
    for i in alvo:
        r = o["res"][i["rel"]]
        i["conferido"] = not r["falhas"] and r["arquivos"] > 0
        i["conferido_em"] = datetime.datetime.now().isoformat(timespec="seconds")
        i["falhas"] = r["falhas"][:20]
        print("%3d. %s  %s (%d arquivos)" % (i["n"], "CONFERIDO" if i["conferido"] else "FALHOU   ", i["rel"], r["arquivos"]))
        for f in r["falhas"][:5]:
            print("        %s: %s" % (f[0], f[1]))
    Path(a.plano).write_text(json.dumps(plano, ensure_ascii=False, indent=1))


def repor_atalhos(rel):
    """Atalhos de Projetos/ que apontavam para o ACERVO/<rel> passam a apontar para a mesma pasta no Drive."""
    alvo_nas = RAIZ_MAC + "/ACERVO/" + rel
    trocados = []
    for d, ds, fs in os.walk(PROJETOS):
        for nome in ds + fs:
            p = Path(d) / nome
            if not p.is_symlink():
                continue
            t = unicodedata.normalize("NFC", os.readlink(p))
            if t == alvo_nas or t.startswith(alvo_nas + "/"):
                novo = str(DRIVE / t[len(RAIZ_MAC + "/ACERVO/"):])
                subprocess.run(["ln", "-shf", novo, str(p)], check=True)
                trocados.append(str(p.relative_to(PRODUTORA)))
        ds[:] = [x for x in ds if not (Path(d) / x).is_symlink() and x not in (".git", "node_modules", ".venv")]
    return trocados


def cmd_limpar(a):
    if not a.sim:
        sys.exit("limpar só com --sim, depois do sim do dono item por item")
    plano = carregar(a.plano)
    alvo = escolhidos(plano, a.itens)
    ruins = [i["n"] for i in alvo if not i.get("conferido")]
    if ruins:
        sys.exit("itens sem conferência ok: %s (rode conferir antes)" % ruins)
    checar_tarefa(remoto("estado")["tarefa"])
    o = remoto("limpar", itens=[i["rel"] for i in alvo])
    for rel, dst in o["feitos"]:
        print("Lixeira do NAS: %s -> %s" % (rel, dst))
        for t in repor_atalhos(rel):
            print("   atalho agora aponta para o Drive: %s" % t)
    for i in alvo:
        i["aprovado_pelo_bruno"] = True
        i["limpo_em"] = datetime.datetime.now().isoformat(timespec="seconds")
    Path(a.plano).write_text(json.dumps(plano, ensure_ascii=False, indent=1))


def cmd_aprovar(a):
    ent = Path(a.entrega).resolve() if not Path(a.entrega).is_symlink() else Path(a.entrega).absolute()
    rel = str(ent.relative_to(PROJETOS))
    link = ent / "trabalho"
    if not link.is_symlink() or not unicodedata.normalize("NFC", os.readlink(link)).startswith(RAIZ_MAC + "/BANCADA/"):
        sys.exit("o trabalho/ desta entrega não é um atalho para a BANCADA: %s" % link)
    o = remoto("aprovar", rel=rel + "/trabalho")
    if "erro" in o:
        sys.exit(o["erro"])
    # destino em NFD: o cliente SMB do Mac nem sempre acha o nome acentuado em NFC (nas-renovar.py)
    subprocess.run(["ln", "-shf", unicodedata.normalize("NFD", RAIZ_MAC + "/ACERVO/" + rel + "/trabalho"), str(link)], check=True)
    print("trabalho/ passou ao ACERVO (sobe para o Drive): %s" % o["ok"])


def _pb(b):
    """Campos de primeiro nível de um protobuf (o índice do Drive guarda o nome real no campo 3)."""
    def v(i):
        n = s = 0
        while True:
            c = b[i]; i += 1; n |= (c & 0x7f) << s; s += 7
            if c < 128: return n, i
    i, out = 0, {}
    try:
        while i < len(b):
            k, i = v(i); f, w = k >> 3, k & 7
            if w == 0: x, i = v(i)
            elif w == 2: l, i = v(i); x = b[i:i + l]; i += l
            elif w == 1: x = b[i:i + 8]; i += 8
            elif w == 5: x = b[i:i + 4]; i += 4
            else: break
            out.setdefault(f, x)
    except IndexError:
        pass
    return out


def cmd_repetidas(a):
    """Nome repetido na mesma pasta do Drive da Produtora, ou pasta "X 2" ao lado de "X". Lê uma cópia do índice local do Drive, sem
    varrer o Drive, e marca qual cópia o NAS usa (está no registro da tarefa 22). Só lista: quem decide é o dono."""
    import collections, shutil, sqlite3, tempfile
    base = Path.home() / "Library/Application Support/Google/DriveFS"
    dbs = sorted(base.glob("*/metadata_sqlite_db"), key=lambda p: p.stat().st_size)
    if not dbs:
        sys.exit("índice do Drive não encontrado em " + str(base))
    t = tempfile.mkdtemp()
    for x in ("", "-wal", "-shm"):
        if Path(str(dbs[-1]) + x).exists(): shutil.copy(str(dbs[-1]) + x, t)
    db = sqlite3.connect(os.path.join(t, "metadata_sqlite_db")); db.text_factory = bytes
    it = {}
    for s, i, p, pasta, tam in db.execute("select stable_id, id, proto, is_folder, file_size from items "
                                          "where trashed=0 and is_tombstone=0"):
        nome = _pb(p).get(3, b"").decode("utf-8", "replace")
        it[s] = (i.decode(), unicodedata.normalize("NFC", nome), pasta, tam or 0)
    filhos = collections.defaultdict(list)
    for c, p in db.execute("select item_stable_id, parent_stable_id from stable_parents"):
        if c in it: filhos[p].append(c)
    shutil.rmtree(t)
    pai = {c: p for p, cs in filhos.items() for c in cs}
    nas = set(remoto("ids")["ids"])

    def caminho(s):
        n = []
        while s in it: n.append(it[s][1]); s = pai.get(s)
        return "/".join(reversed(n)).split("PRODUTORA ROLANDINHO/", 1)[-1]

    def conta(s):
        if not it[s][2]: return 1, it[s][3]
        f = b = 0; pilha = [s]
        while pilha:
            for k in filhos[pilha.pop()]:
                if it[k][2]: pilha.append(k)
                else: f += 1; b += it[k][3]
        return f, b
    raiz = [s for s, v in it.items() if v[1] == "PRODUTORA ROLANDINHO" and it.get(pai.get(s), ("", ""))[1] == "TRABALHO"]
    pilha, grupos = list(raiz), []
    while pilha:
        s = pilha.pop(); g = collections.defaultdict(list)
        for k in filhos[s]:
            g[it[k][1]].append(k)
            if it[k][2]: pilha.append(k)
        for nome, ks in g.items():
            if len(ks) > 1: grupos.append((s, nome, ks))
            m = re.fullmatch(r"(.+?) (\d+|\(\d+\))", nome)
            if m and m.group(1) in g and all(it[k][2] for k in ks + g[m.group(1)]):
                grupos.append((s, m.group(1) + " / " + nome, g[m.group(1)] + ks))
    for s, nome, ks in grupos:
        print("%s/%s" % (caminho(s), nome))
        for k in ks:
            f, b = conta(k)
            print("   %-34s %-14s %4d arq %8.1f MB  %s" % (it[k][0], it[k][1][:14], f, b / 1e6,
                                                         "usada pelo NAS" if it[k][0] in nas else "fora do NAS"))
    print("%d repetição(ões) no Drive da Produtora%s" % (len(grupos), "" if grupos else ": nada a fazer"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("estado")
    c = sub.add_parser("candidatos"); c.add_argument("--dias", type=int, default=30)
    c = sub.add_parser("conferir"); c.add_argument("--plano", required=True); c.add_argument("--itens")
    c = sub.add_parser("limpar"); c.add_argument("--plano", required=True); c.add_argument("--itens", required=True)
    c.add_argument("--sim", action="store_true")
    c = sub.add_parser("aprovar"); c.add_argument("entrega")
    sub.add_parser("repetidas")
    a = ap.parse_args()
    {"estado": cmd_estado, "candidatos": cmd_candidatos, "conferir": cmd_conferir, "limpar": cmd_limpar,
     "aprovar": cmd_aprovar, "repetidas": cmd_repetidas}[a.cmd](a)


if __name__ == "__main__":
    main()
