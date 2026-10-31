#!/usr/bin/env python3
"""Render na GPU, para qualquer área: o que esta máquina tem, e as receitas de decode e encode pela GPU (GPU.md).

  gpu sondar                          placa, Vulkan, decoders e encoders que funcionam de verdade nesta máquina
  gpu decode <arquivo> [--json]       as opções de decode por hardware para esse arquivo, se saem iguais ao software
  gpu encode <perfil> [--json]        as opções de encode do perfil (previa, master, master-hevc, prores)
  gpu textura <entrada> <saída> ...   textura de película na GPU (textura_gpu.py)
  gpu shader <nivel> <altura>         o shader da textura
  gpu validar [vídeo] ...             textura GPU × CPU nesta máquina: imagem, grão, tempo e encode (validar.py)

O decode por hardware só é usado quando sai bit a bit igual ao software: a primeira vez que um tipo de arquivo
aparece (codec, perfil, formato, tamanho, versão do ffmpeg), 30 quadros são decodificados dos dois jeitos e
comparados por MD5; se o hardware desiste e volta para o software sem avisar, conta como não. O resultado fica em
.ferramentas/gpu/decode.json; sem igualdade, a resposta é o software (lista vazia).
O encode segue o veredito do validador por perfil; sem medida, a CPU (troca medida, GPU.md).
"""
from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import textura_gpu as T  # noqa: E402


def main(argv: list[str]) -> int:
    T.utf8()
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, resto = argv[0], argv[1:]
    js = "--json" in resto
    resto = [x for x in resto if x != "--json"]
    if cmd == "sondar":
        cap = T.sondar()
        cap["vulkan"] = T.vulkan_dispositivo(cap["ffmpeg"]) if cap["libplacebo"] else ""
        cap["veredito_encode"] = T._veredito().get("codificador", {})
        cap["textura_validada"] = T.textura_validada(cap) or "sim"
        print(json.dumps(cap, ensure_ascii=False, indent=1))
        return 0
    if cmd == "decode" and resto:
        op, motivo = T.decode_confere(resto[0])
        print(json.dumps({"opcoes": op, "motivo": motivo}, ensure_ascii=False) if js else shlex.join(op))
        if not js:
            print(f"gpu decode: {motivo}", file=sys.stderr)
        return 0
    if cmd == "encode" and resto and resto[0] in T.PERFIS:
        quer = resto[1] if len(resto) > 1 else "auto"
        nome, args, fmt = T.codificador(resto[0], T.sondar(), quer)
        out = {"codificador": nome, "opcoes": [*args, "-pix_fmt", fmt, *T.ETIQUETAS]}
        print(json.dumps(out, ensure_ascii=False) if js else shlex.join(out["opcoes"]))
        return 0
    if cmd in ("textura", "shader", "filtro"):
        return T.main(resto if cmd == "textura" else [cmd, *resto])
    if cmd == "validar":
        sys.argv = [str(AQUI / "validar.py"), *resto]
        import validar
        return validar.main()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
