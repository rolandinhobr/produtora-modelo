# Gestão de Arquivos

Área da Produtora Rolandinho (documento-mãe: `../CLAUDE.md`). Cuida de onde moram os arquivos de um projeto, da
criação da pasta à aprovação e à limpeza. Este documento vale para todos, sempre: a cadeia o entrega em qualquer
trabalho (`Ferramentas/cadeia`), e toda aprovação passa por ele.

**Desde 30/10/2026 a mídia da Produtora mora no NAS** (Padrão, abaixo). O Drive deixou de ser a casa da mídia: virou
a cópia de fora e a vitrine, e quem manda para lá é o próprio NAS. Nenhuma máquina guarda cópia off-line do Drive.

## Como funciona num projeto

- Todo projeto nasce na **Padrão**, sem pergunta, mas com aviso: na abertura de toda tarefa de projeto
  (`../CLAUDE.md`, Abertura de tarefa) a sessão mostra o caminho no NAS, as pastas e o que vai para onde. Sem
  comentário do dono, segue a Padrão; se ele mudar algo, muda só isso e grava na `documentação/Gestão de Arquivos.md`
  do nível certo; se o assunto pedir conversa mais longa, abre-se uma sessão aqui, na pasta da área e no grupo
  "Produtora · Gestão de Arquivos".
- A opção fica em `documentação/Gestão de Arquivos.md` da frente (ou do projeto, se valer para todas as frentes;
  molde em `_modelos/projeto/documentação/`) e anotada na ficha. Daí em diante, tudo daquele nível segue essa opção.
- Entrega que precisar de outra lógica ganha o mesmo arquivo na `documentação/` dela, que soma à do projeto.
- **Fim do projeto**: a documentação vai para o arquivo (`Projetos/_arquivo/` e `<Área>/_arquivo/`, com uma linha no
  `ÍNDICE.md` de cada um), como manda o documento-mãe em Arquivo de documentação.

## Inegociáveis

- Em todo projeto, os arquivos de todos os departamentos ficam organizados dentro do projeto, na mesma árvore. Isso
  inclui render, intermediário, teste e revisão: nada de projeto mora em pasta solta do Mac ou do PC
  (`~/Movies/RENDERS`, `~/EDIT_WORK`, área da Ponte). Única exceção: o cache e a mídia otimizada do Resolve.
- **A mídia mora no NAS**, em `NAS ROLANDINHO/PRODUTORA ROLANDINHO/`, pasta exclusiva da Produtora: `ACERVO/` sobe sozinho para o Drive; `BANCADA/` guarda o `trabalho/` de cada entrega e não sobe.
  Mac e PC leem e gravam direto no NAS, sem cópia off-line do Drive nas máquinas.
- **Quem manda ao Drive é o NAS**, pela tarefa "PRODUTORA ROLANDINHO" do Cloud Sync (`ACERVO` →
  `Drive/TRABALHO/PRODUTORA ROLANDINHO`), em "Carregar apenas alterações locais" com "Não remova os arquivos da pasta de
  destino quando forem removidos da pasta de origem". É essa segunda opção que deixa limpar o NAS sem apagar o Drive:
  antes de qualquer limpeza, confira que ela continua ligada (`sync_direction = 4`, ver Rotina mensal).
- **As outras tarefas do Cloud Sync não se mexem** (`/video/BACKUP LUCAS APE`, `/INFINITAMENTE/UPLOAD`,
  `/NAS ROLANDINHO/EDIÇÃO`): não são da Produtora. A do INFINITAMENTE é de mão dupla: apagar lá no
  NAS apaga no Drive.
- **Nada sai do NAS sem estar no Drive**, conferido arquivo por arquivo (caminho, tamanho e checksum) e com o sim do
  o dono; sai sempre para a Lixeira do NAS (`#recycle`), nunca com `rm`. Caminho: a Rotina mensal (abaixo).
- Arquivo de saída para o cliente: `AAAAMMDD_{job}_v{N}.{extensão}`. O aprovado leva `vFinal` no lugar de `v{N}`.
- Mídia nunca vai pelo Git; documento de decisão (ficha, `documentação/`, `ENTREGA.md`, pedidos) nunca sai do Git.
- **A documentação é a mesma no Mac e no PC**, nas duas contas: produtora e `~/.claude` se sincronizam sozinhos pelo
  GitHub (`Ferramentas/docs-sync/LEIA-ME.md`), e nenhuma tarefa vai ao PC com documentação diferente da do Mac. Aviso
  de divergência ou conflito para o trabalho: mostre ao dono e só resolva com a escolha dele.

## Não fazemos

- Marcar pasta da Produtora como "disponível off-line" no Drive, no Mac ou no PC: isso enchia os dois discos (Mac com
  1,4 TB e PC com 1 TB de cópias em 30/10/2026). A Ponte não marca mais sozinha (`pc.py`, 30/10/2026).
- Gravar mídia de projeto direto na pasta do Drive: entra no `ACERVO` do NAS e o Cloud Sync leva.
- Render, intermediário ou teste no `ACERVO` (tudo ali sobe para o Drive a cada versão): vai para a `BANCADA`.
- Mídia de projeto só no disco do Mac ou do PC. A exceção é a cópia de trabalho de uma tarefa que precisa de SSD
  (Costume), e ela volta ao NAS no fim da versão.
- Repositório Git dentro do NAS ou do Drive: a pasta do projeto em `Projetos/` fica local; só a mídia mora no NAS.
- Nome de arquivo ou pasta que o Windows não aceita (ponto ou espaço no fim, `: * ? " < > |`): o PC não consegue
  criá-lo e o `docs-sync` o barra.
- Varrer o Drive (`grep`, `find`, `rg`, `du`) nem pelos atalhos: atola o `fileproviderd`. No NAS pode, pelo SSH.

## Costume / Gosto e referências

- **Ler direto do NAS é o normal**, também para editar. Medido em 29/10/2026 (piloto do EP 07, 3 câmeras 4K com 26 MB/s
  juntas): cada máquina lê ~100 MB/s do NAS (os dois cabos dele estão juntos, ALB), o Resolve do Mac e o do PC abrem e
  renderizam o projeto sem copiar nada, e a Sony 4:2:2 decodifica só ~15% mais devagar que do SSD.
- **Quando copiar para o disco:** muitos arquivos pequenos (sequências de imagem, oficina de motor), ProRes 4K em
  várias trilhas ao mesmo tempo, ou trabalho fora de casa. Copia-se só a pasta da tarefa (`rsync -rt` do NAS para
  `~/Arquivos/.bancada-local/<entrega>/`), trabalha-se ali e devolve-se ao NAS no fim de cada versão; a cópia local sai
  (Lixeira) quando a versão volta. Nunca fica cópia esquecida.
- Brutos, arte e saída entram no `ACERVO` desde o primeiro dia; o `trabalho/` fica na `BANCADA` e só passa ao `ACERVO`
  na aprovação.
- Limpeza do que sobrou nas máquinas (revisões e afins): antes, pergunta-se ao dono. Exceção: o cache do Resolve, que
  se apaga sempre na aprovação.
- Envio ao YouTube: o vídeo sobe não listado e só fica público depois da escolha do dono. No envio: legenda pt-BR,
  thumb e teste A/B, playlist, monetização, questionário de anúncios (as respostas não mudam depois), conteúdo
  alterado/IA, público infantil, idioma, publi paga marcada e checagem de direitos. Versão substituída vai para
  privado e sai da playlist. O resultado do envio fica numa pasta `youtube_envio_vN/` da entrega.
- **Fora de casa:** o NAS só chega pelo Tailscale, devagar. Antes de sair, copie a pasta da tarefa (acima); o trabalho
  pesado vai ao PC pela Ponte, que está ao lado do NAS.

## Opções

### Padrão: o NAS é a casa da mídia

**Onde.** NAS Synology DS918+ (`<IP-DO-NAS>`, 6 TB livres em 30/10/2026), compartilhamento `NAS ROLANDINHO`, pasta
`PRODUTORA ROLANDINHO/`. No Mac: `/Volumes/NAS ROLANDINHO/PRODUTORA ROLANDINHO/` (montado sozinho a cada 2 min pelo
`Ferramentas/nas/nas-monta.sh`, LaunchAgent `br.rolandinho.nas-monta`); no PC:
`\\<IP-DO-NAS>\NAS ROLANDINHO\PRODUTORA ROLANDINHO\`. Duas raízes, cada uma com a mesma árvore de `Projetos/`:

| Raiz | O que guarda | Sobe para o Drive? |
|---|---|---|
| `ACERVO/<PROJETO>/<ANO>/<FRENTE>/` | `BRUTOS`, `ARTE`, `ROTEIRO`, `[COMPARTILHADO] ENTREGAS` e, em `EDIÇÃO/<ENTREGA>/`, a `saida/` e as outras pastas da entrega | Sim, sozinho, para `TRABALHO/PRODUTORA ROLANDINHO/` (mesma árvore) |
| `BANCADA/<PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA>/trabalho/` | render, intermediário, teste, geração de IA em andamento | Não, até a aprovação |

**1. Criação (no cadastro, junto com `Projetos/<PROJETO>/<ANO>/<FRENTE>/`).** Crie no `ACERVO` a árvore com as quatro
pastas de mídia da frente e ligue cada uma por **link simbólico com o mesmo nome**:

| Na frente (`Projetos/<PROJETO>/<ANO>/<FRENTE>/`) | É |
|---|---|
| `BRUTOS`, `ARTE`, `ROTEIRO`, `[COMPARTILHADO] ENTREGAS` | atalho para a pasta de mesmo nome no `ACERVO` |
| `EDIÇÃO/` | pasta de verdade (guarda o `ENTREGA.md` e a `documentação/` de cada entrega) |
| `EDIÇÃO/<ENTREGA>/trabalho` | atalho para a mesma entrega na `BANCADA` |
| `EDIÇÃO/<ENTREGA>/<pasta>` | atalho para as outras pastas da entrega no `ACERVO` (`saida/` ou as que ela tiver) |

`N="/Volumes/NAS ROLANDINHO/PRODUTORA ROLANDINHO"; mkdir -p "$N/ACERVO/<PROJETO>/<ANO>/<FRENTE>/BRUTOS" && ln -s
"$(python3 -c 'import sys,unicodedata;print(unicodedata.normalize("NFD",sys.argv[1]))' "$N/ACERVO/<PROJETO>/<ANO>/<FRENTE>/BRUTOS")"
"Projetos/<PROJETO>/<ANO>/<FRENTE>/BRUTOS"`. **O destino do atalho vai sempre em NFD** (acento separado da letra): o
cliente SMB do Mac nem sempre acha nome acentuado escrito em NFC ("EDIÇÃO", "MEU PROJETO") e acha sempre em NFD.
Depois de criar ou trocar atalhos, rode `Ferramentas/nas/nas-renovar.py`, que regrava em NFD o que estiver em NFC e
diz o que não abre. Script que monta caminho do NAS à mão passa por `unicodedata.normalize("NFD", ...)`; para o PC
tanto faz, e a Ponte converte sozinha. Os links de cada entrega
nascem com ela (`trabalho` na `BANCADA`, `saida` no `ACERVO`). Scripts, Resolve e `/revisar` usam sempre o caminho
daqui (`Projetos/...`), nunca o do NAS: assim nada muda quando o `trabalho/` passa da `BANCADA` ao `ACERVO`. O Git não
leva link nem mídia. `referencias/`, `pedidos/` e `revisao/` ficam locais, dentro do projeto. Pasta nova no Drive não
se cria à mão: o Cloud Sync cria a mesma árvore lá quando o primeiro arquivo sobe.

**2. Trabalho.** Lendo e gravando direto no NAS (Costume). Render, intermediário (vídeo sem textura, voz tratada,
grafismo renderizado) e teste de qualquer área vão para `trabalho/`; versão para revisão e final, para `saida/`;
asset pronto para usar, para `ARTE`. O que não couber aqui se pergunta ao dono, sem abrir pasta fora.

**3. PC.** Lê o mesmo material pelo caminho UNC; a Ponte traduz `/Volumes/NAS ROLANDINHO/...` sozinha, e o
`pc davinci` liga a mídia do NAS sem copiar nada (o EP 07 renderizou no PC em 29/10/2026 sem enviar 1 byte). Para a
Produtora o espelho da Ponte não é preciso: o `trabalho/` já está no NAS. Os links de `Projetos/` não vão pelo Git;
no PC, recrie os que o trabalho usar apontando para o UNC.

**4. Envio ao Drive.** Sozinho e contínuo, pelo Cloud Sync do NAS (tarefa 22). Arquivo que já existia no Drive com o
mesmo conteúdo não sobe de novo nem duplica: o Cloud Sync liga ao mesmo arquivo (testado em 29/10/2026). O registro
da tarefa (`/volume1/@cloudsync/session/22/event-db.sqlite`, tabela `event_info`) guarda caminho, tamanho, md5 e id
no Drive de cada arquivo que subiu; é por ele que se confere (`Ferramentas/nas/nas.py conferir`).

**5. Aprovação.** Aprovado o vídeo:
1. Limpeza antes, sem perguntar: a aprovação já é a ordem do dono para ela. Vai para a Lixeira do NAS tudo o que a versão final não usa (prévias, intermediários e masters de versões
   anteriores, testes, peças substituídas). Fica tudo o que permite mexer na versão final: brutos, inserts, peças e
   sons em uso, scripts, linha do tempo e intermediário da versão aprovada. Na dúvida se a versão final usa um
   arquivo, ele fica. Na entrega, diga ao dono o que saiu e quanto.
2. Nada pode estar gravando na pasta (render, Resolve com o projeto aberto, sessão trabalhando nela).
3. Passe o `trabalho/` da `BANCADA` ao `ACERVO`, no mesmo lugar da árvore: `Ferramentas/nas/nas.py aprovar
   "<entrega em Projetos/>"`. É um `mv` no mesmo volume do NAS (instantâneo); o atalho em `Projetos/` passa a apontar
   para o `ACERVO` e o Cloud Sync sobe tudo.
4. O cache do Resolve se apaga sempre, sem perguntar, no Mac e no PC: cache de render (`CacheClip`)
   e mídia otimizada (Resolve: Playback > Delete Render Cache > All). Nada que impeça reabrir o projeto sai: projeto e
   `.drp`, bruto, proxy, render usado na timeline, still, LUT, fonte. Na dúvida se o projeto usa um arquivo, pergunte.
5. Depois, o arquivo de documentação (Como funciona, acima).
A cópia no NAS **não** sai na aprovação: sai na Rotina mensal, depois de conferida no Drive.
Qualquer sessão faz a limpeza e o `nas.py` sem pedir licença: o `~/.claude/settings.json` libera o `ssh` do NAS e o
`nas.py`, também no modo automático.

**6. Rotina mensal: limpeza do NAS.** No dia 1 de cada mês uma tarefa agendada do app abre a
rotina (começou mensal; o dono encurta se o NAS encher). Passo a passo em `Ferramentas/nas/ROTINA.md`:
1. `nas.py candidatos`: entregas e pastas do `ACERVO` sem mudança há 30 dias ou mais, com o estado do `ENTREGA.md` e o
   tamanho. Entra só o que terminou (aprovado, publicado ou parado de vez); na dúvida, fica.
2. `nas.py conferir`: para cada candidato, confere que a tarefa 22 continua só envio e sem apagar no destino, e que cada
   arquivo está no registro do Cloud Sync com o mesmo tamanho e o mesmo md5 do arquivo no NAS (o md5 do NAS se calcula
   na hora). Um arquivo que falhe segura a pasta inteira.
3. Relatório ao dono: o que é, quanto ocupa, conferido ou não. **Só sai com o sim dele**, item por item.
4. `nas.py limpar --plano <arquivo> --sim`: move o que ele aprovou para a Lixeira do NAS (`#recycle`, mesmo caminho) e
   repõe os atalhos de `Projetos/` apontando para a pasta do Drive (somente on-line), para o material continuar
   achável.
5. `BANCADA` de entrega já aprovada aparece no relatório como esquecida (passo 5 da Aprovação não feito).
6. `nas.py repetidas`: pasta ou arquivo que ficou duas vezes no Drive (o Drive aceita nomes iguais na mesma pasta; o
   Mac mostra "envio 2", "c3b (1).png"). Fica sempre a cópia que o NAS usa; a outra sai com o sim do dono.

**Riscos.**
- RAID 5 não é backup. A cópia de fora é a do Drive, e só do `ACERVO`: a `BANCADA` não tem cópia até a aprovação. O
  que for caro de refazer e precisar de cópia antes, pergunta-se ao dono.
- Em 29/10/2026 o NAS acusou queda de energia anormal, com o cache de SSD em leitura e gravação: o DSM pediu depuração
  de dados. Nobreak para o NAS está recomendado; a depuração automática roda todo mês.
- A Lixeira do NAS só libera espaço quando se esvazia: a regra de esvaziar sozinha (sugestão: 30 dias) é escolha do
  o dono no DSM.
- Fora de casa o atalho para o NAS não abre (ver Costume).
- Mexer no NAS por SSH (`mv`, `mkdir`) muda a árvore "por baixo" do Mac: o cliente SMB dele pode passar a não achar os
  nomes acentuados em NFC. Atalho em NFD não sofre (passo 1). Não tente "renovar o cache" criando e apagando pastas,
  porque piora. Se um caminho em NFC precisar voltar a abrir, remonte o NAS no Mac com nada aberto nele.


### Alternativas

Por enquanto não há alternativas: vale só a Padrão.
