import sys, numpy as np
from PIL import Image
from scipy import ndimage as nd
for f in sys.argv[1:]:
    im=Image.open(f).convert('RGB'); im=im.resize((round(im.width*480/im.height),480),Image.BOX)
    im=np.asarray(im).astype(np.float32)/255; H,W=im.shape[:2]
    y=im @ np.array([.2126,.7152,.0722],np.float32)
    cy,cx=H//2,W//2; c=y[cy-H//6:cy+H//6,cx-W//6:cx+W//6].mean(); k=H//6
    cor=np.mean([y[:k,:k].mean(),y[:k,-k:].mean(),y[-k:,:k].mean(),y[-k:,-k:].mean()])
    print(f.split('/')[-1], 'brilho %.3f contraste %.3f sombras %.3f altas %.3f vinheta %.2f rgb %s'%(y.mean(),y.std(),np.percentile(y,5),np.percentile(y,95),cor/c, np.round(im.reshape(-1,3).mean(0),3)))
