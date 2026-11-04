# Devolve ao fundo limpo o grão da foto, só dentro do buraco que a LaMa preencheu.
# Uso: grao_buraco.py <pasta com fundo.png e buraco.png>...
import sys, numpy as np
from PIL import Image
from scipy import ndimage as nd
for f in sys.argv[1:]:
    im = np.asarray(Image.open(f + '/fundo.png').convert('RGB')).astype(np.float32)
    bur = np.asarray(Image.open(f + '/buraco.png').convert('L')) > 127
    y = im.mean(2); hf = y - nd.gaussian_filter(y, 1.2); loc = nd.uniform_filter(hf * hf, 15)
    # o grão se mede nas áreas lisas; teto em 4 porque galhos e bordas contam como ruído
    sd = min(float(np.sqrt(np.percentile(loc[~bur], 30))), 4.0)
    n = nd.gaussian_filter(np.random.default_rng(7).standard_normal(y.shape), 0.7); n = n / n.std() * sd
    m = nd.gaussian_filter(bur.astype(np.float32), 3)
    Image.fromarray(np.clip(im + (n * m)[..., None], 0, 255).astype(np.uint8)).save(f + '/fundo.png')
    print(f, 'grão', round(sd, 2))
