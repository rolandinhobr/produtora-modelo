import subprocess, numpy as np, sys
f=sys.argv[1]; a=int(sys.argv[2]); b=int(sys.argv[3]); W,H=960,540
p=subprocess.Popen(['ffmpeg','-v','error','-i',f,'-vf',f'select=between(n\\,{a}\\,{b}),scale={W}:{H}:flags=area','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
fr=[]
while True:
    buf=p.stdout.read(W*H*3)
    if len(buf)<W*H*3: break
    fr.append(np.frombuffer(buf,np.uint8).reshape(H,W,3).astype(np.int16))
BY,BX=12,16; bh,bw=H//BY,W//BX
res=[]
for i in range(1,len(fr)-1):
    d1=np.abs(fr[i]-fr[i-1]).mean(2); d2=np.abs(fr[i+1]-fr[i]).mean(2); d0=np.abs(fr[i+1]-fr[i-1]).mean(2)
    # quadro que vai e volta: d1 e d2 grandes, d0 pequeno
    g=np.minimum(d1,d2)-d0
    gb=g[:BY*bh,:BX*bw].reshape(BY,bh,BX,bw).mean((1,3))
    k=np.unravel_index(gb.argmax(),gb.shape)
    res.append((gb.max(),a+i,k))
res.sort(reverse=True)
for r in res[:30]: print(r[1], round(float(r[0]),2), r[2])
