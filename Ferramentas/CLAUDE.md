# Ferramentas

Ferramentas da Produtora Rolandinho, ativadas dentro das áreas. Documento-mãe: `../CLAUDE.md`. Cada ferramenta mora
na sua pasta (ou arquivo) daqui e diz em quais áreas vale; sem indicação, vale em todas.

| Ferramenta | O que faz | Como ativa | Áreas |
|---|---|---|---|
| Onboarding (`onboarding/`) | Primeira vez numa máquina: boas-vindas, escolhe onde a produtora mora, prepara as pastas e abre uma sessão por área para elas aparecerem na barra lateral do app | Começa sozinho na primeira mensagem enquanto não existe `.ferramentas/.onboarding`; `/onboarding` para refazer | Raiz |
| Retomada pós-limite (`retomada-limite/`) | Quando o limite de 5h volta, manda retomar as sessões que pararam por causa dele (e agentes que morreram) | Sozinho (tarefa agendada do app a cada 30 min + disparo no reset); `retomada-limite/LEIA-ME.md` | Todas |
| docs-sync (`docs-sync/`) | Documentação igual no Mac e no PC: a produtora e o `~/.claude` (repositório `claude-casa`) se commitam, puxam e enviam sozinhos pelo GitHub; conflito e nome que o Windows não aceita viram alerta, nunca se resolvem sozinhos | Sozinho (launchd, Agendador do PC, hooks de início e fim de turno, e a Ponte antes de cada tarefa); `pc docs` confere; `docs-sync/LEIA-ME.md` | Todas |
| Margem (`gpu/margem`) | Impede que trabalho pesado trave o computador principal: limite de 80% de CPU, por padrão | Ligada neste Mac; `gpu/margem ligar\|desligar\|estado` | Todas |
| Pasta do grupo (`grupos/`) | Sessão nova criada num grupo de projeto da barra lateral (os projetos que ganham grupo próprio) se muda sozinha para a pasta do projeto, porque o "+" do grupo abre na última pasta usada | Sozinho (hook UserPromptSubmit no `~/.claude/settings.json`); tabela `grupos/projetos.tsv`; teste `grupos/pasta-do-grupo.py --testar <local_id>`; regra em `../CLAUDE.md`, "Grupos de projeto" | Todas |
| `cadeia` | Lista os documentos que valem para um trabalho, do geral para o específico | `Ferramentas/cadeia <área> <projeto>[/<caminho>] [operador\|revisor]` ou `--geral` | Todas |
| Lição de Casa (`licao-de-casa/`) | Depois de uma aprovação com retrabalho, entende por que não saiu de primeira e registra a lição no nível certo | `/licao-de-casa` (manual) ou `/licao-de-casa auto` (automático em todas as sessões da produtora) | Todas |
| Caixa de ferramentas (`caixa/`) | Padrões preferidos de Edição e Animação (FFmpeg, transcrição com tempo de palavra, yt-dlp, Puppeteer, motor do HyperFrames, Smart Reframe), com transcritor e verificador | `caixa/CAIXA.md`; `caixa/instalar.sh` numa máquina nova; `caixa/verificar.sh`; `caixa/py caixa/transcrever.py` | Edição, Animação |
| Cortes de fala (`caixa/cortes_fala/`) | Cortar, remontar e conferir fala sem comer palavra, sem sobra e sem quebrar a entonação: mapa de fala do bruto (onde a voz fecha, onde fica no ar, tentativas abandonadas), ajuste automático das pontas e o ouvido, que confere toda emenda pelo som em lista de cortes de qualquer origem, na timeline do Resolve ou direto na voz do render. Obrigatório antes de mandar ao dono vídeo com emenda de fala | `/cortes-de-fala`; método em `Ilha de Edição/cortes-de-fala.md` | Edição, Animação, Áudio (toda entrega com fala cortada) |
| Ponte (global do Mac, fora desta pasta) | Mac e PC (Windows) trabalhando juntos: decide onde roda o trabalho pesado, manda para o PC, transcreve lá, espelha projetos; delega tarefas inteiras a um Claude, ao Codex ou à nuvem, quando configurados | skill global `ponte-pc`; comando `pc` (`~/.local/bin/pc`, instalado em `~/.local/share/ponte/`) | Todas |
| Geração de imagem (global do Mac, fora desta pasta) | GPT Image pelo Codex, com o login do ChatGPT, sem crédito de API: asset, personagem, cenário, limpar ou completar foto. Qualquer sessão pode usar sem o dono chamar | Skill `codex-image` ou `~/.local/bin/claude-codex-image --output x.png --prompt "..." [--reference y.png]`, com saída e referências na pasta atual, em segundo plano e uma por vez | Todas |
| Google Flow · Nano Banana 3 (`flow/`) | Imagem no Flow da conta <SUA-CONTA-FLOW>: fundo transparente real, até 14 referências, editor por objeto, camadas e SVG (estes pela interface). Conta Workspace Pro, mas 0 crédito mensal de Flow em 08/12/2026: 1K com alfa, sem crédito | Skill `flow-imagem`: `flow/flow-receptor` + `flow/flow-helper.js` injetado na aba do Chrome; PNGs gravados direto na pasta | Todas |
| DaVinci Resolve (`davinci/`) | O Resolve do Mac fica para o dono editar e o do PC renderiza e edita junto: render no PC, tarefas picadas entre as duas máquinas, projeto inteiro levado ao PC, podcast longo de um lado e cortes do outro. Lê o bruto direto do NAS, sem cópia | `davinci/DAVINCI.md`; pela Ponte do Mac: `pc onde davinci`, `pc davinci render\|leva\|devolve`; o dono escolhe o modo com `/modo-davinci` | Edição, Animação |
| Drive off-line (`drive_offline`) | Marca uma pasta do Google Drive como "disponível off-line" ou "somente on-line" sem clique (Mac pelo FileProvider; PC pelo menu do Explorer, via Ponte). **Na Produtora só se usa para soltar** (`unpin`): desde 30/10/2026 a mídia mora no NAS e nada da Produtora fica off-line; a Ponte não marca mais sozinha | `pc offline marca\|solta\|lista`; Mac: `~/.local/share/drive_offline/drive_offline "<pasta>" pin\|unpin\|estado`; PC: `drive_offline.ps1` pela Ponte (`~/.local/share/drive_offline/LEIA-ME.md`) | Gestão de Arquivos (todas) |
| NAS (`nas/`) | A casa da mídia da Produtora (`NAS ROLANDINHO/PRODUTORA ROLANDINHO/`: `ACERVO` sobe sozinho ao Drive pelo Cloud Sync, `BANCADA` guarda o `trabalho/`). Mantém o NAS montado no Mac, passa o `trabalho/` ao `ACERVO` na aprovação e faz a limpeza mensal, conferida no Drive arquivo por arquivo e só com o sim do dono | `nas/ROTINA.md`; `nas/nas.py estado\|candidatos\|conferir\|limpar\|aprovar`; LaunchAgent `br.rolandinho.nas-monta`; `nas/video-link <arquivo>` gera o link clicável (servidor local `video-server.py`, porta 17850) para ver o original do NAS sem copiar (não rode o servidor por LaunchAgent: o macOS barra a leitura do volume de rede); tarefa agendada "NAS · limpeza mensal" (dia 1) | Gestão de Arquivos (todas) |
| Media Resolver (`media-resolver/`) | Trechos de filmes e episódios (fontes do Stremio + TorBox) entregues como clipe na pasta de assets do projeto | `/media-resolver`; comando `media-resolver/media-resolver` | Edição, Animação |
| Revisar remoto (`revisar-remoto/`) | Revisão simples para quem está longe: artefato do claude.ai com o vídeo em pedaços, notas por timecode com desenho e decisão; cópia cheia no Drive | `/revisar-remoto [vídeo]`, e `/revisar-remoto ler` para trazer as notas | Qualquer entrega em vídeo |
| Motor de render (`motor-render/`) | Linha do tempo em JSON → arquivo final pela GPU numa passada (Mac: AVFoundation, Metal, VideoToolbox; PC: NVDEC, CUDA, NVENC, validado em 28/10; encoder pelo veredito do `/gpu`). Sem decisão estética: avalia cada bruto, converte só o necessário e para pedindo decisão quando a conversão muda a imagem | `/motor-render`; comando `motor-render/motor avaliar\|plano\|render`; formato em `motor-render/FORMATO.md` | Edição, Animação (qualquer entrega em vídeo) |
| Engenharia reversa (`engenharia-reversa/`) | Pega um vídeo de referência, pergunta o que interessa, mede, procura com ceticismo o que já está documentado, destrincha o resto e diz se aprendeu a refazer, o grau de replicação, a complexidade, a parte mais difícil e o que falta. Testes só em rodadas curtas | `/engenharia-reversa <link ou vídeo>`; coletor `engenharia-reversa/analisar.py coletar\|tira\|lado` | Todas (referência em vídeo) |
| Referências (`referencias/`) | As estantes dos projetos (pasta `referencias/` de cada projeto em cada área: o que o dono junta, ainda não analisado) e o acervo do que a produtora aprendeu (`Referências/` na raiz, fora do Git), num painel só para ver, organizar em pastas, apagar e escolher as que valem para a sessão | `/referencias [links ou arquivos]` e `/referencias painel`; `/engenharia-reversa galeria` abre nas aprendidas (porta 8768); comando `referencias/ref`; formato em `referencias/LEIA-ME.md` | Todas |
| Revisar (`revisar/`) | Revisão de vídeo no painel do navegador, em duas abas: Revisão (anotar por timecode, com desenho) e Editor (mexer no corte com os assets separados, preparado pelo Claude só quando pedido) | `/revisar [vídeo]` | Edição, Animação, Áudio, Arte (qualquer entrega em vídeo) |
| Emulação de filme (`emulacao-de-filme/`) | Look de película com a Osmo: os LUTs já exportados (fora do Git), quando usar e como aplicar no Resolve ou em código. Opcional: só a pedido do dono ou quando a estética serve ao vídeo | `emulacao-de-filme/EMULACAO.md` | Edição |
| Render na GPU (`gpu/`) | A regra de render da casa (GPU sempre que possível; CPU só com a GPU ocupada ou perda notável de qualidade, medida), receitas de decode, encode e filtro por máquina, a textura de película (grão + halation) na GPU igual à da CPU e o validador GPU × CPU | `/gpu`; `gpu/GPU.md`; comando `gpu/gpu sondar\|decode\|encode\|textura\|validar`; no PC pela Ponte, `gpu/textura_gpu_pc.sh` e `gpu/validar_pc.sh` | Todas |
| Motor ASCII (`motor-ascii/`) | Animação na estética "mundo em ASCII colorido": diorama 3D por semente (terreno, rio, pontes, arraial, exércitos que marcham), números e placas no cenário, câmera que mergulha do aberto ao close (modo textura) e entra em fotos de arquivo em 2.5D; o mesmo filtro sobre qualquer vídeo ou imagem. Render quadro a quadro, determinístico, imagem pela GPU | `motor-ascii/motor mundo <cena.json>\|filtro <vídeo>\|ver <cena.json>`; `motor-ascii/LEIA-ME.md` | Animação, Edição |
| Mesa Comercial (`Atendimento/Secretária Robótica/`, fora do Git) | A secretária comercial de e-mail: vigia as caixas (IMAP/SMTP), classifica, escreve respostas na voz do dono e conduz follow-ups, sempre com o ok dele antes de qualquer envio. Painel local, CLI dos agentes, voz e tabelas de preço | Duplo clique em `Atendimento/Secretária Robótica/Abrir Mesa Comercial.command` (painel em http://127.0.0.1:17850/); manual em `Atendimento/Secretária Robótica/CLAUDE.md` | Atendimento |

`areas.tsv` é a tabela de áreas que o `cadeia` usa. Área nova entra nela.

## Render

Render, encode e processamento de vídeo e áudio pesado seguem `gpu/GPU.md`: GPU sempre que possível, e a CPU só com
a GPU totalmente ocupada ou com perda notável de qualidade, medida pelo validador (a Ponte decide onde roda). Ali
estão as receitas por tarefa para o PC e o Mac e o jeito de medir qualidade; o que não estiver lá se decide em cada
caso, testando. O que a Ilha antiga mediu está guardado, só para consulta, em
`Ilha de Edição/_arquivo/LINHA-MESTRA (Ilha antiga)/render-no-mac.md`.

## Como as skills chegam às sessões

Tudo mora nesta pasta: as skills ficam em `.claude/skills/` (atalhos para `Ferramentas/<ferramenta>/`) e o gatilho
da Lição de Casa em `.claude/settings.json`, ambos na raiz da produtora. O que é de
cada máquina (configurações, chaves, caches, o Python e o Node da caixa) fica em `.ferramentas/`, fora do Git. Quem abre a produtora no Claude Code recebe as
duas coisas sem instalar nada fora dela. A exceção é a Ponte: ela é global do Mac (`~/.local/share/ponte/`, skill
`ponte-pc`), e os lembretes dos modos dela vêm dos gatilhos do `~/.claude/settings.json`.

## Lição de Casa

- A skill é `licao-de-casa/SKILL.md` e se recusa a rodar fora da produtora.
- O modo automático é o arquivo `licao-de-casa/.automatico` (de cada máquina, fora do Git). A regra está no
  documento-mãe: toda sessão confere esse arquivo ao fim de uma aprovação. O gatilho `licao-de-casa/lembrete.sh`
  reforça nas sessões abertas na raiz (os gatilhos do `.claude/settings.json` só chegam a elas).
- Cada rodada fica em `licao-de-casa/historico.md` (de cada máquina, fora do Git), de onde sai o "desfaz a lição de
  casa". Se não existir, a skill cria.

## Revisar: como está montada

- `revisar/SKILL.md` é a skill. `revisao/` é a página de anotação (porta 8766), `editor/` é o editor (porta 4760,
  comando `editor/bin/editor`, guia em `editor/GUIA.md`).
- A página não escreve no chat: ela deixa um aviso em `~/EDIT_WORK/_revisao/eventos/`, e o `vigia.py`, que a sessão
  roda em segundo plano, sai quando o aviso chega e acorda a sessão.
- O editor só nasce quando pedido: o Claude monta a linha do tempo a partir dos assets do projeto ou, sem eles, com o
  `montar_editor.py` (planos por detecção de cena e o som do vídeo).
- Portas próprias (8766 e 4760) para não esbarrar em versões antigas destas ferramentas.

## Referências: como está montado

- Duas fontes no mesmo painel: as **estantes** (`referencias/estante.py`: a pasta `referencias/` de cada projeto, que
  manda; o índice, as miniaturas e a lixeira ficam escondidos dentro dela) e o **acervo** das aprendidas
  (`referencias/acervo.py`, em `Referências/`). `referencias/SKILL.md` cuida das estantes;
  `engenharia-reversa/SKILL.md` é quem aprende e guarda no acervo.
- O painel segue o jeito da Revisar: a página deixa um aviso em `Referências/.eventos/` e o `referencias/vigia.py`,
  rodando em segundo plano na sessão que abriu o painel, sai e acorda essa sessão com a seleção. O `sessao` na URL
  e no vigia faz cada aviso acordar só a sessão que abriu aquele painel.
