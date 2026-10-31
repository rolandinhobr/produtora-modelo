# DaVinci Resolve: Mac e PC trabalhando juntos

Documento-mãe: `../CLAUDE.md`. O motor é a **Ponte** do Mac (skill global `ponte-pc`, comando `pc`, instalado em
`~/.local/share/ponte/`); a seção "DaVinci Resolve no PC" dela tem todos os detalhes e opções. Aqui fica como a
produtora usa. Vale em Edição e Animação (qualquer entrega montada no Resolve).

## A ideia

O Mac e o PC MONOBLOCO (RTX 5080) têm o mesmo **Resolve Studio 21.1**. O Resolve do Mac é a mesa do dono:
renderizar nele trava a edição. Então o trabalho se pica entre as duas máquinas, e as duas andam ao mesmo tempo:

- **Render vai para o PC** (`pc davinci render`, sem janela, NVENC): o dono segue editando no Mac.
- **Metade lá, metade cá**: timelines, versões ou entregas independentes se dividem (uma renderiza no PC enquanto a
  outra é montada ou renderizada no Mac).
- **Projeto inteiro no PC** (`pc davinci leva` → Claude do PC com o MCP `davinci` → `pc davinci devolve`): quando a
  tarefa é longa e não precisa da mesa do dono.
- **Podcast longo com cortes** (o caso típico): o episódio longo e os cortes são tarefas separadas. Um lado faz o
  vídeo longo, o outro faz os cortes, cada um no seu Resolve, lendo o mesmo bruto.

## Pré-requisito: o bruto mora no NAS

Desde 30/10/2026 a mídia da Produtora mora no NAS (`NAS ROLANDINHO/PRODUTORA ROLANDINHO/`, Padrão da Gestão de
Arquivos). Os dois Resolves leem o mesmo bruto direto de lá, sem cópia: o PC tem o *mapped mount* de
`/Volumes/NAS ROLANDINHO`, e o `pc davinci` não envia nada do que está no NAS. Medido em 29/10/2026 com o EP 07 (3
câmeras 4K): o Resolve do Mac renderizou a 4x o tempo real lendo do NAS, e o do PC abriu e renderizou o projeto sem
copiar 1 byte (antes, a primeira vez custava 214 GB e ~30 min). Não marque o projeto off-line no Drive. Mídia que só
existe no disco do Mac também funciona, mas o `pc davinci` copia o que falta (lento na primeira vez).

## Como se decide onde roda

- Sempre `pc onde davinci` antes, e siga a resposta (PC pausado em modo jogo fica fora).
- O dono escolhe o modo para todas as sessões com `/modo-davinci` (auto, mac ou pc; estado em
  `pc modo-davinci status`). Sem ele chamar, vale o **auto**.
- Rode `pc davinci render` com `run_in_background`: ele espera, traz o arquivo e mede (duração, áudio mudo).
  Confira o resultado antes de entregar.

## Não fazemos

- Renderizar no Resolve do Mac enquanto o dono edita, se o PC está livre.
- Usar o Resolve do PC quando alguém está mexendo nele com janela (a Ponte respeita; `--forcar` só com o dono pedindo).
- Mandar ao PC projeto com fontes do macOS (Avenir Next, SF, Baskerville...): o render falha lá; esse renderiza no Mac.
- Gravar mídia no Drive só para servir de cache do PC, ou copiar o bruto do NAS para o disco para o Resolve ler.

## Cuidados conhecidos

- Projeto que volta do PC pode abrir com mídia off-line no Mac: rode `pc davinci mapear-mac` com o Resolve do Mac fechado.
- Enquanto o Resolve do Mac renderiza, ele não exporta nem importa projeto (use `--drp` ou espere).
- A fila do Deliver vai junto com `--fila`, mas a taxa de bits não: entrega com bitrate exato pede `--preset`.
- **Taxa de reprodução em projeto criado por script**: a API muda a taxa da timeline
  (`timelineFrameRate`), mas recusa a de reprodução (`timelinePlaybackFrameRate` fica no padrão 24) e não a acerta
  sozinha. Com as duas diferentes (timeline 29,97, reprodução 24), o som tropeça ao tocar. Toda timeline montada por
  script termina com esta conferência, sem esperar o dono pedir: compare as duas taxas e, se não baterem, corrija
  antes de dizer que está pronto. A correção é o preset de projeto da taxa certa, aplicado com
  `SetProjectSettingsPreset` logo depois do `CreateProject`, antes de importar mídia; confira com `GetSetting`. Existe
  no Mac o preset **"Vertical 1080x1920 29,97"** (testado: timeline e reprodução 29,97, monitoração 1080p 29,97,
  1080x1920). Se o preset daquela taxa ainda não existir, peça ao dono uma vez: Project Settings › Master Settings ›
  Playback frame rate na taxa da timeline; depois salve com `SaveCurrentProjectSettingsAsNewPreset` para as próximas.
- `CreateProject` devolve `None` com outro projeto aberto: salve e feche o atual (`CloseProject`) antes de criar.
