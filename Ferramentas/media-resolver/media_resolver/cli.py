import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import hashlib
import tempfile
import time
import subprocess
import sys
from .cache import Cache
from .config import Config
from .service import Resolver
from .sources import Sources
from .setup import serve, status, import_addons
from .util import ResolverError, atomic_json


def parser():
    p = argparse.ArgumentParser(description="Media Resolver local: fontes autorizadas → buffer compartilhado → clipe editorial")
    p.add_argument("--config", help="Arquivo de configuração privado; padrão em Application Support/MediaResolver")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    sub.add_parser("status")
    sub.add_parser("doctor")
    setup = sub.add_parser("setup")
    setup.add_argument("--port", type=int, default=17844)
    search = sub.add_parser("search")
    search.add_argument("title")
    search.add_argument("--type", choices=["series", "movie"], default="series")
    for name in ("resolve", "get-clip"):
        a = sub.add_parser(name)
        a.add_argument("title")
        a.add_argument("--season", type=int)
        a.add_argument("--episode", type=int)
        a.add_argument("--imdb-id", dest="media_id")
        if name == "get-clip":
            a.add_argument("--start", required=True)
            a.add_argument("--end", required=True)
            a.add_argument("--project-assets", required=True)
            a.add_argument("--candidate-id")
            a.add_argument("--before", type=float)
            a.add_argument("--after", type=float)
            a.add_argument("--preset", choices=["prores", "dnxhr", "h264"])
            a.add_argument("--fps")
            a.add_argument("--audio-track", type=int, default=0)
    imp = sub.add_parser("import-addons")
    imp.add_argument("file")
    exp = sub.add_parser("export-config")
    exp.add_argument("file")
    exp.add_argument("--include-secrets", action="store_true", help="Exportação privada reutilizável (600), nunca imprimir no chat")
    clean = sub.add_parser("cleanup")
    clean.add_argument("--apply", action="store_true")
    sub.add_parser("install-cleanup")
    sub.add_parser("install-setup-service")
    res = sub.add_parser("import-resolve")
    res.add_argument("provenance")
    res.add_argument("--project", required=True, help="Nome exato do projeto aberto")
    return p


def install_runtime(config):
    from .util import private_dir
    source = Path(__file__).resolve().parent.parent
    files = sorted((source / "media_resolver").glob("*.py")) + [source / "bin/media-resolver"]
    fingerprint = hashlib.sha256(b"".join(p.name.encode() + p.read_bytes() for p in files)).hexdigest()[:16]
    parent = private_dir(config.path.parent / "runtime")
    target = parent / fingerprint
    if not target.exists():
        staging = Path(tempfile.mkdtemp(prefix=".install-", dir=parent))
        try:
            (staging / "media_resolver").mkdir()
            (staging / "bin").mkdir()
            for file in files:
                relative = Path("bin/media-resolver") if file.name == "media-resolver" else Path("media_resolver") / file.name
                shutil.copyfile(file, staging / relative)
            (staging / "bin/media-resolver").chmod(0o700)
            try:
                os.rename(staging, target)
            except FileExistsError:
                pass
        finally:
            if staging.exists():
                shutil.rmtree(staging)
    return target / "bin/media-resolver"


def install_agent(config, command):
    from .util import private_dir
    label = "local.media-resolver." + command
    path = Path.home() / "Library/LaunchAgents" / (label + ".plist")
    path.parent.mkdir(parents=True, exist_ok=True)
    launcher = install_runtime(config)
    alias = Path.home() / ".local/bin/media-resolver"
    if alias.is_symlink() and ((config.path.parent / "runtime").resolve() in alias.resolve().parents
                              or alias.resolve() == Path(__file__).resolve().parent.parent / "bin/media-resolver"):
        temporary_alias = alias.with_name(".media-resolver-new-%s" % os.getpid())
        temporary_alias.symlink_to(launcher)
        os.replace(temporary_alias, alias)
    arguments = [sys.executable, str(launcher), "--config", str(config.path.resolve()), command]
    if command == "cleanup":
        arguments.append("--apply")
    data = {"Label": label, "ProgramArguments": arguments, "RunAtLoad": True,
            "ProcessType": "Background", "StandardOutPath": str(config.path.parent / (command+".log")),
            "StandardErrorPath": str(config.path.parent / (command+"-error.log")), "Umask": 0o077}
    if command == "cleanup":
        data["StartInterval"] = 86400
    else:
        data.update(KeepAlive=True, ThrottleInterval=30)
    encoded = plistlib.dumps(data)
    if path.exists() and path.read_bytes() != encoded:
        old = plistlib.loads(path.read_bytes())
        old_args = old.get("ProgramArguments", [])
        if old.get("Label") != label or str(config.path.resolve()) not in old_args or command not in old_args:
            raise ResolverError("Já existe um serviço diferente com este nome; preservado para revisão.")
        backup = private_dir(config.path.parent / "launchagent-backups") / (label+"-"+str(time.time_ns())+".plist")
        shutil.copyfile(path, backup)
        subprocess.run(["launchctl", "bootout", "gui/%s/%s" % (os.getuid(), label)], capture_output=True)
    if not path.exists() or path.read_bytes() != encoded:
        path.write_bytes(encoded)
        path.chmod(0o600)
    check = subprocess.run(["launchctl", "print", "gui/%s/%s" % (os.getuid(), label)], capture_output=True)
    if check.returncode:
        proc = subprocess.run(["launchctl", "bootstrap", "gui/%s" % os.getuid(), str(path)], capture_output=True)
        if proc.returncode:
            raise ResolverError("Serviço salvo, mas macOS não confirmou o carregamento.")
    return {"installed": True, "command": command, "launcher": str(launcher), "plist": str(path)}


def install_cleanup(config):
    return {**install_agent(config, "cleanup"), "interval_hours": 24}


def install_setup_service(config):
    return {**install_agent(config, "setup"), "url": "http://127.0.0.1:17844/"}


def main(argv=None):
    os.umask(0o077)
    args = vars(parser().parse_args(argv))
    command, config_path = args.pop("command"), args.pop("config")
    try:
        config = Config(config_path).initialize()
        if command == "setup":
            serve(config.path, **args)
            return
        if command in ("status", "init"):
            result = status(config)
        elif command == "doctor":
            from .clipping import executable
            result = {"python": sys.version.split()[0], "ffmpeg": executable("ffmpeg"), "ffprobe": executable("ffprobe"),
                      **status(config), "cache": Cache(config.cache_root, config.data["ttl_days"]).status()}
        elif command == "search":
            result = Sources(config).search(args["title"], args["type"])
        elif command == "resolve":
            resolver = Resolver(config.path)
            media, candidates = resolver.resolve(**args)
            result = {"media": media.public(), "candidates": [c.public() for c in candidates], "warnings": resolver.sources.warnings}
        elif command == "get-clip":
            result = Resolver(config.path).get_clip(**args)
        elif command == "cleanup":
            result = Cache(config.cache_root, config.data["ttl_days"]).cleanup(**args)
        elif command == "install-cleanup":
            result = install_cleanup(config)
        elif command == "install-setup-service":
            result = install_setup_service(config)
        elif command == "import-addons":
            result = import_addons(config, json.loads(Path(args["file"]).read_text()))
        elif command == "export-config":
            target = Path(args["file"]).expanduser()
            if target.exists():
                raise ResolverError("Destino de exportação já existe; escolha um novo arquivo.")
            if args["include_secrets"]:
                data = config.data
            else:
                data = {"diagnostic_only": True, **status(config)}
            atomic_json(target, data)
            result = {"exported": str(target.resolve()), "contains_secrets": args["include_secrets"]}
        elif command == "import-resolve":
            from .resolve import import_clip
            result = import_clip(args["provenance"], args["project"])
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except ResolverError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print('{"error":"Operação interrompida; entregas existentes preservadas."}', file=sys.stderr)
        return 130
    except Exception:
        print('{"error":"Falha local inesperada; verifique configuração e disponibilidade. Detalhes privados foram omitidos."}', file=sys.stderr)
        return 3
    return 0
