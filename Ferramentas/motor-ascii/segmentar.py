# Silhueta inteira de cada objeto de uma foto (SAM 2), a partir de uma caixa por objeto. Roda no PC pela Ponte.
#   segmentar.py <foto> <objetos.json> <pasta de saída>
# objetos.json: {"nome": [x0, y0, x1, y1], ...} em pixels da foto. Grava obj_<nome>.png (branco = objeto).
import sys, json, os, numpy as np, torch
from PIL import Image
from transformers import Sam2Processor, Sam2Model

foto, objetos, saida = sys.argv[1:4]
os.makedirs(saida, exist_ok=True)
dev = 'cuda' if torch.cuda.is_available() else 'cpu'
modelo = 'facebook/sam2.1-hiera-large'
proc = Sam2Processor.from_pretrained(modelo); sam = Sam2Model.from_pretrained(modelo).to(dev).eval()
im = Image.open(foto).convert('RGB')
caixas = json.load(open(objetos))
nomes = list(caixas)
ent = proc(images=im, input_boxes=[[caixas[n] for n in nomes]], return_tensors='pt').to(dev)
with torch.inference_mode():
    out = sam(**ent, multimask_output=False)
masks = proc.post_process_masks(out.pred_masks.cpu(), ent['original_sizes'])[0]
for n, m in zip(nomes, masks):
    a = (m[0].numpy() > 0).astype(np.uint8) * 255
    Image.fromarray(a).save(os.path.join(saida, f'obj_{n}.png'))
    print('ok', n, round(float(a.mean() / 255), 4))
