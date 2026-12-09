#!/usr/bin/env python3
"""NAS da Produtora: rotina mensal de limpeza e passagem do trabalho/ na aprovação.

Regra em `Gestão de Arquivos/CLAUDE.md` (Padrão, passos 5 e 6) e passo a passo em `ROTINA.md`, aqui ao lado.

    nas.py estado                                   tarefa do Cloud Sync, espaço, tamanho de ACERVO e BANCADA
    nas.py candidatos [--dias 30]                   o que está parado no ACERVO; grava o plano do mês
    nas.py conferir --plano P [--itens 1,3]         confere no Drive, arquivo por arquivo (tamanho e md5)
    nas.py limpar --plano P --itens 1,3 --sim       move para a Lixeira do NAS o que o dono aprovou e foi conferido
    nas.py aprovar "<Projetos/.../EDIÇÃO/<ENTREGA>>"  passa o trabalho/ da BANCADA ao ACERVO e troca o atalho
    nas.py repetidas                                pasta ou arquivo repetido no Drive, e qual cópia o NAS usa
    nas.py auto [--executar]                        o fluxo inteiro, sem perguntas (sem --executar só simula)
    nas.py purgar [--executar]                      esvazia a Lixeira da Produtora e da Ponte (o que entrou há 7 dias ou mais)

O que sai do ACERVO vai para `#recycle`, e só depois de conferido no Drive. A Lixeira é decisão já tomada: `purgar` a esvazia.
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
def mexida_pastas(base):
    m = 0
    for d, ds, fs in os.walk(base):
        ds[:] = [x for x in ds if x != "@eaDir"]
        try: m = max(m, os.stat(d).st_mtime)
        except OSError: pass
    return m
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
                    ult = max(ult, mexida_pastas(u))
                    if n and agora - ult >= a["dias"] * 86400:
                        itens.append({"rel": os.path.relpath(u, ACERVO), "arquivos": n, "bytes": tam, "ultima": ult})
    out["itens"] = itens
elif a["acao"] == "conferir":
    t = tarefa(); out["tarefa"] = t; reg = registro(); res = {}
    for rel in a["itens"]:
        falhas, n, sem = [], 0, []
        for p in arquivos(os.path.join(ACERVO, rel)):
            n += 1; chave = "/" + os.path.relpath(p, ACERVO); r = reg.get(chave); tam = os.path.getsize(p)
            if not r or not r[2]:
                # arquivo que já estava no Drive antes do NAS não entra no registro: confere-se direto no Drive
                md5 = subprocess.run(["md5sum", p], capture_output=True, text=True).stdout.split(" ")[0]
                sem.append([chave, tam, md5]); continue
            if r[0] != tam: falhas.append([chave, "tamanho %s no Drive, %s no NAS" % (r[0], tam)]); continue
            if not r[2]: falhas.append([chave, "sem id no Drive"]); continue
            md5 = subprocess.run(["md5sum", p], capture_output=True, text=True).stdout.split(" ")[0]
            if md5 != r[1]: falhas.append([chave, "md5 diferente do Drive"])
            if len(falhas) > 20: break
        res[rel] = {"arquivos": n, "falhas": falhas, "sem_registro": sem}
    out["res"] = res
elif a["acao"] == "limpar":
    feitos = []
    for rel in a["itens"]:
        src = os.path.join(ACERVO, rel); dst = os.path.join(a["lixeira"], "ACERVO", rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst): dst += time.strftime("_%Y%m%d-%H%M%S")
        os.rename(src, dst); feitos.append([rel, dst])
    out["feitos"] = feitos
elif a["acao"] == "purgar":
    # A Lixeira é decisão já tomada (aprovação, migração, limpeza): esvazia tudo. Só não pega o que entrou há menos de
    # a["janela"] horas, para não atropelar uma sessão no meio de uma limpeza. Livro-razão diz quando cada arquivo entrou.
    agora = time.time(); livro_p = RAIZ + "/.lixeira-visto.json"
    livro = {}
    if os.path.exists(livro_p):
        t = open(livro_p).read()
        try: livro = json.loads(t)
        except ValueError:
            # Livro cortado no meio da gravação (disco cheio, 21/11/2026): aproveita as entradas inteiras. O que se
            # perdeu conta como recém-chegado e espera mais uma janela.
            try: livro = json.loads(t.rstrip().rstrip(",") + "}")
            except ValueError:
                i = t.rfind(', "')
                while i > 0:
                    try: livro = json.loads(t[:i] + "}"); break
                    except ValueError: i = t.rfind(', "', 0, i)
        del t
    livro = {(k if k.startswith("/") else a["lixeiras"][0] + "/" + k): v for k, v in livro.items()}  # livro de 15/11 era relativo
    novo = {}; apagar = []; seg = [0, 0]; por = {}; imp = []
    def importante(p):
        x = "/" + p.lower()
        projeto = x.rsplit(".", 1)[-1] in ("drp", "drt", "prproj", "aep", "fcpxml", "otio", "blend")
        if "/trabalho/" in x or "/#recycle/produtora rolandinho/bancada/" in x:
            return projeto          # dentro de trabalho/ e na BANCADA, só arquivo de projeto; "saida" ali é intermediário
        return projeto or any(m in x for m in ("/[compartilhado] entregas/", "/saida/", "/brutos/", "/roteiro/"))
    for raiz in a["lixeiras"]:
        if not os.path.isdir(raiz): continue
        for d, ds, fs in os.walk(raiz):
            ds[:] = [x for x in ds if x != "@eaDir"]
            for f in fs:
                p = os.path.join(d, f)
                if os.path.islink(p): continue
                try: st = os.stat(p); tam = st.st_size
                except OSError: continue
                # fora do livro (o livro ficou sem gravar de 21/11 a 01/12/2026, com o disco cheio): vale a data em
                # que o arquivo mudou de lugar no disco (ctime), e não "agora", senão a Lixeira nunca esvazia
                visto = livro.get(p, min(agora, st.st_ctime)); novo[p] = visto
                if p in a.get("manter", []): continue
                if agora - visto < a["janela"] * 3600:
                    seg[0] += 1; seg[1] += tam; continue
                if importante(p): imp.append([p, tam])
                apagar.append(p); k = "/".join(os.path.relpath(p, os.path.dirname(raiz)).split("/")[:5])
                x = por.setdefault(k, [0, 0]); x[0] += 1; x[1] += tam
    n = 0
    if a["executar"]:
        for p in apagar:
            try: os.remove(p); n += 1; novo.pop(p, None)
            except OSError: pass
        for raiz in a["lixeiras"]:
            for d, ds, fs in os.walk(raiz, topdown=False):
                if d != raiz and not [x for x in os.listdir(d) if x != "@eaDir"]:
                    shutil.rmtree(d, ignore_errors=True)
    try:
        # Grava ao lado e troca: com o disco cheio a gravação falha e o livro antigo fica inteiro.
        with open(livro_p + ".tmp", "w") as f: json.dump(novo, f)
        os.replace(livro_p + ".tmp", livro_p)
    except OSError:
        out["livro"] = "não gravou (disco cheio?); o livro antigo ficou"
    out.update(importantes=imp, apagar=[len(apagar), sum(v[1] for v in por.values())], apagados=n, recente=seg,
               por=sorted(([k] + v for k, v in por.items()), key=lambda x: -x[2])[:40])
elif a["acao"] == "saude":
    # O que está no ACERVO há mais de 48 h tem que estar no Drive (registro do Cloud Sync, mesmo tamanho).
    reg = registro(); out["tarefa"] = tarefa(); agora = time.time(); falta = [0, 0]; ex = []
    for p in arquivos(ACERVO):
        st = os.stat(p)
        if agora - st.st_mtime < 48 * 3600: continue
        r = reg.get("/" + os.path.relpath(p, ACERVO))
        if not r or r[0] != st.st_size:
            falta[0] += 1; falta[1] += st.st_size
            if len(ex) < 20000: ex.append([os.path.relpath(p, ACERVO), st.st_size])
    out.update(falta=falta, exemplos=ex)
elif a["acao"] == "resgatar":
    # Volta ao ACERVO, em _RESGATE DA LIXEIRA, mesmo caminho; o Cloud Sync sobe ao Drive e a limpeza normal tira do NAS.
    base = ACERVO + "/_RESGATE DA LIXEIRA"; feitos, falhou = [], []
    for p in a["itens"]:
        dst = os.path.join(base, os.path.relpath(p, os.path.dirname(a["lixeira"])))
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(dst): dst += time.strftime("_%Y%m%d-%H%M%S")
            os.rename(p, dst); feitos.append(p)
        except OSError as e:
            falhou.append([p, str(e)])
    out.update(feitos=feitos, falhou=falhou)
elif a["acao"] == "reenviar":
    # Toca o arquivo (mtime = agora): o Cloud Sync vê a mudança e sobe de novo.
    feitos = []
    for rel in a["itens"]:
        p = os.path.join(ACERVO, rel)
        if os.path.isfile(p): os.utime(p, None); feitos.append(rel)
    out["feitos"] = feitos
elif a["acao"] == "bancada":
    # Unidades da BANCADA (cada trabalho/ e cada pasta de _SEM PROJETO) e há quanto tempo ninguém mexe.
    B = RAIZ + "/BANCADA"; agora = time.time(); itens = []
    def unidade(u):
        n, tam, ult = 0, 0, mexida_pastas(u)
        for p in arquivos(u):
            st = os.stat(p); n += 1; tam += st.st_size; ult = max(ult, st.st_mtime)
        itens.append({"rel": os.path.relpath(u, B), "arquivos": n, "bytes": tam, "ultima": ult})
    for d, ds, fs in os.walk(B):
        ds[:] = [x for x in ds if x != "@eaDir"]
        if os.path.basename(d) == "trabalho": unidade(d); ds[:] = []
        elif os.path.relpath(d, B) == "_SEM PROJETO":
            for x in ds: unidade(os.path.join(d, x))
            ds[:] = []
    out["itens"] = itens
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


# Os argumentos vão pelo stdin, na primeira linha, e o script logo depois. Em 05/12/2026 a lista de 19.999 arquivos do
# reenvio ia na linha de comando do ssh e estourava o ARG_MAX do Mac (E2BIG); o Python mostrava "Permission denied:
# 'ssh'" porque uma pasta ilegível do PATH (cryptexd) dá EACCES antes e esse erro é o que ele reporta.
BOOT = "import sys; a = sys.stdin.readline(); src = sys.stdin.read(); sys.argv = ['remoto', a]; exec(compile(src, 'remoto', 'exec'))"


class ErroNAS(SystemExit):
    pass


def remoto(acao, **kw):
    arg = json.dumps(dict(acao=acao, raiz=RAIZ_NAS, tarefa=TAREFA, midia=MIDIA, lixeira=LIXEIRA, **kw), ensure_ascii=True)
    r = subprocess.run(["/usr/bin/ssh", "-o", "BatchMode=yes", NAS, "python3 -c " + sh(BOOT)], input=arg + "\n" + REMOTO,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise ErroNAS("erro no NAS (%s): %s" % (acao, r.stderr.strip()[-800:]))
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
        for chave, tam, md5 in r.get("sem_registro", []):
            d = no_drive(chave.lstrip("/"))
            if not d or d[0] != tam or (d[1] and d[1] != md5):
                r["falhas"].append([chave, "não está no Drive com o mesmo tamanho e md5"])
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


LIXEIRAS = [LIXEIRA, VOL + "/#recycle/PONTE"]


def trocar_atalhos(de, para):
    """Atalhos de Projetos/ que apontam para `de` (ou dentro dele) passam a apontar para `para` (em NFD)."""
    feitos = []
    for d, ds, fs in os.walk(PROJETOS):
        for nome in ds + fs:
            p = Path(d) / nome
            if not p.is_symlink(): continue
            t = unicodedata.normalize("NFC", os.readlink(p))
            if t == de or t.startswith(de + "/"):
                subprocess.run(["ln", "-shf", unicodedata.normalize("NFD", para + t[len(de):]), str(p)], check=True)
                feitos.append(str(p.relative_to(PRODUTORA)))
        ds[:] = [x for x in ds if not (Path(d) / x).is_symlink() and x not in (".git", "node_modules", ".venv")]
    return feitos


DRIVE_RCLONE = "gdrive:TRABALHO/PRODUTORA ROLANDINHO"
RESGATE = DRIVE_RCLONE + "/_RESGATE DA LIXEIRA"
_pastas_drive = {}


def no_drive(rel):
    """{nome: (tamanho, md5)} da pasta do Drive que guardaria ACERVO/<rel>; lê cada pasta uma vez, pela API."""
    pasta, nome = os.path.split(unicodedata.normalize("NFC", rel)); pasta = unicodedata.normalize("NFC", pasta)
    if pasta not in _pastas_drive:
        r = subprocess.run(["rclone", "lsjson", "--files-only", "--hash", "--hash-type", "md5", DRIVE_RCLONE + "/" + pasta],
                           capture_output=True, text=True)
        try:
            _pastas_drive[pasta] = {unicodedata.normalize("NFC", x["Name"]): (x["Size"], (x.get("Hashes") or {}).get("md5"))
                                    for x in json.loads(r.stdout or "[]")}
        except ValueError:
            _pastas_drive[pasta] = {}
    return _pastas_drive[pasta].get(unicodedata.normalize("NFC", nome))


def resgatar(importantes):
    """Final, bruto ou projeto que vai sair da Lixeira e não está no Drive volta ao ACERVO em _RESGATE DA LIXEIRA
    (o Cloud Sync sobe; o rclone daqui só lê o Drive). Devolve (já no Drive, resgatados, falhou)."""
    lix_acervo = LIXEIRA + "/ACERVO/"; ja, mover = 0, []
    for p, tam in importantes:
        if p.startswith(lix_acervo):
            d = no_drive(p[len(lix_acervo):])
            if d and d[0] == tam: ja += 1; continue
        mover.append([p, tam])
    if not mover:
        return ja, [], []
    r = remoto("resgatar", itens=[p for p, _ in mover])
    tam = dict((p, t) for p, t in mover)
    return ja, [[p, tam[p]] for p in r["feitos"]], [[p, tam[p]] for p, _ in r["falhou"]]

def dia(t):
    return datetime.date.fromtimestamp(t).strftime("%d/%m")


def cmd_purgar(a, rel=None):
    """Esvazia a Lixeira da Produtora (e a da Ponte). Sem --executar só simula."""
    o = remoto("purgar", lixeiras=LIXEIRAS, janela=a.janela, executar=False)
    ja, feitos, falhou = resgatar(o["importantes"]) if a.executar else (0, [], [])
    if a.executar:
        o = remoto("purgar", lixeiras=LIXEIRAS, janela=a.janela, executar=True, manter=[p for p, _ in falhou])
    print("finais/brutos/projetos na saída da Lixeira: %d (já no Drive %d, resgatados %d, ficaram %d)" % (
        len(o["importantes"]), ja, len(feitos), len(falhou)))
    print("%s: %d arquivos, %s" % ("APAGADO DA LIXEIRA" if a.executar else "apagaria da Lixeira", o["apagar"][0], gb(o["apagar"][1])))
    print("  fica para a próxima rodada (entrou há menos de %d h): %d arquivos, %s" % (a.janela, o["recente"][0], gb(o["recente"][1])))
    for k, n, b in o["por"][:15]:
        print("   %9s  %6d arq  %s" % (gb(b), n, k))
    if rel is not None:
        rel += ["", "## Lixeira esvaziada", "",
                "%s: %d arquivos, %s (fica para a próxima: %s, entrou há menos de %d h)." % (
                    "Apagado" if a.executar else "Simulação", o["apagar"][0], gb(o["apagar"][1]), gb(o["recente"][1]), a.janela),
                "", "Finais, brutos e projetos que saíram: %d. Já estavam no Drive: %d. Voltaram ao ACERVO em `_RESGATE DA LIXEIRA` (sobem "
                "ao Drive): %d (%s). Não deu para copiar, ficaram na Lixeira: %d." % (len(o["importantes"]), ja, len(feitos),
                gb(sum(t for _, t in feitos)), len(falhou)),
                "", "| Pasta | Arquivos | Tamanho |", "|---|---|---|"] + ["| %s | %d | %s |" % (k, n, gb(b)) for k, n, b in o["por"]]
    return o


def cmd_auto(a):
    """O fluxo inteiro, sem perguntas. Regra em Gestão de Arquivos/CLAUDE.md, Padrão, passo 6."""
    import fcntl
    trava = open(Path.home() / ".local/state/nas-auto.lock", "a+")
    try:
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("outra limpeza do NAS já está rodando; esta para aqui")
    hoje = datetime.date.today().isoformat(); exe = a.executar
    rel = ["# Limpeza automática do NAS · %s%s" % (hoje, "" if exe else " (simulação)"), ""]
    o = remoto("estado"); checar_tarefa(o["tarefa"])
    rel += ["Antes: `%s`" % o["df"], "", "Tarefa 22 do Cloud Sync: só envio, sem apagar no destino. Ok."]
    print("antes:", o["df"])
    # 1. saúde: o que está no ACERVO tem que estar subindo
    s = remoto("saude")
    faltam = [(r, t) for r, t in s["exemplos"] if not (no_drive(r) and no_drive(r)[0] == t)]
    # a lista do NAS para em 20.000; o total vem da contagem dele, tirando os que acharam no Drive pela API
    fs = set(faltam); ach = [(r, t) for r, t in s["exemplos"] if (r, t) not in fs]
    s["falta"] = [s["falta"][0] - len(ach), s["falta"][1] - sum(t for _, t in ach)]; s["exemplos"] = [r for r, _ in faltam[:15]]
    rel += ["", "## Subida ao Drive", ""]
    if s["falta"][0] and exe:
        # em lotes, e uma falha aqui não derruba a rodada: o resto (BANCADA, ACERVO, Lixeira) segue
        tocados, erro = 0, None
        for k in range(0, len(faltam), 2000):
            try:
                tocados += len(remoto("reenviar", itens=[r for r, _ in faltam[k:k + 2000]])["feitos"])
            except ErroNAS as e:
                erro = str(e); break
        rel += ["Reenviados ao Cloud Sync (data tocada): %d de %d arquivos. Se aparecerem de novo na próxima semana, chame o dono." % (tocados, len(faltam))]
        if erro:
            rel += ["**ALERTA:** o reenvio parou no meio: %s" % erro[:300]]; print("ALERTA reenvio:", erro[:300])
    if s["falta"][0]:
        rel += ["**ALERTA:** %d arquivos (%s) estão no ACERVO há mais de 48 h e não estão no Drive. Não saem do NAS até "
                "subirem. Exemplos:" % (s["falta"][0], gb(s["falta"][1]))] + ["- %s" % x for x in s["exemplos"]]
        print("ALERTA: %d arquivos (%s) no ACERVO sem cópia no Drive há mais de 48 h" % (s["falta"][0], gb(s["falta"][1])))
    else:
        rel += ["Tudo o que está no ACERVO há mais de 48 h está no Drive."]
    # 2. BANCADA parada há --dias: passa ao ACERVO (sobe ao Drive)
    b = remoto("bancada")["itens"]; agora = datetime.datetime.now().timestamp()
    parados = [i for i in b if i["arquivos"] and agora - i["ultima"] >= a.dias * 86400]
    rel += ["", "## BANCADA parada há %d dias: passa ao ACERVO e sobe ao Drive" % a.dias, ""]
    for i in sorted(parados, key=lambda x: -x["bytes"]):
        linha = "%s · %s · sem mexer desde %s" % (i["rel"], gb(i["bytes"]), dia(i["ultima"]))
        if exe:
            r = remoto("aprovar", rel=i["rel"])
            if "erro" in r:
                linha += " · **não passou:** " + r["erro"]
            else:
                trocar_atalhos(RAIZ_MAC + "/BANCADA/" + i["rel"], RAIZ_MAC + "/ACERVO/" + i["rel"])
                linha += " · passou"
        rel.append("- " + linha); print("BANCADA -> ACERVO:", linha)
    if not parados: rel.append("Nada.")
    ativos = sum(i["bytes"] for i in b if i not in parados)
    rel += ["", "Em uso na BANCADA (sem cópia no Drive até a aprovação ou até 30 dias parada): %s." % gb(ativos)]
    # 3. ACERVO parado há --dias e conferido no Drive: sai do NAS
    c = remoto("candidatos", dias=a.dias)["itens"]
    rel += ["", "## ACERVO parado há %d dias: sai do NAS (fica no Drive)" % a.dias, ""]
    saem = []
    if c:
        r = remoto("conferir", itens=[i["rel"] for i in c]); checar_tarefa(r["tarefa"])
        for i in sorted(c, key=lambda x: -x["bytes"]):
            x = r["res"][i["rel"]]
            for chave, tam, md5 in x.get("sem_registro", []):
                d = no_drive(chave.lstrip("/"))
                if not d or d[0] != tam or (d[1] and d[1] != md5):
                    x["falhas"].append([chave, "não está no Drive com o mesmo tamanho e md5"])
            ok = not x["falhas"] and x["arquivos"] > 0
            rel.append("- %s · %s · sem mexer desde %s · %s" % (i["rel"], gb(i["bytes"]), dia(i["ultima"]),
                       "conferido no Drive" if ok else "**fica: %s**" % (x["falhas"][0][1] if x["falhas"] else "vazio")))
            print("%s %s (%s)" % ("CONFERIDO" if ok else "FICA     ", i["rel"], gb(i["bytes"])))
            if ok: saem.append(i)
        if saem and exe:
            for rel_i, dst in remoto("limpar", itens=[i["rel"] for i in saem])["feitos"]:
                repor_atalhos(rel_i)
    else:
        rel.append("Nada.")
    rel.append(""); rel.append("Sai do NAS: %s%s." % (gb(sum(i["bytes"] for i in saem)), "" if exe else " (simulação)"))
    # 4. Lixeira: decisão já tomada, esvazia
    cmd_purgar(a, rel)
    o = remoto("estado")
    rel += ["", "Depois: `%s`" % o["df"]]
    print("depois:", o["df"])
    PLANOS.mkdir(parents=True, exist_ok=True)
    arq = PLANOS / ("%s%s.md" % (hoje, "" if exe else "_simulacao"))
    arq.write_text("\n".join(rel) + "\n")
    print("relatório:", arq)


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
    c = sub.add_parser("purgar"); c.add_argument("--janela", type=int, default=168); c.add_argument("--executar", action="store_true")
    c = sub.add_parser("auto"); c.add_argument("--dias", type=int, default=30); c.add_argument("--janela", type=int, default=168)
    c.add_argument("--executar", action="store_true")
    a = ap.parse_args()
    {"estado": cmd_estado, "candidatos": cmd_candidatos, "conferir": cmd_conferir, "limpar": cmd_limpar,
     "aprovar": cmd_aprovar, "repetidas": cmd_repetidas, "purgar": cmd_purgar, "auto": cmd_auto}[a.cmd](a)


if __name__ == "__main__":
    main()
