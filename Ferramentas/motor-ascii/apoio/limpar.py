import sys, subprocess, os, tempfile, numpy as np
from PIL import Image
forca = sys.argv[1]
for f in sys.argv[2:]:
    im = Image.open(f); a = im.getchannel('A') if im.mode == 'RGBA' else None
    t = tempfile.mktemp(suffix='.png'); o = tempfile.mktemp(suffix='.png')
    im.convert('RGB').save(t)
    subprocess.run(['nice', '-n', '10', 'ffmpeg', '-v', 'error', '-y', '-i', t, '-vf', f'format=yuv444p,nlmeans=s={forca}:p=7:r=15,unsharp=5:5:0.7:5:5:0,format=rgb24', o], check=True)
    r = Image.open(o).convert('RGB')
    if a is not None: r.putalpha(a)
    r.save(f if f.endswith('.png') else f, quality=95) if not f.endswith('.jpg') else r.save(f, quality=95)
    os.remove(t); os.remove(o); print('ok', f)
