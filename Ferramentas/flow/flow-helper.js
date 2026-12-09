// Ajudante do Google Flow (Nano Banana 3). Roda dentro da aba do Flow logada (<SUA-CONTA-FLOW>),
// injetado pelo javascript_tool do Claude in Chrome. Opera pelo DOM, sem captura de tela.
// O Flow ignora clique sintético no botão de gerar (confere isTrusted), então o ciclo é híbrido:
//   1. await flowArmar("prompt")   -> escreve o prompt e devolve {x,y} do botão de gerar
//   2. clique real em (x,y) com o computer left_click
//   3. flowVigiar("nome", "/pasta") -> espera as imagens novas e grava os PNGs originais (=s0) na pasta
//   4. flowStatus()                -> {estado:'feito', arquivos:[...]} quando terminou
// Referências: flowRefs() faz o "Carregar" virar um input no DOM; depois file_upload nele.
// Os PNGs vão pelo flow-receptor.py (127.0.0.1:17860) direto para a pasta, como <nome>_NN.png.
(() => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const base = (s) => s.split('=')[0];
  const ativos = () =>
    [...new Set([...document.querySelectorAll('img')].filter((i) => i.src.includes('/asb/')).map((i) => base(i.src)))];
  // o original exige o authuser da conta na URL; sem ele volta 403
  const conta = () => (location.pathname.match(/\/u\/(\d+)\//) || [0, '0'])[1];
  const original = async (b) => {
    for (let t = 0; t < 5; t++) {
      const r = await fetch(`${b}=s0?authuser=${conta()}`, { credentials: 'include' });
      const bl = await r.blob();
      if (r.ok && bl.size > 20000 && bl.type.startsWith('image/')) return bl;
      await sleep(3000);
    }
    throw new Error('original não veio: ' + b.slice(-12));
  };
  // grava pelo receptor local (flow-receptor.py, 127.0.0.1:17860) direto na pasta de destino.
  // Pede uma vez a permissão "rede local" do Chrome para flow.google.com.
  window.flowBaixar = async (b, nomeArq, dest) => {
    const bl = await original(b);
    const r = await fetch(`http://127.0.0.1:17860/salvar?dest=${encodeURIComponent(dest)}&nome=${encodeURIComponent(nomeArq)}`,
      { method: 'POST', body: bl });
    const j = await r.json();
    if (!j.ok) throw new Error('receptor: ' + JSON.stringify(j));
    return { arquivo: j.arquivo, kb: j.kb };
  };
  const campo = () => document.querySelector('[role=textbox][aria-label="O que quer criar?"]');
  const botao = () => document.querySelector('button[type=submit][aria-label="Iniciar geração"]');

  window.flowArmar = async (prompt) => {
    const tb = campo();
    if (!tb) return { ok: false, erro: 'campo de prompt não achado (feche o painel do agente)' };
    window.__flowAntes = new Set(ativos());
    tb.focus();
    document.execCommand('selectAll', false, null);
    document.execCommand('insertText', false, prompt);
    await sleep(300);
    const r = botao().getBoundingClientRect();
    return { ok: tb.innerText.trim().length > 0, x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2) };
  };

  window.flowVigiar = (nome, dest, timeoutS = 240) => {
    const t0 = Date.now();
    window.__flowJob = { estado: 'rodando', nome };
    (async () => {
      while (Date.now() - t0 < timeoutS * 1000) {
        await sleep(3000);
        let novos = ativos().filter((b) => !window.__flowAntes.has(b));
        if (!novos.length) continue;
        await sleep(4000); // o lote chega junto
        novos = ativos().filter((b) => !window.__flowAntes.has(b));
        const arquivos = [];
        let k = 1;
        try {
          for (const b of novos) arquivos.push(await flowBaixar(b, `${nome}_${String(k++).padStart(2, '0')}.png`, dest));
        } catch (e) { window.__flowJob = { estado: 'erro', nome, erro: String(e), arquivos }; return; }
        window.__flowJob = { estado: 'feito', nome, s: Math.round((Date.now() - t0) / 1000), arquivos };
        return;
      }
      window.__flowJob = { estado: 'tempo esgotado', nome };
    })();
    return 'vigiando';
  };

  window.flowStatus = () => window.__flowJob || { estado: 'nada' };

  window.flowRefs = () => {
    if (!window.__flowPatched) {
      const oc = HTMLInputElement.prototype.click;
      HTMLInputElement.prototype.click = function () {
        if (this.type === 'file') {
          this.setAttribute('data-claude-upload', '1');
          if (!this.isConnected) { this.style.display = 'none'; document.body.appendChild(this); }
          return;
        }
        return oc.call(this);
      };
      window.__flowPatched = true;
    }
    return 'ok';
  };

  return 'flow-helper carregado';
})();
