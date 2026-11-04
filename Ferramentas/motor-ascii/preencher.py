# Fundo limpo para a sala 2.5D: refaz com o LaMa (big-lama) o que os cartões tiram da foto. Roda no PC pela Ponte.
#   preencher.py <modelo big-lama.pt> [--lado 1000] <foto> <buraco.png> <saida.png>   [mais trios foto buraco saida]
# O LaMa rende melhor perto da escala em que foi treinado: o buraco se refaz com o lado maior em --lado px e o remendo
# volta ampliado só para dentro do buraco (o resto da foto fica na resolução original).
import sys, numpy as np, torch
from PIL import Image

dev = 'cuda' if torch.cuda.is_available() else 'cpu'
lama = torch.jit.load(sys.argv[1], map_location=dev).eval()
args = sys.argv[2:]
lado = 1000
if args[0] == '--lado': lado = int(args[1]); args = args[2:]
for i in range(0, len(args), 3):
    foto, buraco, saida = args[i:i + 3]
    orig = Image.open(foto).convert('RGB'); Wo, Ho = orig.size
    e = min(1.0, lado / max(Wo, Ho)); W, H = round(Wo * e), round(Ho * e)
    im = orig.resize((W, H), Image.LANCZOS); bur = Image.open(buraco).convert('L')
    x = torch.from_numpy(np.asarray(im)).permute(2, 0, 1)[None].float().div(255)
    m = torch.from_numpy((np.asarray(bur.resize((W, H), Image.BILINEAR)) > 20).astype(np.float32))[None, None]
    ph, pw = (8 - H % 8) % 8, (8 - W % 8) % 8
    x = torch.nn.functional.pad(x, (0, pw, 0, ph), mode='reflect'); m = torch.nn.functional.pad(m, (0, pw, 0, ph), mode='reflect')
    with torch.inference_mode():
        y = lama(x.to(dev), m.to(dev))[0, :, :H, :W].clamp(0, 1)
    remendo = Image.fromarray((y.cpu().permute(1, 2, 0).numpy() * 255 + 0.5).astype(np.uint8)).resize((Wo, Ho), Image.LANCZOS)
    # fora do buraco fica a foto original, intacta
    mf = (np.asarray(bur) > 127).astype(np.float32)[..., None]
    final = np.asarray(remendo).astype(np.float32) * mf + np.asarray(orig).astype(np.float32) * (1 - mf)
    Image.fromarray(final.clip(0, 255).astype(np.uint8)).save(saida)
    print('ok', saida, (Wo, Ho), 'lama em', (W, H), dev)
