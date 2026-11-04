import subprocess, numpy as np, sys
f=sys.argv[1]; a=int(sys.argv[2]); b=int(sys.argv[3]); W,H=480,270
p=subprocess.Popen(['ffmpeg','-v','error','-i',f,'-vf',f'select=between(n\\,{a}\\,{b}),scale={W}:{H}:flags=area','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
prev=None; d=[]
while True:
    buf=p.stdout.read(W*H*3)
    if len(buf)<W*H*3: break
    x=np.frombuffer(buf,np.uint8).reshape(H,W,3).astype(np.float32)
    if prev is not None: d.append(np.abs(x-prev).mean())
    prev=x
d=np.array(d); med=np.array([np.median(d[max(0,i-6):i+7]) for i in range(len(d))])
r=d/(med+1e-3)
for i in np.argsort(-r)[:25]: print(a+i+1, round(float(d[i]),2), round(float(med[i]),2), round(float(r[i]),2))
