# Motor ASCII

Animação para vídeo na estética "mundo em ASCII colorido": um diorama 3D low-poly visto do alto, em que cada célula
de 7 × 10,5 px (1080p) vira um caractere com a cor da imagem por baixo. Dois modos de filtro: **grade** (o ASCII
clássico, de longe) e **textura** (de perto: símbolos que seguem a superfície, grama em traços), que se misturam pela
distância da câmera. A câmera pode **entrar numa placa** e atravessar fotos de arquivo em 2.5D, saindo por outra.
O filtro também roda sozinho sobre qualquer vídeo ou imagem. Áreas: Animação, Edição.

Referências (acervo): `2026-11-01-mundo-em-ascii-colorido-diorama-3d-buildwithsid` (grade e luz),
`2026-11-01-ascii-que-vira-textura-mmorpg-do-ansenjeo` (textura), `2026-11-01-apollo-11-em-camera-continua-2-5d-simplyazan`
(fotos em 2.5D). Exemplo completo: `cenas/canudos-demo.json`.

## Comandos

```
Ferramentas/motor-ascii/motor mundo <cena.json> [--saida x.mp4] [--formato 9:16] [--duracao s] [--semente n]
                                     [--celula px] [--quadro n --png x.png] [--de n --ate n] [--perfil master|previa] [--4k | --altura 2160]
                                     [--sem-ascii]
Ferramentas/motor-ascii/motor filtro <vídeo|imagem> [--saida x] [--celula px] [--rampa "..."] [--tiltshift px] [--altura px]
Ferramentas/motor-ascii/motor ver <cena.json>          servidor local para ver a cena tocando ao vivo no navegador
```

- `--quadro n --png` tira um quadro só (para conferir antes de renderizar tudo).
- `--sumicos [saida.json] [--passo 2]` não renderiza: anda o mundo quadro a quadro e lista todo boneco, burro, carro ou bandeira
  que **some ou surge dentro do quadro** (com o tempo da cena, o grupo e o lugar na tela). Rode antes de todo render de cena com
  gente andando; o esperado é nenhum, fora o que acontece num corte de câmera de propósito. Não sabe de oclusão: quem some
  atrás de uma parede também aparece na lista (confira o quadro).
- O render é quadro a quadro e determinístico: o quadro N depende só da cena e de N. Sai a 60 qps por padrão.
- **4K de verdade (regra do canal):** `--4k` ou `--altura 2160` (a altura é o lado menor: 3840×2160 e, com `--formato 9:16`, 2160×3840). O quadro nasce na resolução pedida, com a mesma composição do 1080p. `filtro.celula` continua em px de 1080p: em escala inteira a célula é exatamente N vezes a de 1080p (mesmas colunas e linhas, mesmo sorteio por célula) e a letra 5×7 passa por Scale2x, que limpa a diagonal sem mudar o desenho. Também acompanham a escala o grão, as linhas e letras das caixas da abertura, o raio da fusão e do filtro do GTAO, o bloom e a textura da página do livro (6144 px). Provado em 06/11 com quadros do EP 01: 1080p igual byte a byte ao motor anterior e 4K com diferença média de 0,05 a 1,2/255 por célula contra o 1080p.
- O `Math.random` da página tem semente fixa desde 06/11. Antes, o ruído do GTAO mudava a cada execução (até 19% dos pixels diferentes entre duas execuções do mesmo quadro), o que também faria render em pedaços emendar com salto.
- O encode segue o veredito do `/gpu` (`gpu encode <perfil>`); sem veredito, a CPU, com aviso. A imagem é feita pela
  GPU (WebGL no Chrome sem janela; no Mac, Metal).
- Antes de render longo, `pc onde render` (Ponte). O motor está instalado no Mac e no PC (ver "Render no PC").
- `--hash inteiro` (ou `filtro.hash`): sorteio igual em qualquer GPU, ver "Render no PC". `--enc "<opções do ffmpeg>"` troca o codificador.

## Cena (JSON)

| Campo | O que é |
|---|---|
| `tema` | `campo` (campina verde da referência) ou `sertao` (caatinga). `temaExtra` sobrescreve cores e espécies |
| `semente` | muda o espalhamento de vegetação, casas e gente |
| `formato`, `qps`, `duracao` | `16:9` ou `9:16`; 60; segundos |
| `herda` | outra cena de onde vem o resto (mesmo mundo, outra câmera) |
| `mundo.rio` | pontos `[x,z]` do rio (curva suave); `larguraRio`, `margem` (faixa de pedra) |
| `mundo.trilhas` | `{pontos, largura, livre, ponteLargura}`: onde uma trilha cruza o rio nasce uma ponte sozinha. `livre` é a faixa sem vegetação (a largura da tropa) |
| `mundo.morros` | `{pos, raio, altura}` |
| `mundo.arraial` | `{centro, raio, casas, igreja, igrejaRot}`: casas de taipa e igreja |
| `inscricoes` | `chao`: `{texto, sub, pos, largura, rot, cor, borda, fonte}` escrito no chão. `placa`: `{imagem ou texto, pos, largura, rot, inclinacao, elevacao}` em pé, com moldura |
| `exercitos` | `{trilha, fileiras, colunas, espaco, velocidade, inicio, farda, calca, quepe, escala, bandeiras, cadaBandeira}`: a tropa marcha pela trilha; estreita sozinha para passar na ponte |
| `batalha` | confronto (`pagina/batalha.js`, exemplo em `cenas/canudos-batalha.json`): `{centro, dir, gap, espaco, escala, inicio, limpo, A, B, bandeiras, flechas, canhoes, tempo}`. `A` e `B`: `{fileiras, colunas, melee, arqueiros, baioneta, avancoFuzil, tronco, chapeus, roupa, calca, pele, corChapeu}`; as primeiras fileiras (`melee`) correm e lutam de espada, as do meio atiram de fuzil, as últimas (`arqueiros`) atiram flechas em saraivada (`flechas: {tempos, voo, acerto}`). `canhoes: [{pos, alvo, escala, tiros: [{t, alvo, raio, voo, topo}]}]`: recuo, fumaça, bala em arco, clarão, poeira, cratera e soldados lançados dentro do `raio`. `tempo: [[tReal, tCena], ...]` faz câmera lenta (a câmera segue o tempo real). Bonecos arredondados com variação de porte, rosto, chapéu e arma |
| `abertura` | entrada e saída por um texto (`pagina/abertura.js`, exemplo em `cenas/canudos-abertura.json`): `{palavra, fraseTexto, texto: [parágrafos], cabecalho, saida}`. Livro aberto → zoom na frase → zoom na palavra → cada letra numa caixa (célula ASCII gigante) → as caixas se colorem com o mundo e encolhem até a grade normal. `saida: true` faz o caminho inverso no fim da cena. Tempos: `frase`, `palavra_t`, `caixas`, `cor`, `fim` |
| `povo` | `{area:[x,z,raio], n, olhando, armados, roupa}`: gente parada (sertanejos, chapéu de aba) |
| `camera` | `fov` e `chaves` (`{t, pos, alvo}` em curva suave) ou `orbita` (`{centro, raio, raioFim, altura, alturaFim, de, ate}` em graus), ou `mergulho` (`{origem, destino:{exercito, fileira, atras, lado, altura, frente, fov}, inicio, fim, arco}`: do aberto até dentro da tropa), ou `sequencia` de segmentos `{tipo: mergulho\|voo\|sala, ate, ...}`. No `voo`, um ponto pode ser `{pos: "anterior"}` ou `{placa: i, recuo, subir}` (enchendo a tela com a placa i); a `sala` anda dentro da foto i (`f` [de, até] em direção ao ponto `uv` da imagem; `deriva` [dx, dy] em larguras de foto desliza de lado para a paralaxe aparecer, parada nas pontas; `formaDeriva` `arco`, que volta ao eixo, ou `ida`) |
| `salas` | fotos em 2.5D: `{imagem, profundidade, relevo, tom, fator}` ou, em camadas, `{camadas: pasta, relevo, tom, fator}`. A profundidade é um PNG (perto = claro), gerado no PC com o Depth Anything V2 (`profundidade.py`). **Em camadas** (o jeito da referência): o fundo é a foto sem os objetos, com relevo só do chão, e cada objeto (gente, casa, poste) é um cartão em pé na profundidade dele, que corre contra o fundo quando a câmera anda. Sem camadas, a foto é uma malha só e quase não mostra volume. `ar` (0 a 1): desfoque e névoa no fundo que entram conforme a câmera avança (zero na costura com a placa) |
| placa `portal: true` | a imagem da placa fica sem luz da cena e com o tom da sala, para a entrada e a saída não mostrarem o corte |
| `textura` | `{ativo, perto, longe, forca}`: o modo textura entra entre `longe` e `perto` (unidades de distância da câmera). `filtro.textura` regula o desenho (`celula`, `escala`, `fundo`, `brilho`, `crista`, `flores`) |
| `asciiCurva`, `escurecer`, `vinhetaCurva`, `texturaCurva` | curvas no tempo `[[t, valor], ...]`: quanto do ASCII entra (1 = todo; a luz do mundo sai junto, e as fotos ficam só com a gradação delas), escurecimento (1 = preto), vinheta e quanto do modo textura entra (o close inteiro vira textura e sai suave) |
| voo: `continua`, `funde`, `mira` | chave `{pos: "continua", subir, mira}` segue a direção do segmento anterior (sem inverter) e já vira `mira` (0 a 1) para a placa; `funde: s` faz o voo começar ainda acompanhando o segmento anterior e se soltar em s segundos (sem degrau na junta). O passo da câmera é dividido pela altura: perto do chão ela anda menos |
| fusão entre fotos | duas `sala` que se sobrepõem no tempo (a segunda começa antes da primeira acabar) se fundem pelo desfoque, como uma cortina, sem preto e sem dupla exposição |
| foto: `tons`, `pontos`, `gama` | gradação de arquivo: rampa de três cores pela luminância (`["#0a0908", "#48413a", "#d4cab3"]` é o escuro quente do Apollo), com ponto de preto e de branco; vale para a sala e para a placa-portal. `desfocoFrente`: a frente desfoca conforme a câmera avança. `separa` (padrão 0,22): até onde a câmera avança (f) para as camadas se descolarem; na costura com a placa a sala é a foto original chapada e o destaque cresce junto com o zoom, sem pulo |
| `filtro.grao` | grão de película sobre a parte fotográfica (~0,01) |
| `filtro` | `celula` (px em 1080p), `rampa` (glifos do mais escuro ao mais claro), `lum` [mín, máx], `brilho` do glifo, `forca`, `base`, `detalhe`, `saturacao`, `ascii` |
| `tiltshift` | `forca` (px de desfoque), `centro`, `faixa` (meia altura nítida), `suave`. A referência é sutil: ~2,5 px |
| `luz` | `oclusao` (GTAO, 0 desliga), `raioOclusao`, `bloom`, `raioBloom`, `limiarBloom`. Céu em degradê vira luz ambiente; sombra macia (`sombraMacia`) |
| `filtro.exposicao`, `filtro.tonal`, `filtro.veu` | exposição, rolagem de altas luzes (Neutral) e véu de sol `{pos, cor, forca, raio}` antes do glifo; no filtro avulso vêm desligados |

O mundo tem 240 × 240 unidades, centro em 0; a câmera olha de `+z` para `-z`. Um boneco tem ~0,55 de altura,
uma casa ~1,3. Leitura através do filtro: um número precisa de umas 15 células de altura, um rosto ou desenho de
umas 50.

## Arquivos

- **Cortar uma foto em camadas** (antes da cena), numa pasta com `foto.jpg`:
  1. Profundidade no PC: `profundidade.py` (Depth Anything V2) → `prof.png`.
  2. Silhuetas no PC: `segmentar.py foto.jpg objetos.json <pasta>` (SAM 2), com uma caixa por figura em
     `objetos.json` (`{"nome": [x0, y0, x1, y1]}` em pixels; marque olhando a foto com uma grade). Inclua o que a
     figura segura (fuzil, bastão), senão fica no fundo e se solta da mão.
  3. Planos no Mac: `planos.json` com 2 ou 3 planos bem separados (`[{"nome": "frente", "objetos": [...]}, ...]`)
     e `camadas.py foto.jpg prof.png --planos planos.json --nucleo L,A --saida <pasta>`: grava os cartões, o chão e a
     máscara do buraco; confira o corte em `mascara_ver.jpg`. `--nucleo` é o que conta como chão, em fração da foto.
     O recorte de cada objeto cresce pelos vizinhos na mesma profundidade (`--crescer`, `--tolcrescer`), o que pega
     armas, braços e mãos que o SAM perde, sem nunca entrar na silhueta de outro objeto. Em cena cheia, use menos
     (`--crescer 0.02 --tolcrescer 0.04`), senão o recorte leva pedaços do cenário. Figura com pernas escondidas atrás
     de outra vai no mesmo plano de quem a cobre, para as pernas nunca serem reveladas.
  4. Fundo limpo no PC: `preencher.py` (LaMa) com `--lado 1000` (em tamanho cheio ele mancha) → `fundo.png`.
  5. Acabamento no Mac: `apoio/limpar.py <força> fundo.png cartao_*.png foto.jpg` (nlmeans + nitidez; 1,8 a 3,5 conforme
     o ruído do scan, acima disso vira aquarela) e `apoio/grao_buraco.py <pasta>` (devolve o grão dentro do buraco).
  **Fundo e corpos pelo GPT Image (o jeito atual, troca o passo 4):** a LaMa deixa fantasma onde a figura era grande; o GPT Image
  faz o fundo limpo e completa o que estava escondido. Liste em `objetos.json` todas as figuras, inclusive as de trás e os pedaços
  (sobra de figura no fundo vira fantasma). `apoio/limpar.py` vai antes dos recortes, na `foto.jpg`. Depois, com `claude-codex-image`
  (uma imagem por vez, de dentro da pasta, com a foto reduzida a 2048 px como referência): (a) a foto sem as pessoas, mesmo
  enquadramento; (b) para cada plano com gente atrás de outra, os recortes daquele plano sobre magenta chapado, pedindo para
  completar cada figura no lugar, **um plano por imagem** (no mesmo pedido, o gerador desenha quem está na frente no lugar da parte
  escondida). `apoio/compor_gpt.py <pasta> --limpa limpa.png --fig plano=imagem.png` junta tudo: alinha, acerta o tom e o grão, e
  só usa o gerado onde a foto não mostra nada (rosto e o que aparece ficam com o pixel original). `--restos 0.3` tira do fundo
  bengala e fuzil soltos; não use em multidão. Para conferir, cole os cartões sobre o fundo: chapados têm de dar a foto; deslocados,
  nem buraco nem fantasma. Moldes de pedido: `trabalho/camadas/gpt/prompts/` do EP 01. Anote o que foi gerado nas fontes do projeto.
  Sem SAM, `camadas.py` sem `--planos` acha os objetos pela própria profundidade, mas corta figuras no meio (rasga na
  paralaxe): serve só de rascunho. Prefira foto com figuras separadas contra um fundo distante, e a maior que houver.
  Em foto de parede clara (taipa, gesso), o bege contava como franja de magenta: `--bom 0.3` é o padrão desde 03/11. `--oc` (margem em volta do plano da frente; 0,002 em figura pequena) e `--folga 0.003` no `camadas.py` evitam halo.
- `motor.mjs` (comando), `pagina/` (`mundo.js` o diorama, as salas e a câmera, `pos.js` tilt-shift, ASCII e textura,
  `batalha.js` os bonecos e o confronto, `abertura.js` a passagem do texto para o mundo, `motor.js` a página com luz, máscara e direção, `temas.js` cores e espécies), `cenas/` (exemplos), `profundidade.py`
  (mapa de profundidade de foto), `segmentar.py` (silhuetas, SAM 2), `camadas.py` (planos), `preencher.py` (fundo limpo, LaMa); os do PC rodam pela Ponte, `baixar.sh` (refaz o download dos pacotes CC0).
- `kit/`, `lote.py`, `conferir.py`, `fontes/`: ver "Kit do formato" e "Render no PC", no fim deste arquivo. `pagina/formacoes.js`: quadrado de infantaria, liteira, kallanka e ushnu. `pagina/hash.js`: sorteio por GPU.
- `apoio/`: medições de um render, para conferir sem depender do olho. `medir_saltos.py <vídeo> <de> <até>` (quadro
  que salta contra os vizinhos, em ×), `medir_vai_volta.py <vídeo> <de> <até>` (quadro que vai e volta, por região, o
  pisca), `medir_foto.py <imagens>` (brilho, contraste, sombras, vinheta, para comparar com a referência).
- Fora do Git, em `.ferramentas/motor-ascii/`: `node_modules` (three, puppeteer-core), `assets/` (Kenney Nature Kit,
  Kenney Mini Characters, Quaternius Stylized Nature, todos CC0, com `inventario.json`), `saida/` (renders).
  Numa máquina nova: `cd .ferramentas/motor-ascii && npm i three@0.171.0 puppeteer-core@24` e `baixar.sh`.

## Novidades da primeira série

Exemplo completo de uso: `Projetos/<PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA>/trabalho/cenas/gerar.py`
(17 cenas geradas por script, com cada evento ancorado numa palavra da narração).

| Campo | O que é |
|---|---|
| tema `sertaoPapel` | céu na cor do papel do livro, mandacaru em candelabro, vegetação verde-cinza; `sertaoOuro` é a versão de céu azul |
| `temaExtra.ceuVisivel` | cúpula de céu com degradê e nuvens; luzes prontas em `base.py` do EP 01 (dia, amanhecer, crepúsculo, pôr do sol, noite) |
| `filtro.corClara` | teto de cor do glifo claro (a cor do papel, não branco) |
| `mundo.rioSeco`, `mundo.clareiras` | rio sem água e sem ponte; áreas `{pos, raio}` sem vegetação |
| `mundo.arraial` `surge`, `paredes`, `telhados` | casas que nascem do centro para fora no tempo pedido; cores próprias |
| inscrição `relevo` | letras levantadas (ou cavadas) num retalho denso do terreno, na própria textura do chão; `altura`, `chanfro`, `densidade`, `surge {t, dur}` |
| `exercitos[]` `armas`, `cruz`, `pose: 'reza'`, `some`, `tronco`/`chapeus` | procissão, sertanejos sem arma, tropa que some num tempo |
| `batalha` | `aparece` (fica fora do mundo antes); por lado: `procissao {vel, ate}`, `foge {t, vel}`, `avancoMelee`, `baixas`, `cruz`, `inicio`, `armaBranca` (`sabre`, `facao`, `foice`, `fuzilBaioneta`), `armaFogo` |
| bonecos (`pagina/boneco.js`) | `Elenco` articulado (joelho e cotovelo), farda, gibão, camisa, vestido de chita com xale, bata do Conselheiro; nove rostos e o do profeta; peça branca pega a cor da instância, o resto guarda a cor (atributo `fixo`) |
| `herois[]` (`pagina/objetos.js`) | um boneco com nome: `tipo`, `kit`, `cor`, `pos` ou `caminho {pontos, inicio, vel, t0, lat, para}`, `pose`, `cavalo`, `cai` |
| `cavalaria`, `comboios` (`carga: 'canhao'` é a Matadeira, `pares`, `para`, `semBois`), `barracas`, `cruzes`, `trincheiras` | objetos de cena |
| `igrejas[]` | igreja nova com duas torres; `quedas [{t, torre, dur}]` com poeira; `surge` |
| `disparos[]`, `armasChao[]`, `chuva`, `enchente` | tiro de canhão solto; fuzis largados aparecendo; chuva; a água do açude subindo |
| `livro` (`pagina/livro.js`) | livro 3D numa mesa: `espalhos [{esq, dir}]` com blocos (`texto`, `capitulo`, `citacao`, `numero`, `imagem` com a gradação da sala, `mao` = lápis vermelho), `marcas` (`grifo`, `circulo`, `risco`, `nota`), `viradas`, `fechar`, câmera com chaves `{cabeca: {z, cx, cy}}` ou `{cabeca: {foto: [espalho, lado, id]}}` para a costura com a foto em tela cheia |
| `abertura` | agora com página e palavra próprias na entrada e na saída (`espalhoIndice`, `lado`, `saida {...}`), `prelude` (o livro 3D antes do zoom), e palavra escrita a lápis como entrada |
| sala `uvFim`, `centra` | o alvo anda dentro da foto; a câmera desliza para pôr o alvo no meio |

Cuidados aprendidos: cada gradação de foto é um shader próprio (`customProgramCacheKey`), senão todas as fotos usam a da
primeira; numa sala, `f` acima da posição do cartão põe a câmera atrás dele (com `relevo` 0,55 o cartão do meio fica em
~0,6: fique abaixo de 0,45).

Depois da revisão da prévia:

| Campo | O que faz |
|---|---|
| livro, bloco `mao` com `t`, `dur` | o lápis só aparece quando a voz chega nele, escrito palavra por palavra (vira uma marca interna); sem `t`, já está escrito |
| `inscricoes` relevo com `surge` | a tinta das letras nasce junto com o relevo (camada própria); antes do tempo, o chão fica liso, sem número nem retalho |
| `mundo.semPonte` ou `trilhas[].ponte: false` | a trilha cruza o rio a vau, sem a ponte automática |
| `mundo.arraial.ruina` | casas sem telhado e com a parede quebrada; o sorteio dos lugares é o mesmo do arraial inteiro |

Cuidados aprendidos: confira as câmeras do mundo antes do render com um script que refaça o caminho como o motor
(Catmull-Rom centrípeta + tempo "fluido") contra o relevo e as igrejas (ex.: `cenas/conferir_camera.py` do EP 01); chave
a menos de 1 s de outra vira chicote; evento do mundo antes de `tau` 0 (a passagem ainda cobre o mundo) não aparece.

Revisão agressiva do EP 01. Exemplo: `.../<ENTREGA>/trabalho/cenas4/gerar.py` e `base.py`.

| Campo | O que faz |
|---|---|
| `filtro.classes` `{bitmap, rampas, dens, forca, jitter, jitterChao}` | a letra muda por material (`userData.classe`: 0 céu, 1 gente, 2 chão, 3 cacto, 4 folha, 5 capim, 6 pedra, 7 madeira, 8 parede, 9 telhado, 11 água) |
| `filtro.aditivo`, `meioTom`, `corGlifo` | a letra soma luz na célula e o fundo desce um pouco, para o conjunto manter a cor média |
| `filtro.tonal: "ombro"`, `tintaSombra`, `agudo`, `temaExtra.ambZen`/`ambHor` | sai o gel laranja; a sombra tem cor; a borda da célula fica limpa sem amostrar um ponto só |
| `filtro.perto` | distância em que a grade se divide sozinha. **Deixe `[0, 0]`:** a grade fina troca a letra por ponto, e o close vira pixel art sem letra, diferente do fundo |
| `focoTipo.chaves` `[{t, mundo, raio, suave, dur}, {t, nada: true, dur}]` | foco tipográfico: a grade se divide onde a voz nomeia, sem desfoque (`t` no tempo da cena). No máximo uma troca por frase |
| `ceuMolhaCurva` | céu que se pinta na frente do espectador (0 papel, acima de 1 tudo) |
| `mundo.tamanho`, `temaExtra.chaoTextura` | mapa maior (360) com o chão a 8192 px, para câmera alta |
| espécie `garrancho`; `arraial.luzes` | galho seco sem folha; janelas acesas à noite |
| `porteiras`, `casas`, `muros`, `lagos` (`surge`), `rocas`, `rebanhos` | objetos de cena |
| `tropas` `{pontos, n, inicio, vel, espaco, escala, para, quedas: {i: t}, cores, corCarga, t0, velAntes}` | burros ou boiada; até `t0` andam a `velAntes` e dali em diante a `vel` (o estouro) |
| `fogos`, `claroes`, `onibus`, herói `pose: 'sentado'`, `dy`, `some` | fogo com fumaça, clarão de tiro, ônibus na estrada |
| livro, marca `apaga` `{t, dur, espalho, lado, fica, sentido}` | o texto da página some, menos a palavra `fica`; `sentido: -1` faz o texto voltar. Com `imagem: id`, só aquele desenho e a legenda dele. Com `linhas: true`, uma linha por vez, da esquerda para a direita (`sentido: -1`: o texto volta assim). Com `lapis: true`, cobre também o lápis e as notas (sem isso eles ficam por cima) |
| livro, marca `desenha` `{t, dur, espalho, lado, imagem: id, comeca: [u, v], fundo, sentido}` | o desenho se faz traço a traço: uma pena anda pela tinta, seguindo a linha, a partir de `comeca` (padrão: o meio; a moldura fica para o fim). Antes de `t` a imagem não aparece. A partir de `fundo` (0,92 do tempo), entra o resto da imagem e a legenda; `legenda: true` deixa a legenda na página o tempo todo. `sentido: -1` desfaz. Na mesma imagem, vale a última marca que já começou: dá para apagar e depois desenhar. Serve para gravura e bico de pena; foto escura vira mancha. Conte 5 a 8 s por desenho |
| `abertura.prelude` negativo (`-fim`) | a cena começa já no mundo e só sai pelo livro, sem entrada |
| `filtro.palavra` `{classe, classe2, texto, forca}` | nas células desse material a letra soletra o texto em vez de sair da rampa (a cidade escrita com o próprio nome) |
| `filtro.foco.soGente`, `foco.fora` | no foco a grade só se divide onde há gente e o resto fica em letra cheia; fora, só a fração `fora` das letras continua |
| `batalha.A/B.quebra` `{t, raio, grupos, vel, t2, raio2, centro}` | a formação se desfaz: cada um corre para um grupo e, em `t2`, sai sozinho. Com `foge`, a fuga parte de onde cada um está |
| `luzesPonto` `{pos: [x, y, z], cor, forca, alcance}`, `lampioes` `{pontos, espaco, tam, lado, altura}`, `arraial.tamLuz`, `brilhoLuz` | a cidade acesa de noite |
| `portais` `{pos, rot, vao, largura, altura, fundo, cor, chao, batente}` | parede com porta e cômodo atrás, para olhar de dentro da casa. O piso fica no ponto mais alto do terreno sob o cômodo; herói e luz com `piso: k` pisam nele (senão o terreno de fora engole o pé) |
| herói `pose: 'sentadoChao'` | sentado no chão, joelhos dobrados e pés no piso; o corpo desce sozinho. A `sentado` é de cadeira: no chão, as canelas atravessam o piso |
| `luzesPonto` `chama`, `tremor`, `ate` | lamparina: chama à vista, luz que treme e que apaga no tempo pedido |
| `entulhos` `{pos, raio, n, tam, cores}`, `queimados` `{pos, raio}` | pedra quebrada numa área; chão queimado, pintado na textura do chão |
| `setas` `{pontos, t, dur, largura, ponta, cor, borda, some}` | seta do plano, desenhada por cima do mundo; some em fade. Tire antes de a câmera descer |
| `cheia` `{pontos, t, dur, largura, cor}` | o rio alarga no tempo |
| barracas `desmonta {t, dur}`; herói `fuga {t, dir, vel}`; `tropas` `boi`, `semCarga`, `aparece` | a retirada; quem larga o caminho e corre; boiada, e fila que nasce na fala |
| sala, segmento `m: [início, fim]` | tangentes de `f` nas emendas, para o movimento não dar tranco (sem `m`, cada segmento é linear) |
| disparo `clarao`, `fumaca`; `batalha.fumaca` | tamanho do clarão de impacto e da fumaça |
| relevo `profundo`, `tamanhoSub` | o retalho precisa caber a letra inteira: número curto tem letra alta, e o topo sai cortado se `profundo` for pequeno |
| passo (heróis, cavalo, exército, batalha, burros, bois) | a fase da passada sai da distância andada (`fase = s / ciclo`), nunca do tempo: o pé não desliza em velocidade nenhuma. Gente: andando 0,5 rad com ciclo `4 · 0,27 · escala · sen(0,5)`; acima de 2,4 ciclos/s vira corrida (0,85 rad, até 3,2/s). Cavalo: passo até `1,2 · escala`/s, depois galope (até 2,6/s). Burro e boi: passo até `1 · escala`/s. Acima da cadência máxima o pé volta a escorregar: velocidade de cena alta demais é para baixar, não para esconder |
| herói `caminho {t0, para}` e fim do caminho | arrancada e parada suaves (0,35 s; a velocidade chega a zero sem tranco), e a amplitude da passada cai junto. Braço oposto à perna para quem anda solto (o fuzil vai no ombro, o facão na mão); sobe-e-desce e inclinação na corrida |
| herói `fuga {t, vel, dir | pontos, acel}` | larga o caminho em `t`, acelera em `acel` (0,45 s) e vira o corpo junto; com `pontos`, corre por uma curva (para contornar a fila em vez de atravessá-la) |
| herói `cai` | a pé: dobra os joelhos, cai sentado e deita de costas (0,75 s). A cavalo: o cavaleiro sobe e sai pelo lado (`ladoQueda: ±1`), despenca de costas e quica; o cavalo ergue a frente e freia em 1,2 s |
| herói `pose: 'espera'`, `balanca` | de pé, vivo: respira, passa o peso de uma perna para a outra, vira devagar e balança (`balanca` em rad). A `parado` também respira |
| `casas[].abre` (tempo), `abreDur` | a porta abre para dentro numa dobradiça e mostra o vão escuro: quem anda para dentro some atrás dele (dê `some` a quem entrou) |
| `tropas` `cresce` | duração do nascer com `aparece` (0,5 s); `0` aparece inteira num quadro, para trocar uma coisa pela outra num corte |
| `tropas` `quedas` | o burro dobra os joelhos da frente e deita de lado com o pivô na linha dos cascos (não afunda) |
| `comboios` | rodas à parte girando pela distância (o carro de boi tem roda maciça com travessa; a Matadeira, aro e raios); cada boi com quatro pernas e cada par seguindo a curva |
| `onibus` | rodas girando. O caminho dá a volta (módulo): ponha as duas pontas fora do quadro |
| `rebanhos` | pastam: a cabeça baixa e sobe, e o corpo vira devagar |
| `igrejas[].quedas` `sentido`, `angulo`, `entulho: false` | a torre cai com o pivô na borda do pé (deita no chão ou no telhado, sem afundar) e deixa um toco e pedras, nascendo debaixo da poeira. Queda antes da cena (`t < 0`) não deixa entulho |
| câmera, chave `corte: true` (`K(..., corte=True)` no gerar) | começa um plano novo: a câmera pula para a chave, sem voo. Use no lugar de mergulho longo e rápido |
| `batalha.A/B.quebra` `pontos`, `fundos` | grupos dados (bocas de beco) em vez de sorteados: cada um vai para um dos dois pontos mais perto e, em `t2`, entra pelo beco até o fundo, sem atravessar casa. Com `entra`, quem sai da coluna depois da hora da quebra corre direto da ponta da coluna para o grupo (a coluna se abre em leque) |

Cuidados aprendidos: palavra de passagem com número par de letras ficava meia caixa fora do lugar na troca da página para o ASCII (o desenho 2D centrava a palavra numa célula; o filtro, numa divisa). Hoje as duas pontas centram na divisa (`abertura.js`, `pos.js`). Confira a troca quadro a quadro em uma palavra par e uma ímpar. Pontuação não entra na `palavra` (vira uma caixa com "?" ou ".").

Cuidados aprendidos: placa transparente em cima do chão desenha a borda reta na oclusão e na sombra, então pinte a mancha na textura do chão (`queimados`). Fusão entre livro e foto com a imagem parada mostra imagem dupla: 3 quadros bastam, com a câmera andando dos dois lados. A saída do livro precisa de `vIni: 0`, senão a câmera freia de um quadro para o outro. Morro entre a câmera e o relevo come a palavra.

Cuidados aprendidos: a palavra e a frase da passagem têm de ser texto corrido, citação ou `mao` (a `fonte` da citação e a legenda da imagem não são procuráveis). Fumaça sem a borda desfeita vira balão: use o `pow(dot(N, V))` de `batalha.js`. Fim de parágrafo depois da palavra de saída toca por cima da página: a cena seguinte começa a voz depois dele (`G["resto_*"]` no `gerar.py`).

Cuidados aprendidos (fotos em camadas): o cartão de um plano fica na profundidade do pé mais perto entre os objetos dele (`camadas.py`, `max(pes)`). Num plano que junta figuras de profundidades diferentes, as de trás ficam à frente do próprio chão e, quando a câmera anda, escorregam para a frente (os soldados da crista da fb65 estavam em 0,215 com o chão dos pés em 0,10–0,14). Junte num plano só quem pisa na mesma profundidade ou faça um cartão por figura, e confira o `prof` de cada cartão contra o `chao_prof` no pé de cada figura. Na fb65, a crista virou um cartão por soldado (`cartao_crista_s1..s7`, de 0,116 a 0,217); o original está em `cartoes.antes_divisao.json`.

## Ninguém some na frente da câmera

Pedido do dono: "não gosto quando esses contingentes se encontram ou entram em algum lugar e simplesmente os bonecos somem.
Parece muito mal feito, animação tosca." Gente sai de cena andando para fora do quadro, entrando atrás de alguma coisa, parando
ali ou caindo. Nunca some nem nasce do nada por erro ou atalho; sumiço de propósito pode, quando é a ideia da cena (regra e
exceção no Não fazemos de `Ilha de Animação/animador.md`). Confira com `--sumicos`: ele acusa todo sumiço na tela, e o que for de
propósito fica, com o motivo no `ENTREGA.md`.

| Campo | O que faz |
|---|---|
| `exercitos[]` `fim`, `ate` | o que a coluna faz no fim do caminho. `'para'` (padrão): a coluna inteira freia junto, cada fileira no lugar dela, com a cabeça no fim do caminho ou em `ate` (metros do começo; a procissão que para atrás do Conselheiro). `{espalha: {centro, raio \| rx, rz, minimo}, vel, olha}`: cada um sai da ponta, anda até um lugar livre da área (fora de casa, igreja e barraca, com caminho reto até lá) e fica de pé, virado para `olha` (ponto `[x, z]` ou graus); os primeiros a chegar vão mais fundo, para ninguém atravessar quem já parou. `'some'`: o jeito antigo, só fora do quadro ou num sumiço de propósito |
| `exercitos[]` `pontos` | caminho próprio da coluna (não pinta trilha no chão): para seguir uma trilha e continuar pela beira de outra, sem sumir onde as duas se encontram |
| `exercitos[]` `desde` + `de: {centro, raio \| rx, rz, minimo}` | a coluna não nasce no caminho: cada um espera de pé num lugar livre da área (o acampamento) e, na vez dele, anda até o caminho e entra na fila. O corredor por onde a coluna vai passar fica livre. Sem `de`, `desde` esconde quem ainda não chegou (só serve fora do quadro) |
| `batalha.A/B.entra.trilha` `{trilha: [[x, z], ...], colunas, espaco, vel, inicio}` | o lado chega em coluna por esse caminho e, na ponta, cada um corre para o lugar dele (ou direto para o grupo da `quebra`). É a própria coluna: troca o par "exército que some na ponta da trilha + `entra.de`", que trocava boneco na frente da câmera |
| `batalha.A/B.aparece` | o lado fica fora do mundo até esse tempo (o `aparece` da batalha toda continua valendo) |
| barracas `desmonta` | a barraca desaba de lado e a lona fica dobrada no chão (antes encolhia até sumir) |

O sorteio do mundo não muda: escolher lugares usa um sorteio próprio, e a cena fica igual à versão anterior fora da correção (roupas, quem cai, povo). Cuidados: começo de caminho (de coluna, tropa de burros ou comboio) fica fora do quadro, senão quem entra nasce ali; a Matadeira
do EP 01 nascia no meio da estrada e passou a descer de fora. Troca de uma coisa por outra (`some` + `aparece` com `cresce: 0`) só
num corte de câmera. Quem entra numa casa (`casas[].abre` + `some`) some atrás da parede: o `some` vem depois que ele passou da
porta.

## Render no PC e em lote

- **Instalação:** o código vem pelo Git; no PC, `.ferramentas/motor-ascii` (`npm ci`, assets) e `.ferramentas/chrome` (chrome-headless-shell 152.0.7977.30). Na RTX 5080 por D3D11. Caminhos do Mac nas cenas viram o NAS sozinhos (`noPC` em `motor.mjs`): `trabalho/` vai à BANCADA, `BRUTOS`, `ARTE` e `saida` ao ACERVO.
- **Velocidade em 4K:** um processo faz ~2,7 q/s no PC e 2,4 no Mac, com qualquer codificador. O limite é levar o quadro da GPU ao Node. Enviar por `fetch` em vez de WebSocket travava em 4K e foi abandonado. O ganho vem de vários processos, sem dobrar linearmente: 4 no PC deram 4,8 q/s em 8 s de batalha, e 3,6 q/s numa cena completa de 26 s com o PC só nisso (1.560 quadros em 431 s, tempos regulares na emenda). Conte 3 a 5 h para 50 mil quadros.
- **`lote.py <pasta das cenas> --saida <pasta> --4k --procs 4 --local <disco rápido>`:** cada cena em pedaços de 600 quadros, N processos, emenda sem recodificar, confere contagem e tamanho e refaz pedaço que falhar ou travar (até 3 vezes). Cena pronta só não refaz se tiver o tamanho e os quadros pedidos; com `--local`, pedaço pronto é aproveitado. Pedaço fica no disco local; o C: do PC tem pouco espaço, então só a saída vai ao NAS.
- **Codificador:** no PC, `h264_nvenc` p6 cq16 (SSIM 0,9984, PSNR 55,9 dB contra referência sem perda, ~106 Mb/s); o x264 medium a 80 Mb/s deu 0,9973 e 52,8 dB, no mesmo tempo. No Mac o `lote.py` usa x264 veryfast crf 15. O `gpu encode master` continua sem veredito para 4K.
- **Mac × PC não bate byte a byte.** Composição, gente, câmera e brilho médio são os mesmos, mas a GPU arredonda diferente. Em 4K, com as mesmas cenas congeladas: no sorteio antigo, 27,5 e 34,3 dB, com diferença média de 2,03 e 1,26/255 por célula; com `filtro.hash: 'inteiro'`, 37,2 e 40,5 dB, com 0,45 e 0,34/255. O `hash` muda o desenho das letras em relação ao sorteio antigo, por isso o EP 01 não usa. **Divida o trabalho entre máquinas por cena, nunca dentro de um plano.**
- **Compressão de plataforma (simulada, 07/11, 4 s de batalha em 4K, sem upload real):** VP9 a 20 Mb/s e AV1 a 14 Mb/s mantêm célula e ponto de letra; 1080p a 4 Mb/s borra a multidão e amassa a letra. Quem vê em 1080p no YouTube perde parte da letra.
- **Fontes:** cena sem `cena.fontes` e com livro, abertura ou inscrição não roda no PC (sai com código 3): Baskerville e Bradley Hand só existem no macOS. O EP 01 e o vertical ficam no Mac nessas cenas. O kit usa Libre Baskerville e Caveat (licença OFL, `fontes/`), que vão junto com o motor.

## Kit do formato

Episódio novo não copia o `gerar.py` do EP 01: importa o kit. Molde completo: `kit/modelo/gerar.py`, com `kit/modelo/textos/pt.json` e `en.json`.

| Peça | Onde |
|---|---|
| `Episodio(trabalho, lingua, tema, semente)` | lê `textos/<lingua>.json` e `voz/<lingua>/`, grava `cenas_<lingua>/`, `montagem.json` e `extras.json` |
| `ep.t("chave")` | toda palavra da cena; chave faltando é erro, e `conferir.py --textos` acusa língua incompleta |
| `ep.voz(bloco, ...)`, `.t("palavra")` | tempo de cada palavra da voz |
| `palavra_mundo`, `L_livro`, `pag`, `txt`, `cita`, `mao`, `img`, `nota`, `escrito` | livro e palavra que vira mundo |
| `ep.cena_foto`, `voo_foto`, `voz_na_foto`, `ep.foto_ida`, `ep.sala` | costura foto, livro e mundo |
| `ep.janela_e_se` + `node kit/etiqueta.mjs "WHAT IF" x.png --altura 2160` | etiqueta E SE por língua, em 4K |
| `ceu_e_se(t_sai)` | fato com céu de papel, suposição com céu pintado |
| `rel`, `placar(a, b, pos, largura, t, sub, e_se)`, `lados(batalha, (a, b), t)` | relevo, placar e batalha com os lados rotulados |
| `K`, `cam`, `F`, `F0`, `LER`, `HEAD`, `FOTO` | câmera e foco tipográfico |
| `DIA`, `AMANHECER`, `CREPUSCULO`, `POENTE`, `NOITE` | luzes do canal. Fora do tema `sertaoPapel`, vale só a luz: chão e vegetação são do tema |

As funções são as do EP 01, conferidas caso a caso (mesma entrada, mesmo JSON). Episódio novo sai com `filtro.hash: 'inteiro'`; o EP 01 não usa, para não mudar.

## Mundos do lançamento

`kit/mundos.py`. Tudo isto é aditivo: cena antiga sai igual, byte a byte.

| EP 02, Cajamarca | |
|---|---|
| tema `andes` | puna, capim e rocha pela altura (`tema.alturas [{de, ate, cor, borda}]`). Neve só com `temaExtra=NEVE`: as serras de Cajamarca não têm neve permanente (conferir no dossiê) |
| `ANDES` e, à parte, `mundo.terracos [{pos, raio, passo, muro, verde}]` | cordilheira; andenes pintados com muro e patamar verde |
| `cajamarca(centro, lado)` | devolve os campos da cena e as clareiras: muro, 3 kallankas, ushnu |
| `cajamarca_triangular(centro, lado)` | devolve `(campos, mundo, kallankas)`: praça triangular, muro baixo de terra com poucas portas, 2 kallankas de vãos reais e fortim com escada (`ushnus[].escada`) |
| `saida_kallanka(k, porta, destino, n, t0, vel)` | cavalaria que sai do escuro pelo vão; vai em `cena.cavalaria` (`cavalaria[].t0`: hora da largada) |
| `varredores(pontos)` | fila curvada na frente da liteira (pose `varre`) |
| `anel_de_fogo(centro, raio, n, surge, apaga)` | `cena.fogueiras`: fogo nascendo e apagando um a um, por ângulo; `tam` 0,4 é para câmera a ~300. Campos: `anel` ou `area` ou `pontos`, `ordem: 'sorte'` |
| `cena.acampamentos [{area: [x, z, rx, rz], n, tam, cores}]` | milhares de barracas numa malha só, em malha torta. `barracas` é uma por uma: serve para poucas |
| `INCAS`, `ESPANHOIS`, `liteira_inca(pontos, inicio, vel)` | lados da batalha; liteira de Atahualpa com carregadores (`cena.liteiras`, seguindo `herois`) |
| `mundo.vales [{pontos, largura, altura, rampa, plato}]` | desfiladeiro: paredões dos dois lados do caminho; ponha a `trilha` nos mesmos pontos. Câmera acima do paredão ou ao longo da estrada, senão fica dentro dele |
| `cena.pedras [{de, ate, t, dur, tam}]` | pedra que rola, para e levanta poeira |
| `cena.portasIncas [{pos, rot, largura, altura, comp, abre, abreDur}]` | muro com vão trapezoidal e folha que abre |
| `cena.qollqas [{de, ate, n, raio, alt}]`, `cena.lajes [{pontos, largura, passo}]` | armazéns redondos em fileira; estrada de pedra |
| `cena.buracos [{pos, largura, comp, rot}]` | buraco coberto na rua; o cavalo para com `caminho.para` |
| `cavaleiro_inca(pos ou caminho)`, `chasqui(pontos, ...)`, pose `maosJoelhos`, `lhamas(pontos, n, carga)` | gente e bicho; lhama em `cena.tropas` |
| peças novas | `troncoCouraca`, `troncoUnku`, `morriao`, `llautu`, `mascapaicha`, `arcabuz`, `maca`, `lanca` |

| EP 02, o mundo depois | |
|---|---|
| tema `puna`, `POTOSI`, `CERRO_RICO` | puna sem árvore (`tema="puna"` em `ep.cena`). Cerro: morro com `perfil: 'cone'`, `cor` e `tons` (a pintura vem do cume para baixo). Serve para outro cerro isolado |
| `CEU_POTOSI`, `MANHA_CUSCO` | luzes de plano geral: as luzes do canal têm névoa para ~170 de distância e somem a montanha a 300 |
| `templo_prata(pos, rot, comp, larg, alt, fiadas, por, brilho)` | `cena.templos`: muro inca, palha, porta e nichos trapezoidais e placas de metal na parede da frente (+z); `brilho {t, dur}`: o sol passa pelas placas |
| `muro_inca(pontos, altura, pedra)` | `cena.murosIncas`: pedra almofadada com talude, fiadas mais altas embaixo. A frente fica à direita de quem anda pelos pontos |
| `ladeira(pontos, largura, banda, apaga, postes, andares)` | devolve `(campos da cena, campos do mundo)`. `pontos` são `[x, z, y]`: a altura do chão vem de você, e a faixa `banda` em volta assenta na rampa. Prédios sobre muro inca, reboco ou tijolo, varanda azul, telha ou laje com caixa d'água e ferro de espera, postes, fios. `apaga {t, dur}`: as lâmpadas apagam de um ponto ao outro. Rampa de até ~23%, com dobras suaves: acima disso a base de pedra descola, e em dobra forte o chão faz um degrau atrás dos prédios |
| `bairro(area, n, tam, tijolo)` | `cena.bairros`: casas às centenas para plano geral, telha no miolo e tijolo na borda |
| `luzes_cidade(area, n, apaga)` | janelas acesas apagando uma a uma; é uma entrada de `cena.fogueiras` |
| `letra_das_paredes(texto)` | filtro: parede (classe 8) e pedra (classe 6) escrevem a palavra. Passe o texto pela tabela da língua. Só legível de perto: de ~20 m para trás, vira textura |
| `menina(pontos, inicio, t0, vel, para, escala, blusa, mochila, pele)` | criança de escola em `cena.herois`: `troncoUniforme`, `cabMenina`, `canelaMeia`, `mochilaEscolar` (`kit.mochila` aceita o nome da peça) |
| `lajes[].colunas`, `alto`, `sobe`, `funda`, `classe` | calçamento em pedras soltas; sem esses campos, a estrada do EP 02 fica igual |

Câmera na ladeira: `K` não sabe a altura do chão, então passe o alvo com y (`K(t, [x, y, z], ...)`) ou `pos` e `alvo`. Lá embaixo, a câmera olha para cima da rua; abaixo do chão a cena fica de cabeça para baixo, sem erro. O `conferir` acusa câmera debaixo do chão e dentro de prédio.

| Alfabeto a lápis | |
|---|---|
| `usar_lapis()` (kit, uma linha no começo do `gerar.py`) ou `livro.alfabeto: 'lapis'` | bloco `mao` e notas saem nas folhas reais da Arte (`fontes/lapis.png`), com três passadas e dente do papel, no lugar do Caveat. Só maiúsculas: a minúscula vira maiúscula. Tem A a Z, algarismos, `^ ! , - . : ; ? ¡ ¿` e `À Á Â Ã Ç É Ê Í Ñ Ó Ô Õ Ú Ü`. Não tem aspas, apóstrofo, parênteses, travessão, `/`, `%` nem reticências. Caractere de fora para o render com erro; o `conferir` avisa antes. A passagem para o mundo (`abertura`) também sai de palavra a lápis: cada letra é recortada da palavra composta e vai para a caixa. Na abertura, a palavra aparece inteira mesmo se tiver `t` (escrita na hora) ou estiver apagada. `usar_lapis()` vale para todo `livro()` montado depois dela. Cor em hexa. O EP 01 não usa |

| Look do relevo | |
|---|---|
| `mundo.gradeRelevo: true` (ou o passo em metros) | a soma dos morros vem de uma grade: serra com centenas de morros nasce em ~1 s. Só para cena nova: o chão muda alguns centímetros, e quem já tem posição medida precisa reconferir. Morro com `perfil` continua fora da grade; morro de raio menor que o passo some |
| `tema.sombraRelevo: true` ou `{passo: 2, forca: 0.55, macio: 0.05, cor: '#4a3f70'}` | a serra faz sombra no vale, assada na textura do chão pela direção de `cena.sol`. Fica parada: sol que anda dentro da cena não mexe nela. `macio` maior deixa a borda mais suave. Passa por baixo de inscrições e chão queimado. Relevo fora do mapa não faz sombra. Em luz baixa, baixe `forca`: o vale inteiro fica na sombra. Combine com `gradeRelevo`, senão a cena custa caro para nascer |
| `tema.inclinacao [{de, ate, cor, alfa, passo}]` | pinta pela inclinação (metro por metro): rocha onde é íngreme. `de: 0.6, ate: 0.9` é um bom começo |
| `mundo.terracos[].irregular: true`, `alfa` | borda ondulada (passa até 1,5× o raio) e patamar translúcido; `alfa` só vale com `irregular`; sem o campo, o disco de antes |

| Pedra lavrada (07/11) | |
|---|---|
| `lavrada: true` em `murosIncas`, `templos`, `ladeiras`, `ushnus`; `portasIncas[].pedra: [largura, altura]` | pedra inca poligonal: fiadas de altura variável, juntas inclinadas, linha de fiada quebrada que os dois blocos vizinhos dividem, chanfro que pega a luz rasante, tom cinza-violeta (`LAVRADA`, ou `cores`). Classe 6 (`o O 0 Q`). No kit, `muro_inca` e `templo_prata` já vêm com `lavrada=True` (`lavrada=False` volta à pedra almofadada) |
| `ladeira(..., estilo="andino")` (padrão do kit) | casa andina: base de pedra lavrada, um ou dois pisos de adobe (`pisos`, padrão 1,6: 1 a 2) com janela e porta trapezoidais, telhado de palha em feixes, sem sacada nem telha. `estilo=None` volta ao casarão |
| `ladeiras[]` e `bairros[]`: `telhas`, `rebocos`, `tijolos`; na ladeira também `madeiras`, `palhas` e `cores` (a pedra lavrada) | listas de cor no lugar das fixas. No bairro, só as 3 ou 4 primeiras cores de cada lista entram (o sorteio é o de antes) |

| EP 03, Waterloo | |
|---|---|
| `troca_relevo(velho, novo, pos, largura, t, dur)` | `cena.inscricoes`: um nome afunda letra a letra e outro sobe no lugar. No motor: `inscricoes[].afunda {t, dur, letras}` e `surge {t, dur, letras: true}`. `afunda` vai letra a letra, salvo `letras: false`; `surge` só com `letras: true`. Em `forma`, afunda inteira. O `sub` anda junto com as letras de cima. Pesa nos quadros da troca: os dois retalhos recalculam a cada quadro |
| `napoleao(pos, caminho=, cavalo=, pose=, olha=)`, `wellington(...)`, `ney(...)` | heróis em `cena.herois`; `caminho` é o dict de sempre, `{pontos, inicio, vel}`; `cavalo="#e8e2d4"` põe a cavalo, e `continencia` vira `montaContinencia`. O capote é uma peça rígida: andando perto da câmera, a perna passa pela aba. Parado ou de longe, serve. Peças: `troncoCapote`, `cabNapoleao`, `cabRuivo`, `bicorne` (meia-lua), `bicorneFrente`, `bicorneMarechal` |
| poses `continencia`, `montaContinencia`, `ouvidoNoChao` | `pose=` no herói |
| `losango(pos, largura, cor, fundo, surge, proporcao)` | `cena.inscricoes`: forma sem letra, em relevo, com o campo em volta. Roda no PC sem `cena.fontes`. No motor: `{tipo: 'relevo', forma: 'losango', largura, proporcao, cor, fundo}`. Em luz baixa, o amarelo puxa para laranja |
| `bandeiras: ["1804"]` | em `exercitos[]`, com `cadaBandeira`: losango branco e cantos azuis e vermelhos, reconstrução. Para passar da bandeira ao chão, faça na edição um corte casado, com o losango no mesmo lugar do quadro |
| `mochila: "mochilaLona"` | em definição de lado ou `kit` de herói feito à mão. Mochila de perto: caixa com correias, capote enrolado, marmita. Já vem em `FRANCESES`, `BRITANICOS` e `PRUSSIANOS` |
| tema `flandres`, `WATERLOO` | lama, centeio alto (`centeio`), estrada de Charleroi |
| `FRANCESES`, `BRITANICOS`, `PRUSSIANOS`, `COURACEIROS` | lados, com `troncoCasaca`, `shako`, `ursa`, `bicorne` |
| `quadrado(centro, definicao, porLado, fileiras, inicio, salvas, baixas, rot)` (use nomes) | `cena.quadrados`: quatro lados para fora, primeira fileira de joelhos, salvas com coice, baixas que caem e ficam no chão |
| `carga(de, [quadrados])`, `clarao_salva(q, salvas)` | vai em `cena.cavalaria`: a coluna inteira passa a 1,5 de folga do quadrado. `de` e `saida` ficam fora do quadro, porque ali os cavalos se sobrepõem. Clarões da salva |

`def.atira` (fração com arma de fogo, o resto com `armaSemTiro`): incas não atiram, e poucos espanhóis têm arcabuz. Kallanka, ushnu e quadrado são obstáculo para quem é colocado (`ocupado`) e reservam o chão, mas quem anda por `pontos` não desvia sozinho: trace o caminho por fora. Artilharia é o `batalha.canhoes` de sempre. `filtro.palavra` só tem maiúsculas e as letras da matriz 5×7; acento usa a letra base.

## Conferir antes do render

`conferir.py <pasta das cenas> [--sumicos] [--textos <pasta>] [--saida x.json]`: câmera rente ao chão ou fora do mapa, chave a menos de 1 s de outra, palavra da passagem que não está na página ou tem pontuação, mídia faltando, chave de texto faltando e, com `--sumicos`, quem some ou surge. Sai com código 1 se houver aviso. Nem todo aviso é erro: câmera rente ao chão dentro de casa, no EP 01, é de propósito. Também acusa câmera dentro de kallanka, ushnu ou igreja e letra que a matriz não desenha; não confere câmera de sequência, órbita ou mergulho. Sabe a altura de cone e ladeira e acusa câmera debaixo do chão ou dentro de prédio da ladeira.
