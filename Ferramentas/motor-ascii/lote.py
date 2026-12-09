#!/usr/bin/env python3
# Render de um episódio inteiro: cada cena em pedaços, N processos ao mesmo tempo, e os pedaços emendados sem recodificar.
# Um processo do motor faz ~2,7 quadros/s em 4K, com qualquer codificador: o limite é levar o quadro da GPU ao Node. O ganho vem de vários processos.
#   lote.py <pasta das cenas> --saida <pasta> [--altura 2160] [--qps 60] [--procs 4] [--so a,b] [--formato 9:16] [--forca] [--local <pasta rápida>]
# Sai em 4K, a regra do canal, salvo --altura 1080 (teste). Com --local, um pedaço pronto é aproveitado na rodada seguinte.
# Sem --so, as cenas da montagem.json da pasta. Cena já feita (mp4 mais novo que o json) não refaz. O quadro N é sempre o mesmo, então a emenda não aparece.
import concurrent.futures as cf, json, os, signal, subprocess, sys, tempfile, time
AQUI = os.path.dirname(os.path.abspath(__file__)); WIN = sys.platform == "win32"
MOTOR = ["node", os.path.join(AQUI, "motor.mjs")]
FFMPEG, FFPROBE = os.environ.get("MOTOR_FFMPEG", "ffmpeg"), os.environ.get("MOTOR_FFPROBE", "ffprobe")
# medido em 07/11 contra referência sem perda: NVENC p6 cq16 SSIM 0,9984, PSNR 55,9 dB; x264 medium 80M 0,9973, 52,8 dB
ENC_PC = "-c:v h264_nvenc -preset p6 -tune hq -rc vbr -cq 16 -b:v 80M -maxrate 120M -bufsize 200M -profile:v high -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv"
ENC_MAC = "-c:v libx264 -preset veryfast -crf 15 -profile:v high -pix_fmt yuv420p -color_primaries bt709 -color_trc bt709 -colorspace bt709 -color_range tv"
a = sys.argv[1:]
def op(n, d=None):
    if n in a: i = a.index(n); v = a[i + 1]; del a[i:i + 2]; return v
    return d
def flag(n):
    if n in a: a.remove(n); return True
    return False
saida, qps, procs, so, formato, local, passo = op("--saida"), op("--qps"), int(op("--procs", 4 if WIN else 2)), op("--so"), op("--formato"), op("--local"), int(op("--pedaco", 600))
flag("--4k"); altura = op("--altura", "2160"); forca = flag("--forca"); pasta = a[0]
saida = saida or os.path.join(pasta, "render"); os.makedirs(saida, exist_ok=True)
cenas = so.split(",") if so else [m["cena"] for m in json.load(open(os.path.join(pasta, "montagem.json"), encoding="utf-8"))]
tmp = local or tempfile.mkdtemp(prefix="motor-lote-"); os.makedirs(tmp, exist_ok=True)
base = ["mundo", "--altura", altura, "--enc", ENC_PC if WIN else ENC_MAC] + (["--formato", formato] if formato else [])
def quadros(arq):
    r = subprocess.run([FFPROBE, "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets,width,height", "-of", "csv=p=0", arq], capture_output=True, text=True).stdout.strip().split(",")
    return (int(r[2]), int(r[0]), int(r[1])) if len(r) == 3 and r[2].isdigit() else (0, 0, 0)
def tamanho(J):
    a_, b_ = [int(x) for x in (formato or J.get("formato", "16:9")).split(":")]; h = int(altura)
    return (round(h * a_ / b_ / 2) * 2, h) if a_ >= b_ else (h, round(h * b_ / a_ / 2) * 2)
def pedaco(c, de, ate, arq, q, wh):
    if os.path.exists(arq) and quadros(arq) == (ate - de + 1, *wh): return True    # rodada anterior: não refaz
    for tent in range(3):
        cmd = [*MOTOR, "mundo", os.path.join(pasta, c + ".json"), *base[1:], "--qps", str(q), "--de", str(de), "--ate", str(ate), "--saida", arq]
        p = subprocess.Popen((["nice", "-n", "10"] if not WIN else []) + cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WIN else {"start_new_session": True}))
        try: _, err = p.communicate(timeout=max(600, (ate - de) * 3))
        except subprocess.TimeoutExpired:          # mata o grupo inteiro, senão o Chrome fica órfão na GPU
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True) if WIN else os.killpg(p.pid, signal.SIGKILL)
            _, err = p.communicate(); print(f"  {c} {de}-{ate}: travou, tentativa {tent + 1}", flush=True); continue
        if p.returncode == 0 and quadros(arq) == (ate - de + 1, *wh): return True
        print(f"  {c} {de}-{ate}: tentativa {tent + 1} falhou: {(err or '')[-200:]}", flush=True)
        if p.returncode == 3: break                # fonte do macOS: não adianta repetir no PC
    return False
fila, por_cena, inicio = [], {}, time.time()
for c in cenas:
    j = os.path.join(pasta, c + ".json"); s = os.path.join(saida, c + ".mp4"); J = json.load(open(j, encoding="utf-8")); q = int(qps or J.get("qps", 60))
    total = round(J["duracao"] * q); ps = []; wh = tamanho(J)
    if not forca and os.path.exists(s) and os.path.getmtime(s) > os.path.getmtime(j) and quadros(s) == (total, *wh): print(c, "já feita"); continue   # prévia de outro tamanho não conta
    for de in range(0, total, passo):
        arq = os.path.join(tmp, f"{c}_{de:07d}.mp4"); ps.append(arq); fila.append((c, de, min(total, de + passo) - 1, arq, q, wh))
    por_cena[c] = (ps, s, total)
ok = {}
with cf.ThreadPoolExecutor(procs) as ex:
    def seguro(t):
        try: return pedaco(*t)
        except Exception as e: print(f"  {t[0]} {t[1]}-{t[2]}: {e}", flush=True); return False
    for t, r in zip(fila, ex.map(seguro, fila)): ok[t[3]] = r
feitos = 0
for c, (ps, s, total) in por_cena.items():
    if not all(ok.get(p) for p in ps): print(c, "FALHOU; pedaços prontos ficam em", tmp); continue
    lista = os.path.join(tmp, c + ".txt")
    with open(lista, "w", encoding="utf-8") as f:
        for p in ps: f.write("file '" + p.replace("\\", "/") + "'\n")
    parte = s + ".parte.mp4"
    e = subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", "-movflags", "+faststart", parte], capture_output=True, text=True, encoding="utf-8", errors="replace")
    n = quadros(parte)[0] if e.returncode == 0 else 0
    if n != total: print(c, f"ERRO na emenda: {n} quadros, esperava {total}. {e.stderr[-200:]}. Pedaços ficam em {tmp}"); continue
    os.replace(parte, s); feitos += n
    for p in ps + [lista]: os.remove(p)
    print(c, "ok", n, "quadros", flush=True)
dt = time.time() - inicio
print(f"lote: {feitos} quadros em {dt:.0f} s ({feitos / max(dt, 1):.1f} q/s), {procs} processos")
if not local:
    try: os.rmdir(tmp)
    except OSError: pass
