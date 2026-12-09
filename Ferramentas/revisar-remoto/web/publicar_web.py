#!/usr/bin/env python3
"""Publica a revisão remota em rolandinho.com.br/revisao/<código>/, para revisar SEM login.

Parte da pasta que o preparar.py montou (index.html + vNN/ com o vídeo em pedaços). Gera <pasta>/web/index.html
(a mesma página, gravando as notas no servidor da produtora em vez do banco do artefato) e sobe por FTP numa sessão
só (o firewall da Servhost bloqueia rajadas de conexões). O código da revisão fica em <pasta>/web/codigo.txt e vale
para todas as versões da peça (o link não muda).

O vídeo toca direto do Drive (o link que o preparar.py gravou), sem pedaços no servidor: o arquivo do Drive precisa
estar como "qualquer pessoa com o link" (Leitor). Sem link do Drive, sobe a versão em pedaços (HLS) para o servidor.

Uso:  python3 publicar_web.py <pasta> [--slug emeet-pixy] [--so-pagina] [--sem-video]
Ler:  python3 publicar_web.py <pasta> --ler   (grava <pasta>/notas_bruto/web.json, no formato do ler_notas.py)
"""
import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
SITE = "https://rolandinho.com.br/revisao"
HOST, USUARIO = "ftp.rolandinho.com.br", "rolan"

NOVO_FIM = r'''  // ---------- notas no servidor da produtora (sem login: cada navegador tem um id e um segredo; o nome a pessoa digita)
  let comentarios = null;
  const API = `${C.api}?r=${encodeURIComponent(C.revisao)}`;
  function aplica(dados) {
    todos = Object.entries((dados && dados.pessoas) || {}).map(([id, p]) => ({id, ...p}));
    perfis = Object.fromEntries(todos.map((p) => [p.id, {name: p.nome || ""}]));
    const mine = todos.find((p) => p.id === meuId);
    if (mine) meuDoc = {comentarios: mine.comentarios || [], decisoes: mine.decisoes || {}};
    carregou = true; marcaDecisao(); renderLista(); atualizaEnviar();
  }
  const busca = async () => {
    try { const r = await fetch(API, {cache: "no-store"}); if (r.ok) aplica(await r.json()); else estado("Não deu para carregar as notas agora; elas voltam sozinhas."); }
    catch (_) { estado("Sem conexão com as notas agora; elas voltam sozinhas."); }
  };
  const nomeCampo = $("nome");
  nomeCampo.value = meuNome;
  const mostraNome = () => { $("quemSou").textContent = meuNome ? `Você: ${meuNome}` : ""; };
  nomeCampo.addEventListener("input", () => { meuNome = nomeCampo.value.trim().slice(0, 60); ls("revisao:nome", meuNome); mostraNome(); atualizaEnviar(); });
  nomeCampo.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); campo.focus(); } });
  mostraNome();
  modo = "artefato"; renderLista(); busca();
  setInterval(() => { if (!document.hidden) busca(); }, 15000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) busca(); });
})();
</script>
'''

SALVAR_VELHO = re.compile(r"    try \{ await db\.doc\(`rev/\$\{meuId\}`\)\.set\(corpo\);.*?\n    catch \(e\) \{.*?\n", re.S)
SALVAR_NOVO = '''    if (!meuNome) return "nome";
    try {
      const r = await fetch(API, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({pid: meuId, segredo: SEGREDO, nome: meuNome, ...corpo})});
      if (r.status === 413) return "grande"; if (r.status === 403) return "falhou"; if (!r.ok) return "falhou";
      meuDoc = {comentarios: corpo.comentarios, decisoes: corpo.decisoes}; aplica(await r.json()); return "ok";
    } catch (_) { return "falhou"; }
'''
IDENTIDADE = '''  // identidade deste navegador (sem conta): id, segredo e nome ficam guardados aqui
  const ls = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (_) {} return null; };
  const aleatorio = (n) => Array.from(crypto.getRandomValues(new Uint8Array(n)), (b) => (b % 36).toString(36)).join("");
  let db = null, user = null, meuId = ls("revisao:pid") || aleatorio(20), meuNome = ls("revisao:nome") || "", meuDoc = {comentarios: [], decisoes: {}}, todos = [], perfis = {};
  ls("revisao:pid", meuId);
  const SEGREDO = ls("revisao:segredo") || aleatorio(32); ls("revisao:segredo", SEGREDO);
'''


def troca(s, velho, novo, conta=1):
    if s.count(velho) != conta:
        sys.exit(f"publicar_web: o modelo mudou, não achei: {velho[:70]!r}")
    return s.replace(velho, novo)


def gera_pagina(html, codigo, copia=None):
    m = re.search(r'(<script id="config" type="application/json">)(.*?)(</script>)', html, re.S)
    cfg = json.loads(m.group(2))
    cfg.update(api=f"{SITE}/api/notas.php", revisao=codigo)
    m_id = re.search(r"/d/([A-Za-z0-9_-]+)", cfg.get("drive") or "")
    fontes = []
    if copia:  # a cópia leve no nosso servidor vem primeiro: o Google bloqueia o vídeo tocado pela API do Drive
        fontes.append(f"{os.path.basename(copia)}?v={os.path.getsize(copia)}")
    if m_id:  # reserva (ou única fonte, sem cópia leve): o Drive, com o arquivo em "qualquer pessoa com o link"
        # Pela API do Drive: o link de download comum é bloqueado em outro site (CORP). A chave é de navegador,
        # limitada à Drive API e a https://rolandinho.com.br/* (projeto sala-magica-publicador; Chaveiro).
        chave = subprocess.run(["security", "find-generic-password", "-a", "revisao-remota", "-s",
                                "revisao-remota-drive-key", "-w"], capture_output=True, text=True).stdout.strip()
        if not chave:
            sys.exit("publicar_web: falta a chave do Drive no Chaveiro (item revisao-remota-drive-key)")
        fontes.append(f"https://www.googleapis.com/drive/v3/files/{m_id.group(1)}?alt=media&key={chave}")
    if fontes:
        cfg["fontes"] = fontes
    html = html[:m.start(2)] + json.dumps(cfg, ensure_ascii=False).replace("<", "\\u003c") + html[m.end(2):]
    html = troca(html, '<meta name="claude:viewport-fit-sides" content="cover">',
                 '<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
                 '<meta name="robots" content="noindex,nofollow">')
    html = troca(html, "html, body { background: var(--chao); color: var(--texto); }",
                 "html, body { background: var(--chao); color: var(--texto); margin: 0; }")
    html = troca(html, '        <h2>Comentar neste ponto</h2>',
                 '        <label class="trechoInfo" for="nome">Seu nome (aparece nas suas notas)</label>\n'
                 '        <input id="nome" maxlength="60" autocomplete="name" placeholder="Digite seu nome" '
                 'style="font:inherit;color:var(--texto);background:var(--fundo-campo);border:1px solid var(--linha);'
                 'border-radius:10px;padding:8px 12px">\n        <h2>Comentar neste ponto</h2>')
    html = troca(html, '  let db = null, user = null, meuId = null, meuNome = "", meuDoc = {comentarios: [], decisoes: {}}, todos = [], perfis = {};\n',
                 IDENTIDADE)
    html, n = SALVAR_VELHO.subn(SALVAR_NOVO, html)
    if n != 1:
        sys.exit("publicar_web: o modelo mudou (salvar)")
    html = troca(html, '''    else if (r === "grande") estado("Suas notas passaram do tamanho''', '''    else if (r === "nome") { estado("Escreva seu nome no campo acima para a nota salvar."); $("nome").focus(); }
    else if (r === "grande") estado("Suas notas passaram do tamanho''')
    html = troca(html, '  const atualizaEnviar = () => { $("bEnviar").disabled = !campo.value.trim() ||',
                 '  const atualizaEnviar = () => { $("bEnviar").disabled = !campo.value.trim() || !meuNome ||')
    html = re.sub(r'\n        <div class="linha" id="linhaClaude".*?<div class="ancora" id="ancoraTc" hidden></div>', "", html, count=1, flags=re.S)
    i = html.find("  // ---------- comentários do claude.ai")
    if i < 0:
        i = html.find("  // ---------- capacidades")
    if i < 0:
        sys.exit("publicar_web: o modelo mudou (capacidades)")
    return "<!doctype html>\n<html lang=\"pt-BR\">\n<head>\n" + html[:i].replace("<div class=\"casca\">", "</head>\n<body>\n<div class=\"casca\">", 1) + NOVO_FIM + "</body>\n</html>\n"


def senha():
    s = subprocess.run(["security", "find-generic-password", "-a", USUARIO, "-s", "rolandinho-ftp", "-w"],
                       capture_output=True, text=True).stdout.strip()
    if not s:
        sys.exit("publicar_web: senha FTP não está no Chaveiro (item rolandinho-ftp)")
    return s


def lftp(comandos):
    roteiro = "\n".join(["set ftp:ssl-force true", "set ftp:ssl-protect-data true", "set ssl:verify-certificate no",
                         "set cmd:fail-exit true", "set net:max-retries 3", "set net:timeout 30", "set mirror:parallel-transfer-count 1",
                         f'open -u "{USUARIO}","{senha()}" {HOST}'] + comandos + ["bye"])
    subprocess.run(["lftp"], input=roteiro, text=True, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta")
    ap.add_argument("--slug", default="revisao")
    ap.add_argument("--so-pagina", action="store_true")
    ap.add_argument("--sem-video", action="store_true")
    ap.add_argument("--ler", action="store_true")
    a = ap.parse_args()
    pasta = os.path.abspath(a.pasta)
    web = os.path.join(pasta, "web")
    os.makedirs(web, exist_ok=True)
    arq_cod = os.path.join(web, "codigo.txt")
    if os.path.exists(arq_cod):
        codigo = open(arq_cod).read().strip()
    else:
        base = re.sub(r"[^a-z0-9]+", "-", a.slug.lower()).strip("-")[:40] or "revisao"
        codigo = f"{base}-{secrets.token_hex(5)}"
        open(arq_cod, "w").write(codigo + "\n")
    if a.ler:
        req = urllib.request.Request(f"{SITE}/api/notas.php?r={codigo}", headers={"User-Agent": "revisar-remoto"})
        dados = json.load(urllib.request.urlopen(req, timeout=30))
        destino = os.path.join(pasta, "notas_bruto")
        os.makedirs(destino, exist_ok=True)
        pessoas = dados.get("pessoas") or {}
        with open(os.path.join(destino, "web.json"), "w", encoding="utf-8") as f:
            json.dump(pessoas, f, ensure_ascii=False, indent=1)
        with open(os.path.join(destino, "nomes_web.json"), "w", encoding="utf-8") as f:
            json.dump({k: v.get("nome") or "" for k, v in pessoas.items()}, f, ensure_ascii=False, indent=1)
        print(json.dumps({"notas": os.path.join(destino, "web.json"), "nomes": os.path.join(destino, "nomes_web.json"),
                          "pessoas": len(pessoas)}, ensure_ascii=False))
        return
    html = open(os.path.join(pasta, "index.html"), encoding="utf-8").read()
    versao = json.loads(re.search(r'<script id="config" type="application/json">(.*?)</script>', html, re.S).group(1))["versao"]
    copia = os.path.join(web, f"video_{versao}.mp4")  # a cópia leve que o preparar.py faz
    copia = copia if os.path.exists(copia) else None
    pagina = gera_pagina(html, codigo, copia)
    with open(os.path.join(web, "index.html"), "w", encoding="utf-8") as f:
        f.write(pagina)
    marcador = os.path.join(web, f"{codigo}.ok")
    open(marcador, "w").write("ok\n")
    remoto = f"public_html/revisao/{codigo}"
    cmds = ["mkdir -p -f revisao-dados", "chmod 700 revisao-dados", f'put "{marcador}" -o "revisao-dados/{codigo}.ok"',
            "mkdir -p -f public_html/revisao/api",
            f'put "{os.path.join(AQUI, "notas.php")}" -o "public_html/revisao/api/notas.php"',
            f'put "{os.path.join(AQUI, "htaccess.txt")}" -o "public_html/revisao/.htaccess"',
            f'mkdir -p -f "{remoto}"']
    enviado, selo = None, ""
    if copia:
        enviado = copia + ".enviado"
        selo = f"{os.path.getsize(copia)} {int(os.path.getmtime(copia))}"
        if not (os.path.exists(enviado) and open(enviado).read() == selo):
            nome = os.path.basename(copia)
            cmds += [f'put "{copia}" -o "{remoto}/{nome}.parcial"', f'rm -f "{remoto}/{nome}"',
                     f'mv "{remoto}/{nome}.parcial" "{remoto}/{nome}"']
    elif not (a.so_pagina or a.sem_video or '"fontes"' in pagina):
        cmds.append(f'mirror -R --exclude .DS_Store "{os.path.join(pasta, versao)}" "{remoto}/{versao}"')
    cmds.append(f'put "{os.path.join(web, "index.html")}" -o "{remoto}/index.html"')
    lftp(cmds)
    if enviado:
        open(enviado, "w").write(selo)
    print(json.dumps({"link": f"{SITE}/{codigo}/", "codigo": codigo, "versao": versao}, ensure_ascii=False))


if __name__ == "__main__":
    main()
