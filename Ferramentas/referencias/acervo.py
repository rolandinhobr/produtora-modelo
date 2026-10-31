"""Acervo de referências da produtora: guardar, listar, mover, apagar e escolher para o chat.

Cada referência é uma pasta em `Referências/acervo/<id>/` com:
    ficha.json   metadados (esquema "referencia/1", em LEIA-ME.md)
    receita.md   como refazer (quando a referência foi aprendida)
    capa.jpg     imagem do cartão na galeria (opcional)
    previa.mp4   trecho leve para assistir na galeria (opcional)
    quadros/     quadros-chave (opcional)

A pasta de organização (`pasta` na ficha) é só um rótulo: mover não muda caminho no disco, então nada que aponte para
uma referência quebra. Pastas vazias ficam em `Referências/pastas.json`. Apagar manda para `Referências/.lixeira/`.
Só biblioteca padrão do Python 3.
"""
import datetime as dt
import json
import os
import re
import shutil
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.environ.get("REFERENCIAS_RAIZ") or os.path.abspath(os.path.join(AQUI, "..", "..", "Referências"))
ACERVO = os.path.join(RAIZ, "acervo")
LIXEIRA = os.path.join(RAIZ, ".lixeira")
EVENTOS = os.path.join(RAIZ, ".eventos")
PASTAS = os.path.join(RAIZ, "pastas.json")
SELECAO = os.path.join(RAIZ, ".selecao.json")
ESQUEMA = "referencia/1"
ID_OK = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")

GRAUS = {1: "não replica", 2: "inspirado", 3: "mesma linguagem", 4: "muito próximo", 5: "idêntico"}
COMPLEXIDADES = {1: "trivial", 2: "simples", 3: "média", 4: "alta", 5: "extrema"}


def agora():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def slug(texto, limite=48):
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:limite].strip("-") or "referencia"


def limpa_pasta(p):
    """Rótulo de pasta: segmentos separados por '/', sem vazios nem '..'."""
    partes = [s.strip() for s in (p or "").replace("\\", "/").split("/")]
    return "/".join(s for s in partes if s and s not in (".", ".."))


def caminho(ref_id, lixeira=False):
    if not ID_OK.match(ref_id or ""):
        raise ValueError(f"id inválido: {ref_id!r}")
    return os.path.join(LIXEIRA if lixeira else ACERVO, ref_id)


def ler_json(p, padrao=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return padrao


def grava_json(p, dados):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def ficha(ref_id, lixeira=False):
    f = ler_json(os.path.join(caminho(ref_id, lixeira), "ficha.json"))
    if f is None:
        raise FileNotFoundError(f"referência não encontrada: {ref_id}")
    return f


def lista(lixeira=False):
    base = LIXEIRA if lixeira else ACERVO
    if not os.path.isdir(base):
        return []
    fichas = []
    for nome in sorted(os.listdir(base)):
        f = ler_json(os.path.join(base, nome, "ficha.json"))
        if f and ID_OK.match(nome):
            f["id"] = nome
            fichas.append(f)
    return sorted(fichas, key=lambda f: f.get("criado", ""), reverse=True)


def pastas():
    """Todas as pastas: as que têm referência, as criadas vazias e os pais de cada uma."""
    todas = set(ler_json(PASTAS, []))
    todas.update(f.get("pasta", "") for f in lista())
    com_pais = set()
    for p in filter(None, map(limpa_pasta, todas)):
        partes = p.split("/")
        com_pais.update("/".join(partes[:i]) for i in range(1, len(partes) + 1))
    return sorted(com_pais, key=str.lower)


def cria_pasta(nome):
    nome = limpa_pasta(nome)
    if not nome:
        raise ValueError("nome de pasta vazio")
    atuais = set(ler_json(PASTAS, []))
    atuais.add(nome)
    grava_json(PASTAS, sorted(atuais))
    return nome


def renomeia_pasta(velha, nova):
    velha, nova = limpa_pasta(velha), limpa_pasta(nova)
    if not velha or not nova:
        raise ValueError("nome de pasta vazio")
    troca = lambda p: nova + p[len(velha):] if p == velha or p.startswith(velha + "/") else p
    for f in lista():
        if f.get("pasta") and troca(f["pasta"]) != f["pasta"]:
            atualiza(f["id"], pasta=troca(f["pasta"]))
    grava_json(PASTAS, sorted({troca(p) for p in ler_json(PASTAS, [])}))
    return nova


def apaga_pasta(nome):
    """Tira a pasta; as referências de dentro sobem para o nível de cima (nada é apagado)."""
    nome = limpa_pasta(nome)
    pai = nome.rsplit("/", 1)[0] if "/" in nome else ""
    for f in lista():
        p = f.get("pasta", "")
        if p == nome or p.startswith(nome + "/"):
            atualiza(f["id"], pasta=pai + p[len(nome):] if pai else p[len(nome):].lstrip("/"))
    grava_json(PASTAS, [p for p in ler_json(PASTAS, []) if p != nome and not p.startswith(nome + "/")])


def atualiza(ref_id, **campos):
    p = os.path.join(caminho(ref_id), "ficha.json")
    f = ficha(ref_id)
    if "pasta" in campos:
        campos["pasta"] = limpa_pasta(campos["pasta"])
    f.update(campos, atualizado=agora())
    grava_json(p, f)
    return f


def move(ref_id, pasta):
    pasta = limpa_pasta(pasta)
    if pasta:
        cria_pasta(pasta)
    return atualiza(ref_id, pasta=pasta)


def apaga(ref_id):
    """Vai para a lixeira, de onde dá para restaurar."""
    origem = caminho(ref_id)
    if not os.path.isdir(origem):
        raise FileNotFoundError(f"referência não encontrada: {ref_id}")
    destino = caminho(ref_id, lixeira=True)
    if os.path.exists(destino):
        shutil.rmtree(destino)
    os.makedirs(LIXEIRA, exist_ok=True)
    shutil.move(origem, destino)
    f = ler_json(os.path.join(destino, "ficha.json"), {})
    f["apagado"] = agora()
    grava_json(os.path.join(destino, "ficha.json"), f)


def restaura(ref_id):
    origem = caminho(ref_id, lixeira=True)
    destino = caminho(ref_id)
    if os.path.exists(destino):
        raise FileExistsError(f"já existe uma referência com o id {ref_id}")
    shutil.move(origem, destino)
    f = ler_json(os.path.join(destino, "ficha.json"), {})
    f.pop("apagado", None)
    grava_json(os.path.join(destino, "ficha.json"), f)


def apaga_de_vez(ref_id):
    """Só sai da lixeira: quem chama é a galeria, num clique do dono com confirmação."""
    shutil.rmtree(caminho(ref_id, lixeira=True))


def valida(f):
    erros = []
    for campo in ("titulo", "tipo", "origem"):
        if not f.get(campo):
            erros.append(f"falta '{campo}'")
    v = f.get("veredito")
    if v:
        if v.get("aprendeu") not in ("sim", "em parte", "não"):
            erros.append("veredito.aprendeu deve ser 'sim', 'em parte' ou 'não'")
        for campo, escala in (("grau", GRAUS), ("complexidade", COMPLEXIDADES)):
            if v.get(campo) not in escala:
                erros.append(f"veredito.{campo} deve ser de 1 a 5")
        if "grau_teto" in v and v["grau_teto"] not in GRAUS:
            erros.append("veredito.grau_teto deve ser de 1 a 5")
        if not v.get("parte_mais_dificil"):
            erros.append("falta veredito.parte_mais_dificil")
    return erros


def salva(pasta_trabalho, pasta=None):
    """Guarda a referência montada em `pasta_trabalho` (ficha.json e, se houver, receita.md, capa.jpg, previa.mp4,
    quadros/). Devolve a ficha gravada, com o id."""
    f = ler_json(os.path.join(pasta_trabalho, "ficha.json"))
    if f is None:
        raise FileNotFoundError(f"sem ficha.json em {pasta_trabalho}")
    erros = valida(f)
    if erros:
        raise ValueError("ficha incompleta: " + "; ".join(erros))
    v = f.get("veredito")
    if v:
        v["grau_rotulo"] = GRAUS[v["grau"]]
        v["complexidade_rotulo"] = COMPLEXIDADES[v["complexidade"]]
        if v.get("grau_teto"):
            v["grau_teto_rotulo"] = GRAUS[v["grau_teto"]]
    base = dt.date.today().isoformat() + "-" + slug(f["titulo"])
    ref_id, n = base, 2
    while os.path.exists(caminho(ref_id)) or os.path.exists(caminho(ref_id, lixeira=True)):
        ref_id, n = f"{base}-{n}", n + 1
    destino = caminho(ref_id)
    os.makedirs(destino)
    for nome in ("receita.md", "capa.jpg", "previa.mp4"):
        if os.path.isfile(os.path.join(pasta_trabalho, nome)):
            shutil.copy2(os.path.join(pasta_trabalho, nome), destino)
    if os.path.isdir(os.path.join(pasta_trabalho, "quadros")):
        shutil.copytree(os.path.join(pasta_trabalho, "quadros"), os.path.join(destino, "quadros"))
    f.update(esquema=ESQUEMA, id=ref_id, criado=agora(), atualizado=agora(),
             pasta=limpa_pasta(pasta if pasta is not None else f.get("pasta", "")))
    f.setdefault("tags", [])
    f["arquivos"] = sorted(n for n in os.listdir(destino))
    if "quadros" in f["arquivos"]:
        f["quadros"] = sorted(n for n in os.listdir(os.path.join(destino, "quadros")) if n.endswith((".jpg", ".png")))
    grava_json(os.path.join(destino, "ficha.json"), f)
    if f["pasta"]:
        cria_pasta(f["pasta"])
    return f


def evento(tipo, **dados):
    """Aviso para o vigia (vigia.py), que acorda a sessão do Claude que abriu a galeria."""
    os.makedirs(EVENTOS, exist_ok=True)
    nome = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f") + f"-{tipo}.json"
    grava_json(os.path.join(EVENTOS, nome), {"tipo": tipo, "hora": agora(), **dados})


def seleciona(ids, pedido="", estante=None, sessao=None):
    """Grava a escolha (fica como a última, para `ref usar`) e avisa o vigia. `estante`: id da estante de um projeto
    (as referências ainda não analisadas); sem ela, as ids são do acervo. `sessao`: a sessão que abriu a galeria,
    para o aviso acordar só ela."""
    if estante:
        import estante as est
        caminho_estante = est.abre(estante)
        itens = est.indice(caminho_estante)["itens"]
        ids = [i for i in ids if i in itens and not itens[i].get("lixeira")]
    else:
        ids = [i for i in ids if os.path.isdir(caminho(i))]
    if not ids:
        raise ValueError("nenhuma referência válida na seleção")
    grava_json(SELECAO, {"hora": agora(), "estante": estante, "ids": ids, "pedido": pedido})
    evento("referencias_escolhidas", estante=estante, ids=ids, pedido=pedido, sessao=sessao)
    return ids


def resumo(f):
    """Uma ficha em poucas linhas, para o chat."""
    v = f.get("veredito") or {}
    linhas = [f"## {f.get('titulo')}  ({f['id']})"]
    o = f.get("origem") or {}
    linhas.append(f"- origem: {o.get('link') or o.get('arquivo') or '?'}" + (f" · trecho {o['trecho']}" if o.get("trecho") else ""))
    if f.get("pasta"):
        linhas.append(f"- pasta: {f['pasta']}")
    if f.get("foco"):
        linhas.append(f"- foco: {f['foco']}")
    if v:
        linhas.append(f"- aprendeu: {v.get('aprendeu')} · replicação {v.get('grau')}/5 ({v.get('grau_rotulo')})"
                      + (f" (com o que falta: {v['grau_teto']}/5)" if v.get("grau_teto") else "")
                      + f" · complexidade {v.get('complexidade')}/5 ({v.get('complexidade_rotulo')})")
        linhas.append(f"- parte mais difícil: {v.get('parte_mais_dificil')}")
    for falta in f.get("faltando") or []:
        linhas.append(f"- falta: {falta.get('o_que')} ({falta.get('como_obter', '')})")
    pasta = caminho(f["id"])
    if os.path.isfile(os.path.join(pasta, "receita.md")):
        linhas.append(f"- receita: {os.path.join(pasta, 'receita.md')}")
    if os.path.isdir(os.path.join(pasta, "quadros")):
        linhas.append(f"- quadros: {os.path.join(pasta, 'quadros')}")
    return "\n".join(linhas)
