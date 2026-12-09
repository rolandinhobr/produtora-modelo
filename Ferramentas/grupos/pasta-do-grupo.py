#!/usr/bin/env python3
"""Pasta do grupo: sessão nova num grupo de PROJETO se muda para a pasta do projeto.

O grupo da barra lateral do app não guarda pasta: o "+" de um grupo abre a sessão na última pasta usada no app
(por exemplo Gestão de Arquivos), e não na do projeto. Este hook corrige isso na primeira mensagem da sessão.

Roda como hook UserPromptSubmit do ~/.claude/settings.json (vale nas duas contas e nas duas máquinas, pelo docs-sync).
- Acha a sessão do app pelo cliSessionId, o grupo dela no config do app (pelo NOME, porque cada conta tem ids
  próprios) e a pasta do projeto em `projetos.tsv`, ao lado deste arquivo.
- Só age em sessão nova (criada há menos de 30 min) e só uma vez por sessão: sessão antiga com trabalho em
  andamento nunca é mudada de pasta por aqui.
- Grupo de projeto com a pasta errada: manda a sessão chamar change_directory para a pasta do projeto.
- Grupo ainda não gravado pelo app: manda a sessão conferir o próprio grupo com get_session("self").
Estado: ~/.local/state/pasta-do-grupo/ (por máquina, fora do Git).

Uso:
  pasta-do-grupo.py            (hook; lê o JSON do hook na entrada e imprime JSON só quando há o que fazer)
  pasta-do-grupo.py --testar <local_id|cliSessionId>   (mostra o que o hook decidiria, sem gravar estado)
"""
import glob, json, os, subprocess, sys, time, unicodedata

AQUI = os.path.dirname(os.path.realpath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))  # PRODUTORA ROLANDINHO
TABELA = os.path.join(AQUI, "projetos.tsv")
APP = os.path.expanduser("~/Library/Application Support/Claude")
ESTADO = os.path.expanduser("~/.local/state/pasta-do-grupo")
JANELA_NOVA = 30 * 60  # s
TENTATIVAS = 3


def nfc(s):
    return unicodedata.normalize("NFC", s or "")


def real(p):
    try:
        return nfc(os.path.realpath(p))
    except Exception:
        return nfc(p)


def nome_curto(grupo):
    g = nfc(grupo)
    return g.split("·", 1)[1].strip() if "·" in g else g.strip()


def tabela():
    linhas = {}
    with open(TABELA, encoding="utf-8") as f:
        for l in f:
            if l.startswith("#") or not l.strip():
                continue
            c = l.rstrip("\n").split("\t")
            if c[0] == "grupo" or len(c) < 2:
                continue
            aceita = [a for a in (c[2].split(";") if len(c) > 2 else []) if a] or [c[1]]
            linhas[nfc(c[0]).casefold()] = {
                "grupo": nfc(c[0]),
                "pasta": os.path.join(RAIZ, c[1]),
                "aceita": [os.path.join(RAIZ, a) for a in aceita],
            }
    return linhas


def sessao_do_app(ident):
    """Devolve (escopo conta/org, dados do local_*.json) da sessão com esse cliSessionId ou local id."""
    base = os.path.join(APP, "claude-code-sessions")
    conta = None
    try:
        conta = json.load(open(os.path.join(APP, "config.json"))).get("lastKnownAccountUuid")
    except Exception:
        pass
    if ident.startswith("local_"):
        achados = glob.glob(os.path.join(base, "*", "*", ident + ".json"))
    else:
        # Lê só o começo de cada arquivo (o cliSessionId é a 2ª chave), da conta atual primeiro e dos mais novos.
        todos = glob.glob(os.path.join(base, "*", "*", "local_*.json"))
        todos.sort(key=lambda a: (conta not in a if conta else False, -os.path.getmtime(a)))
        achados = []
        for a in todos:
            try:
                with open(a, "rb") as f:
                    if ident.encode() in f.read(600):
                        achados.append(a)
                        break
            except Exception:
                pass
    achados = [a for a in achados if a]
    achados.sort(key=lambda a: (conta not in a if conta else False, -os.path.getmtime(a)))
    for a in achados:
        try:
            d = json.load(open(a))
        except Exception:
            continue
        escopo = "/".join(a.split(os.sep)[-3:-1])
        return escopo, d
    return None, None


def grupo_da_sessao(escopo, local_id):
    try:
        prefs = json.load(open(os.path.join(APP, "claude_desktop_config.json")))["preferences"]["epitaxyPrefs"]
        sc = prefs["dframe-group-scopes"][escopo]
    except Exception:
        return None
    gid = sc.get("assignments", {}).get("code:" + local_id)
    if not gid:
        return None
    for g in sc.get("groups", []):
        if g.get("id") == gid:
            return g.get("name")
    return None


def dentro(cwd, pastas):
    c = real(cwd)
    for p in pastas:
        r = real(p)
        if c == r or c.startswith(r + os.sep):
            return True
    return False


def documentos(pasta):
    """CLAUDE.md e FICHA.md da raiz da Produtora até a pasta do projeto, na ordem de leitura."""
    out, p = [], RAIZ
    partes = os.path.relpath(pasta, RAIZ).split(os.sep)
    for parte in [""] + partes:
        p = os.path.join(p, parte) if parte else p
        for n in ("CLAUDE.md", "FICHA.md"):
            f = os.path.join(p, n)
            if os.path.exists(f) and not (p == RAIZ and n == "CLAUDE.md"):
                out.append(f)
    return out


def decidir(ident, cwd=None, ignorar_idade=False):
    escopo, d = sessao_do_app(ident)
    if not d:
        return "sem-sessao", None
    cwd = cwd or d.get("cwd") or ""
    criada = (d.get("createdAt") or 0) / 1000
    if not ignorar_idade and time.time() - criada > JANELA_NOVA:
        return "antiga", None
    projetos = tabela()
    grupo = grupo_da_sessao(escopo, d.get("sessionId", ""))
    if grupo is None:
        if not dentro(cwd, [RAIZ]):
            return "fora-da-produtora", None
        lista = "; ".join(f'"· {v["grupo"]}" (com o emoji na frente) → {v["pasta"]}' for v in projetos.values())
        return "grupo-desconhecido", (
            "PASTA DO GRUPO (Produtora Rolandinho, regra do dono de 30/11/2026). Antes de responder, confira o seu "
            "grupo da barra lateral com mcp__ccd_session_mgmt__get_session(\"self\") (carregue pelo ToolSearch). Se o "
            f"grupo for um destes grupos de projeto, a sessão mora na pasta do projeto: {lista}. Estando você fora "
            "dela, chame mcp__ccd_directory__change_directory com essa pasta, leia o CLAUDE.md e a FICHA.md do "
            "caminho até ela, use caminhos absolutos até o fim deste turno e diga ao dono numa linha que mudou de "
            "pasta. Grupo de área ou sem grupo: siga normalmente, sem comentar.")
    v = projetos.get(nome_curto(grupo).casefold())
    if not v:
        return "grupo-de-area", None
    if dentro(cwd, v["aceita"]):
        return "pasta-certa", None
    docs = "\n".join("- " + f for f in documentos(v["pasta"]))
    return "mudar", (
        f"PASTA DO GRUPO (Produtora Rolandinho, regra do dono de 30/11/2026). Esta sessão nasceu no grupo "
        f"\"{nfc(grupo)}\", que é de PROJETO, mas o app a abriu em {cwd}. Sessão de grupo de projeto mora na pasta "
        f"do projeto. Antes de responder ao pedido:\n"
        f"1. Carregue pelo ToolSearch e chame mcp__ccd_directory__change_directory com path \"{v['pasta']}\".\n"
        f"2. A mudança só vale no fim deste turno: até lá use caminhos absolutos e leia, nesta ordem:\n{docs}\n"
        f"3. Diga ao dono numa linha que a sessão passou para a pasta do projeto, e siga o pedido.\n"
        f"Trabalho de área (edição, animação, arte...) feito daqui recebe a cadeia: Ferramentas/cadeia <Área> <projeto>/...")


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--testar":
        print(json.dumps(decidir(sys.argv[2], ignorar_idade=True), ensure_ascii=False, indent=1))
        return
    try:
        entrada = json.load(sys.stdin)
    except Exception:
        return
    sid = entrada.get("session_id")
    if not sid:
        return
    os.makedirs(ESTADO, exist_ok=True)
    marca = os.path.join(ESTADO, sid)
    n = 0
    if os.path.exists(marca):
        try:
            n = int(open(marca).read().strip() or 0)
        except Exception:
            n = TENTATIVAS
    if n >= TENTATIVAS:
        return
    estado, texto = decidir(sid, entrada.get("cwd"))
    # Grupo ainda não gravado: tenta de novo na próxima mensagem, até TENTATIVAS; o resto encerra de vez.
    fim = estado not in ("sem-sessao",)
    open(marca, "w").write(str(TENTATIVAS if fim else n + 1))
    if texto:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": texto}},
                         ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
