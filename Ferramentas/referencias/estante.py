"""Estantes de referências dos projetos: as referências que o dono juntou, ainda não analisadas.

Uma estante é a pasta `referencias/` de um projeto, numa área (`<Área>/<Projeto>/referencias/`) ou na ficha
(`Projetos/<Projeto>/referencias/`, a geral do projeto). A pasta manda: os arquivos ficam nela, em subpastas se ele
quiser, e o que ele soltar pelo Finder entra na próxima varredura. Ao lado dos arquivos, escondidos:
    .indice.json    metadados de cada referência (título, nota, tags, link, área, se já foi analisada)
    .miniaturas/    imagem do cartão de cada uma
    .lixeira/       o que foi apagado pela galeria
Link vira um arquivo `.webloc` com o título (abre no navegador pelo Finder); vídeo de link é baixado quando dá.
Também valem `.webloc` e `.url` soltos na pasta e um `links.txt` (um link por linha).

Só biblioteca padrão do Python 3, mais ffmpeg/ffprobe, yt-dlp, sips e qlmanage (macOS) para miniaturas.
"""
import datetime as dt
import glob
import hashlib
import html
import json
import os
import plistlib
import re
import shutil
import subprocess
import unicodedata
import urllib.parse
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
NOMES = {"referencias", "refs", "ref", "references", "reference", "inspiracao", "inspiracoes", "moodboard"}
OCULTOS = {".indice.json", ".miniaturas", ".lixeira", ".DS_Store"}
ESQUEMA = "estante/1"
EXT = {
    "imagem": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".tif", ".tiff", ".bmp", ".avif", ".svg"},
    "video": {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".mxf"},
    "audio": {".mp3", ".wav", ".aif", ".aiff", ".m4a", ".flac", ".ogg", ".opus"},
    "pdf": {".pdf"},
    "texto": {".txt", ".md", ".rtf", ".doc", ".docx", ".pages", ".key", ".pptx"},
    "link": {".webloc", ".url"},
}
NAVEGADOR = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"


def agora():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def sem_acento(t):
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def slug(t, limite=60):
    return re.sub(r"[^a-z0-9]+", "-", sem_acento(t)).strip("-")[:limite].strip("-") or "referencia"


def nome_de_arquivo(t, limite=70):
    """Título legível para nome de arquivo no Finder (mantém acento e espaço, tira o que o sistema não aceita)."""
    t = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", t or "").strip(" .")
    return re.sub(r"\s+", " ", t)[:limite].strip() or "referência"


def tipo_de(caminho):
    ext = os.path.splitext(caminho)[1].lower()
    return next((t for t, exts in EXT.items() if ext in exts), "outro")


def ler_json(p, padrao):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return padrao


def grava_json(p, dados):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


# ---------- achar estantes

def areas():
    """Pastas das áreas, pela tabela do `cadeia`."""
    pastas = []
    with open(os.path.join(RAIZ, "Ferramentas", "areas.tsv"), encoding="utf-8") as f:
        for linha in f:
            if linha.strip() and not linha.startswith("#"):
                pastas.append(linha.rstrip("\n").split("\t")[1])
    return pastas


def projeto_de(pasta):
    """(lugar, projeto) de uma pasta dentro de um projeto: lugar é 'Projetos' ou o nome da área."""
    rel = os.path.relpath(os.path.realpath(pasta), os.path.realpath(RAIZ))
    partes = rel.split(os.sep)
    if len(partes) >= 2 and partes[0] in ["Projetos"] + areas() and not partes[1].startswith((".", "_")):
        # projeto/ano/frente: vale a frente, o nível mais fundo do caminho com FICHA.md
        projeto = partes[1]
        for i in range(3, len(partes) + 1):
            if os.path.isfile(os.path.join(RAIZ, *partes[:i], "FICHA.md")):
                projeto = os.path.join(*partes[1:i])
        return partes[0], projeto
    return None, None


def acha_estante(pasta_projeto):
    """A pasta de referências de um projeto (até dois níveis abaixo), ou None."""
    for nivel in (1, 2):
        for p in sorted(glob.glob(os.path.join(glob.escape(pasta_projeto), *(["*"] * nivel)))):
            if os.path.isdir(p) and sem_acento(os.path.basename(p)).replace(" ", "") in NOMES:
                return p
    return None


def estante_de(pasta, criar=False):
    """A estante que vale para uma sessão aberta em `pasta`: a do projeto naquela área (ou a geral, em Projetos/).
    Área sem pasta do projeto (LEVE) usa a geral do projeto. Devolve (caminho, área) ou (None, None)."""
    lugar, projeto = projeto_de(pasta)
    if not projeto:
        return None, None
    base = os.path.join(RAIZ, lugar, projeto)
    area = None if lugar == "Projetos" else lugar
    if not os.path.isdir(base):
        base, area = os.path.join(RAIZ, "Projetos", projeto), lugar
    if not os.path.isdir(base):
        return None, None  # projeto não cadastrado: quem cria pasta de projeto é o produtor
    e = acha_estante(base)
    if not e and criar:
        e = os.path.join(base, "referencias")
        os.makedirs(e, exist_ok=True)
    return e, area


def estantes():
    """Todas as estantes da produtora: [(id, rótulo, caminho)]. O id é o caminho relativo à raiz."""
    achadas = []
    for lugar in ["Projetos"] + areas():
        for proj in sorted(glob.glob(os.path.join(glob.escape(os.path.join(RAIZ, lugar)), "*"))):
            nome = os.path.basename(proj)
            if not os.path.isdir(proj) or nome.startswith((".", "_")):
                continue
            e = acha_estante(proj)
            if e:
                rotulo = f"{nome} · {'geral' if lugar == 'Projetos' else lugar}"
                achadas.append((os.path.relpath(e, RAIZ), rotulo, e))
    return achadas


def abre(estante_id):
    """Caminho de uma estante a partir do id, conferindo que é mesmo uma estante da produtora."""
    for i, _, caminho in estantes():
        if i == estante_id:
            return caminho
    raise ValueError(f"estante desconhecida: {estante_id}")


# ---------- índice

def indice(estante):
    d = ler_json(os.path.join(estante, ".indice.json"), {})
    d.setdefault("esquema", ESQUEMA)
    d.setdefault("itens", {})
    return d


def grava_indice(estante, d):
    grava_json(os.path.join(estante, ".indice.json"), d)


def novo_id(caminho_ou_link):
    return dt.date.today().strftime("%y%m%d") + "-" + hashlib.sha1(
        (caminho_ou_link + agora()).encode()).hexdigest()[:8]


def arquivos(estante):
    """Arquivos de referência da pasta (caminho relativo), sem os ocultos."""
    achados = []
    for raiz, dirs, nomes in os.walk(estante):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in OCULTOS)
        for n in sorted(nomes):
            if n.startswith(".") or n in OCULTOS or n.lower() in ("links.txt", "links.md"):
                continue
            achados.append(os.path.relpath(os.path.join(raiz, n), estante).replace(os.sep, "/"))
    return achados


def links_de_texto(estante):
    """Links soltos em links.txt / links.md: [(url, texto)]."""
    achados = []
    for nome in ("links.txt", "links.md"):
        for p in glob.glob(os.path.join(glob.escape(estante), "**", nome), recursive=True):
            with open(p, encoding="utf-8", errors="ignore") as f:
                for linha in f:
                    m = re.search(r"https?://\S+", linha)
                    if m:
                        url = m.group(0).rstrip(").,>]")
                        texto = linha.replace(m.group(0), "").strip(" -*:\t\n[]()")
                        achados.append((url, texto, os.path.relpath(os.path.dirname(p), estante).replace(os.sep, "/")))
    return achados


def url_de_atalho(p):
    try:
        if p.lower().endswith(".webloc"):
            with open(p, "rb") as f:
                return plistlib.load(f).get("URL")
        with open(p, encoding="utf-8", errors="ignore") as f:
            m = re.search(r"^URL=(.+)$", f.read(), re.M)
            return m.group(1).strip() if m else None
    except Exception:
        return None


def grava_atalho(pasta, titulo, url):
    os.makedirs(pasta, exist_ok=True)
    base = os.path.join(pasta, nome_de_arquivo(titulo))
    p, n = base + ".webloc", 2
    while os.path.exists(p):
        p, n = f"{base} {n}.webloc", n + 1
    with open(p, "wb") as f:
        plistlib.dump({"URL": url}, f)
    return p


# ---------- medir e miniaturas

def sonda(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", p],
                       capture_output=True, text=True)
    try:
        j = json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        return {}
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    info = {}
    if v.get("width"):
        info.update(largura=v["width"], altura=v["height"])
    d = j.get("format", {}).get("duration")
    if d and float(d) > 0.5:
        info["duracao"] = round(float(d), 2)
    return info


def miniatura(estante, item):
    """Gera .miniaturas/<id>.jpg a partir do arquivo. Devolve o nome ou None."""
    if not item.get("caminho"):
        return item.get("miniatura")
    origem = os.path.join(estante, item["caminho"])
    pasta = os.path.join(estante, ".miniaturas")
    os.makedirs(pasta, exist_ok=True)
    saida = os.path.join(pasta, item["id"] + ".jpg")
    t = item["tipo"]
    ff = ["ffmpeg", "-v", "error", "-y"]
    if t == "video":
        meio = min(1.0, (item.get("duracao") or 3) / 3)
        subprocess.run(ff + ["-ss", f"{meio:.2f}", "-i", origem, "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", saida])
    elif t == "audio":
        subprocess.run(ff + ["-i", origem, "-filter_complex", "showwavespic=s=480x200:colors=0x7d9cf0", "-frames:v", "1", saida])
    elif t == "imagem":
        subprocess.run(ff + ["-i", origem, "-frames:v", "1", "-vf", "scale='min(480,iw)':-2", "-q:v", "4", saida])
        if not os.path.exists(saida):  # HEIC e afins
            subprocess.run(["sips", "-s", "format", "jpeg", "-Z", "480", origem, "--out", saida], capture_output=True)
    if not os.path.exists(saida) and t != "link":
        # o Quick Look do macOS faz miniatura de quase tudo (PDF, documento, PSD)
        tmp = os.path.join(pasta, ".ql")
        os.makedirs(tmp, exist_ok=True)
        subprocess.run(["qlmanage", "-t", "-s", "480", "-o", tmp, origem], capture_output=True)
        png = glob.glob(os.path.join(glob.escape(tmp), "*.png"))
        if png:
            subprocess.run(ff + ["-i", png[0], "-q:v", "4", saida])
        shutil.rmtree(tmp, ignore_errors=True)
    return os.path.basename(saida) if os.path.exists(saida) else None


def baixa_imagem(url, saida):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": NAVEGADOR})
        with urllib.request.urlopen(req, timeout=20) as r, open(saida + ".tmp", "wb") as f:
            shutil.copyfileobj(r, f)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", saida + ".tmp", "-frames:v", "1",
                        "-vf", "scale='min(480,iw)':-2", "-q:v", "4", saida])
        os.remove(saida + ".tmp")
        return os.path.exists(saida)
    except Exception:
        return False


def pagina(url):
    """Título, imagem e autor de uma página (Open Graph), sem baixar mais nada."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": NAVEGADOR})
        with urllib.request.urlopen(req, timeout=20) as r:
            tipo = r.headers.get("Content-Type", "")
            if tipo.startswith("image/"):
                return {"imagem_direta": True}
            texto = r.read(600_000).decode("utf-8", "ignore")
    except Exception:
        return {}
    meta = {}
    for prop, chave in (("og:title", "titulo"), ("og:image", "imagem"), ("og:site_name", "site"),
                        ("og:description", "descricao"), ("twitter:image", "imagem")):
        m = re.search(r'<meta[^>]+(?:property|name)=["\']%s["\'][^>]*content=["\']([^"\']+)' % re.escape(prop), texto, re.I) \
            or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\']%s["\']' % re.escape(prop), texto, re.I)
        if m and chave not in meta:
            meta[chave] = html.unescape(m.group(1))
    if "titulo" not in meta:
        m = re.search(r"<title[^>]*>([^<]+)", texto, re.I)
        if m:
            meta["titulo"] = html.unescape(m.group(1)).strip()
    if meta.get("imagem"):
        meta["imagem"] = urllib.parse.urljoin(url, meta["imagem"])
    return meta


def info_link(url):
    """Título, imagem, autor e site de um link: Open Graph da página e, para vídeo (YouTube, TikTok, Instagram,
    Vimeo...), o que o yt-dlp lê sem baixar."""
    info = pagina(url)
    yd = ytdlp()
    if not info.get("imagem_direta") and (not info.get("imagem") or not info.get("titulo")) and yd:
        r = subprocess.run([yd, "-J", "--no-playlist", "--no-warnings", "--skip-download", url],
                           capture_output=True, text=True, timeout=60)
        try:
            j = json.loads(r.stdout) if r.returncode == 0 else {}
        except json.JSONDecodeError:
            j = {}
        for chave, valor in (("titulo", j.get("title")), ("imagem", j.get("thumbnail")),
                             ("autor", j.get("uploader") or j.get("channel")), ("site", j.get("extractor_key"))):
            if valor and not info.get(chave):
                info[chave] = valor
    return info


def ytdlp():
    local = os.path.join(RAIZ, ".ferramentas", "venv", "bin", "yt-dlp")
    return local if os.path.exists(local) else shutil.which("yt-dlp")


# ---------- varrer e cadastrar

def varre(estante, area=None):
    """Põe no índice o que está na pasta e tira o que sumiu. Devolve {'novas': [...], 'sumiram': [...], 'total': n}."""
    d = indice(estante)
    itens = d["itens"]
    por_caminho = {i["caminho"]: i for i in itens.values() if i.get("caminho") and not i.get("lixeira")}
    presentes = arquivos(estante)
    novas, sumiram = [], []
    faltando = {c: i for c, i in por_caminho.items() if c not in presentes}
    for rel in presentes:
        p = os.path.join(estante, rel)
        st = os.stat(p)
        if rel in por_caminho:
            item = por_caminho[rel]
            if item.get("tamanho") == st.st_size and (item.get("miniatura") or item.get("tipo") == "link"):
                continue
        else:
            # renomeado ou movido pelo Finder: mesmo tamanho e mesma extensão de um que sumiu
            par = next((c for c, i in faltando.items()
                        if i.get("tamanho") == st.st_size and os.path.splitext(c)[1].lower() == os.path.splitext(rel)[1].lower()), None)
            if par:
                item = faltando.pop(par)
                item["caminho"] = rel
            else:
                item = {"id": novo_id(rel), "caminho": rel, "titulo": os.path.splitext(os.path.basename(rel))[0],
                        "adicionado": agora(), "origem": "pasta", "nota": "", "tags": []}
                if area:
                    item["area"] = area
                itens[item["id"]] = item
                novas.append(item["id"])
        item["tipo"] = tipo_de(rel)
        item["tamanho"] = st.st_size
        if item["tipo"] == "link":
            item["link"] = url_de_atalho(p) or item.get("link")
        elif item["tipo"] in ("video", "audio", "imagem"):
            item.update(sonda(p))
        if item["tipo"] == "link" and item.get("link") and not item.get("miniatura"):
            info = info_link(item["link"])
            for k in ("site", "autor"):
                if info.get(k) and not item.get(k):
                    item[k] = info[k]
            if info.get("imagem"):
                os.makedirs(os.path.join(estante, ".miniaturas"), exist_ok=True)
                if baixa_imagem(info["imagem"], os.path.join(estante, ".miniaturas", item["id"] + ".jpg")):
                    item["miniatura"] = item["id"] + ".jpg"
        elif item["tipo"] != "link":
            item["miniatura"] = miniatura(estante, item)
    for c, item in faltando.items():
        sumiram.append(item.get("titulo") or c)
        itens.pop(item["id"], None)
    # links soltos em links.txt
    conhecidos = {i.get("link") for i in itens.values()}
    for url, texto, sub in links_de_texto(estante):
        if url in conhecidos:
            continue
        item = {"id": novo_id(url), "caminho": None, "link": url, "tipo": "link", "titulo": texto or url,
                "adicionado": agora(), "origem": "links.txt", "pasta": "" if sub == "." else sub, "nota": "", "tags": []}
        if area:
            item["area"] = area
        info = info_link(url)
        if info.get("titulo") and not texto:
            item["titulo"] = info["titulo"]
        for k in ("site", "autor"):
            if info.get(k):
                item[k] = info[k]
        os.makedirs(os.path.join(estante, ".miniaturas"), exist_ok=True)
        if info.get("imagem") and baixa_imagem(info["imagem"], os.path.join(estante, ".miniaturas", item["id"] + ".jpg")):
            item["miniatura"] = item["id"] + ".jpg"
        itens[item["id"]] = item
        conhecidos.add(url)
        novas.append(item["id"])
    grava_indice(estante, d)
    return {"novas": novas, "sumiram": sumiram, "total": sum(1 for i in itens.values() if not i.get("lixeira"))}


def adiciona_arquivo(estante, origem, sub="", nota="", area=None):
    """Copia um arquivo para a estante (o original fica onde está) e cadastra."""
    origem = os.path.abspath(origem)
    if not os.path.isfile(origem):
        raise FileNotFoundError(f"arquivo não encontrado: {origem}")
    destino_dir = os.path.join(estante, sub) if sub else estante
    if os.path.realpath(origem).startswith(os.path.realpath(estante) + os.sep):
        destino = origem  # já está na estante
    else:
        os.makedirs(destino_dir, exist_ok=True)
        base, ext = os.path.splitext(os.path.basename(origem))
        destino, n = os.path.join(destino_dir, base + ext), 2
        while os.path.exists(destino):
            destino, n = os.path.join(destino_dir, f"{base} {n}{ext}"), n + 1
        shutil.copy2(origem, destino)
    rel = os.path.relpath(destino, estante).replace(os.sep, "/")
    varre(estante, area)
    return _completa(estante, rel, nota=nota, origem_tipo="chat")


def adiciona_link(estante, url, sub="", nota="", area=None, baixar=True):
    """Vídeo de link: baixa (yt-dlp) com o título como nome. O resto: atalho .webloc com título e miniatura."""
    destino_dir = os.path.join(estante, sub) if sub else estante
    os.makedirs(destino_dir, exist_ok=True)
    meta, rel = {}, None
    yd = ytdlp()
    if baixar and yd:
        r = subprocess.run([yd, "-J", "--no-playlist", "--no-warnings", url], capture_output=True, text=True)
        if r.returncode == 0:
            try:
                j = json.loads(r.stdout)
                meta = {"titulo": j.get("title"), "autor": j.get("uploader") or j.get("channel"),
                        "duracao": j.get("duration"), "site": j.get("extractor_key")}
            except json.JSONDecodeError:
                pass
        if meta.get("titulo"):
            base = os.path.join(destino_dir, nome_de_arquivo(meta["titulo"]))
            r = subprocess.run([yd, "--no-playlist", "--no-warnings", "-f", "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b",
                                "--merge-output-format", "mp4", "-o", base + ".%(ext)s", url], capture_output=True, text=True)
            feitos = [p for p in glob.glob(glob.escape(base) + ".*") if not p.endswith((".part", ".ytdl"))]
            if r.returncode == 0 and feitos:
                rel = os.path.relpath(feitos[0], estante).replace(os.sep, "/")
    if not rel:
        info = pagina(url)
        if info.get("imagem_direta"):
            nome = nome_de_arquivo(os.path.basename(urllib.parse.urlparse(url).path)) or "imagem"
            p = os.path.join(destino_dir, nome)
            req = urllib.request.Request(url, headers={"User-Agent": NAVEGADOR})
            with urllib.request.urlopen(req, timeout=30) as r, open(p, "wb") as f:
                shutil.copyfileobj(r, f)
            rel = os.path.relpath(p, estante).replace(os.sep, "/")
        else:
            titulo = meta.get("titulo") or info.get("titulo") or urllib.parse.urlparse(url).netloc
            rel = os.path.relpath(grava_atalho(destino_dir, titulo, url), estante).replace(os.sep, "/")
            meta.setdefault("titulo", titulo)
    varre(estante, area)
    return _completa(estante, rel, nota=nota, origem_tipo="chat", link=url, **{k: v for k, v in meta.items() if v})


def _completa(estante, rel, nota="", origem_tipo="chat", link=None, **campos):
    d = indice(estante)
    item = next((i for i in d["itens"].values() if i.get("caminho") == rel), None)
    if not item:
        raise RuntimeError(f"não entrou no índice: {rel}")
    item["origem"] = origem_tipo
    if nota:
        item["nota"] = nota
    if link:
        item["link"] = link
    for k, v in campos.items():
        if k == "duracao" and item.get("duracao"):
            continue
        item[k] = v
    grava_indice(estante, d)
    return item


# ---------- organizar (a pasta manda: mover e apagar mexem no disco)

def lista(estante):
    d = indice(estante)
    itens = [i for i in d["itens"].values() if not i.get("lixeira")]
    for i in itens:
        i["pasta"] = os.path.dirname(i["caminho"]) if i.get("caminho") else i.get("pasta", "")
    pastas = sorted({os.path.relpath(r, estante).replace(os.sep, "/") for r, ds, _ in os.walk(estante)
                     if not any(p.startswith(".") for p in os.path.relpath(r, estante).split(os.sep))} - {"."}, key=str.lower)
    return {"itens": sorted(itens, key=lambda i: i.get("adicionado", ""), reverse=True), "pastas": pastas,
            "lixeira": [i for i in d["itens"].values() if i.get("lixeira")]}


def _seguro(estante, rel):
    p = os.path.realpath(os.path.join(estante, rel))
    if not (p == os.path.realpath(estante) or p.startswith(os.path.realpath(estante) + os.sep)):
        raise ValueError("caminho fora da estante")
    return p


def move(estante, ids, sub):
    sub = "/".join(s for s in (sub or "").replace("\\", "/").split("/") if s and s not in (".", ".."))
    d = indice(estante)
    for i in ids:
        item = d["itens"][i]
        if not item.get("caminho"):
            item["pasta"] = sub
            continue
        destino_dir = _seguro(estante, sub) if sub else estante
        os.makedirs(destino_dir, exist_ok=True)
        destino = os.path.join(destino_dir, os.path.basename(item["caminho"]))
        if os.path.exists(destino) and os.path.realpath(destino) != os.path.realpath(_seguro(estante, item["caminho"])):
            raise FileExistsError(f"já existe {os.path.basename(destino)} em {sub or 'raiz'}")
        shutil.move(_seguro(estante, item["caminho"]), destino)
        item["caminho"] = os.path.relpath(destino, estante).replace(os.sep, "/")
    grava_indice(estante, d)


def apaga(estante, ids):
    d = indice(estante)
    lixo = os.path.join(estante, ".lixeira")
    os.makedirs(lixo, exist_ok=True)
    for i in ids:
        item = d["itens"][i]
        if item.get("caminho"):
            destino = os.path.join(lixo, f"{i}__{os.path.basename(item['caminho'])}")
            shutil.move(_seguro(estante, item["caminho"]), destino)
            item["caminho_original"], item["caminho"] = item["caminho"], None
            item["na_lixeira"] = os.path.basename(destino)
        item["lixeira"] = agora()
    grava_indice(estante, d)


def restaura(estante, ids):
    d = indice(estante)
    for i in ids:
        item = d["itens"][i]
        if item.get("na_lixeira"):
            destino = _seguro(estante, item["caminho_original"])
            if os.path.exists(destino):
                base, ext = os.path.splitext(destino)
                destino = f"{base} (restaurado){ext}"
            os.makedirs(os.path.dirname(destino), exist_ok=True)
            shutil.move(os.path.join(estante, ".lixeira", item.pop("na_lixeira")), destino)
            item["caminho"] = os.path.relpath(destino, estante).replace(os.sep, "/")
            item.pop("caminho_original", None)
        item.pop("lixeira", None)
    grava_indice(estante, d)


def apaga_de_vez(estante, ids):
    d = indice(estante)
    for i in ids:
        item = d["itens"].pop(i)
        if item.get("na_lixeira"):
            os.remove(os.path.join(estante, ".lixeira", item["na_lixeira"]))
        m = os.path.join(estante, ".miniaturas", i + ".jpg")
        if os.path.exists(m):
            os.remove(m)
    grava_indice(estante, d)


def cria_pasta(estante, sub):
    os.makedirs(_seguro(estante, sub), exist_ok=True)


def renomeia_pasta(estante, de, para):
    a, b = _seguro(estante, de), _seguro(estante, para)
    if os.path.exists(b):
        raise FileExistsError(f"já existe a pasta {para}")
    os.makedirs(os.path.dirname(b), exist_ok=True)
    os.rename(a, b)
    d = indice(estante)
    for item in d["itens"].values():
        c = item.get("caminho") or ""
        if c.startswith(de.rstrip("/") + "/"):
            item["caminho"] = para.rstrip("/") + c[len(de.rstrip("/")):]
    grava_indice(estante, d)


def apaga_pasta(estante, sub):
    """Tira a pasta: o que estava dentro sobe um nível (nada é apagado)."""
    p = _seguro(estante, sub)
    pai = os.path.dirname(sub.rstrip("/"))
    d = indice(estante)
    ids = [i for i, item in d["itens"].items() if (item.get("caminho") or "").startswith(sub.rstrip("/") + "/")
           and os.path.dirname(item["caminho"]) == sub.rstrip("/")]
    move(estante, ids, pai)
    try:
        os.rmdir(p)
    except OSError:
        raise ValueError("a pasta ainda tem subpastas ou arquivos fora do índice; mova antes")


def edita(estante, item_id, **campos):
    d = indice(estante)
    d["itens"][item_id].update({k: v for k, v in campos.items() if k in ("titulo", "nota", "tags", "analisada")})
    grava_indice(estante, d)
    return d["itens"][item_id]


def resumo(estante, item):
    linhas = [f"## {item.get('titulo')}  ({item['id']})", f"- tipo: {item.get('tipo')}"]
    if item.get("caminho"):
        linhas.append(f"- arquivo: {os.path.join(estante, item['caminho'])}")
    if item.get("link"):
        linhas.append(f"- link: {item['link']}")
    for k, rot in (("area", "área"), ("autor", "autor"), ("nota", "nota"), ("analisada", "aprendida no acervo")):
        if item.get(k):
            linhas.append(f"- {rot}: {item[k]}")
    if item.get("duracao"):
        linhas.append(f"- duração: {item['duracao']} s")
    if item.get("miniatura"):
        linhas.append(f"- miniatura: {os.path.join(estante, '.miniaturas', item['miniatura'])}")
    return "\n".join(linhas)
