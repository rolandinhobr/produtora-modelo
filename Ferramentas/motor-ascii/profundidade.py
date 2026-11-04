# Mapa de profundidade (Depth Anything V2) para fotos: grava PNG 16 bits, perto = claro.
import sys, numpy as np, torch
from PIL import Image
from transformers import pipeline
modelo = sys.argv[1]
pipe = pipeline("depth-estimation", model=modelo, device=0 if torch.cuda.is_available() else -1)
for entrada in sys.argv[2:]:
    im = Image.open(entrada).convert("RGB")
    r = pipe(im)
    d = r["predicted_depth"].squeeze().float().cpu().numpy()
    d = np.array(Image.fromarray(d).resize(im.size, Image.BICUBIC))
    d = (d - d.min()) / (d.max() - d.min() + 1e-6)
    saida = entrada.rsplit(".", 1)[0] + "_prof.png"
    Image.fromarray((d * 65535).astype(np.uint16)).save(saida)
    print("ok", saida, im.size, "cuda" if torch.cuda.is_available() else "cpu")
