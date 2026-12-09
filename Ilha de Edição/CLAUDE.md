# Ilha de Edição

Área da Produtora Rolandinho (documento-mãe: `../CLAUDE.md`). Faz: montagem, ritmo, corte, texto na tela e finalização do vídeo.

- **Operador:** `editor.md`, regras gerais da casa para quem faz (principalmente o que não fazemos).
- **Revisor:** `revisor.md`, como esta área revisa.
- **Projetos:** esta pasta guarda só o geral da área. O que é de um projeto mora nele, em `Projetos/<PROJETO>/<ANO>/<FRENTE>/`: a
  documentação da área fica em `documentação/Ilha de Edição.md` de cada nível (projeto, frente, entrega), só quando há
  decisão a registrar. Referências da frente, em `Projetos/<PROJETO>/<ANO>/<FRENTE>/referencias/` (`/referencias`).
- **Ferramentas:** caixa da área em `Ferramentas/caixa/CAIXA.md` (padrões preferidos, não obrigações). Projeto no
  DaVinci Resolve divide o trabalho entre Mac e PC: `Ferramentas/davinci/DAVINCI.md`. Arquivo final de uma
  montagem decidida: motor de render (`/motor-render`, `Ferramentas/motor-render/`), que só executa a linha do tempo.
  Render, encode e textura de película pela GPU: `/gpu` (`Ferramentas/gpu/GPU.md`).
- **Arquivo:** `_arquivo/` guarda a documentação desta área em projetos encerrados. Não se lê por padrão; só quando o
  o dono pede uma consulta, começando por `_arquivo/ÍNDICE.md`.
- **Rotina de aprovação:** o vídeo só chega ao dono depois de 2 rodadas de revisão, feitas por agente Opus com
  esforço Médio, ou depois de tirar nota 8 ou mais, o que vier primeiro. As 2 rodadas valem qualquer que seja a nota:
  aplicada a lista da segunda, o vídeo vai ao dono com a nota e o que ficou de fora, sem rodada a mais por conta própria. Falta documentar o que o registro da entrega precisa ter. Os arquivos seguem a Gestão de Arquivos (`Gestão de Arquivos/`). O último passo é sempre a Lição de Casa (`Ferramentas/licao-de-casa/`).
- **Antes de levar uma versão ao dono, pergunte o fluxo**. A pergunta é sempre esta, com essas palavras: "Vamos pelo
  fluxo rápido (aprovação via prévia) ou pelo fluxo completo (você recebe a versão final em 4k e efeitos)?".
  - **Só pergunte se o master passa de 15 min**. Antes, projete o tempo do master (render,
    grão, cópia ao NAS) pelas medições da máquina e das versões anteriores. Até 15 min, vá direto pelo fluxo
    completo, sem perguntar, e diga na entrega que foi assim; acima de 15 min, faça a pergunta.
  - **Ao perguntar, já comece a prévia do fluxo rápido**, sem esperar a resposta. Se ele escolher
    o rápido, ela já está pronta ou quase; se escolher o completo, troque para o master.
  - **Fluxo rápido:**
    - a revisão é feita na prévia leve, em 1080p e com bitrate baixo;
    - a cor e o grão, que somem em 1080p, se aprovam numa amostra 4K de ~30 s;
    - o master 4K sai uma vez só, depois do ok.
  - **Fluxo completo:** o master 4K com efeitos sai antes de ir ao dono.
  - **Nos dois fluxos:**
    - as rodadas internas do revisor usam a prévia;
    - o master é renderizado e recebe o grão no PC numa passada só e vai direto para a BANCADA do NAS, sem voltar
      inteiro ao Mac.
  - Enquanto a resposta não vem, a sessão segue no que não depende dela.
- **A nota do revisor tem duas partes:** a **retenção pelo básico** (qualquer ❌ da passagem técnica, como quadro de
  outra cena, palavra comida, preto ou nível fora do alvo, trava a nota de hoje em no máximo 5, "retida pelo básico";
  regra do agente `revisor-de-video`) e o **julgamento de edição e editorial**, a nota que o vídeo teria sem esse erro.
  O revisor diz as duas (ex.: "5, retida pelo básico; 7,5 sem ele") e o teto. O 5 da retenção não é o 5 da escala
  ("problemas que o espectador sente"): diz só que sobra um erro técnico.
