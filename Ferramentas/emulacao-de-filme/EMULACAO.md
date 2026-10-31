# Emulação de filme (opcional)

Look de película (cor de estoque de filme, grão, halation) com a Osmo Film Emulation. **Não é padrão.** Entra só
quando:
1. o dono pede, para a peça inteira ou um trecho; ou
2. o agente que edita julga que a estética serve ao vídeo: peça narrativa ou afetiva, memória, época, documentário,
   filme de marca com cara de cinema, material de origens diferentes que precisa de uma textura comum.

Fica de fora quando a cor tem de ser fiel (review de produto, publi com cor de marca, tela e interface) e nunca serve
para consertar imagem ruim. Na dúvida, não aplica: sugere em uma linha na entrega. Quando entra, a entrega registra
por quê, qual look, qual intensidade e quais camadas (só cor, só textura ou as duas). Comece sutil.

Já foi usada em publis e em vídeos de canal (LUT de 500T com textura em código, ou OFX no Resolve com grão e flicker leves e o tremido de gate desligado quando tremia o A-roll).

## A ferramenta

https://osmo.inc/tools/film-emulation: grátis, roda no navegador, o vídeo não sai do Mac. Tem 126 estoques e looks
(vision3, portra, slide, preto e branco, 16 mm, super 8, cópias de 35 mm). Não tem API nem CLI pública. Use só o que
ela exporta; não copie código, shaders nem tabelas do app.

- **A cor vem da Osmo**, como LUT `.cube`.
- **A textura (grão, halation, gate, flicker)** não vem no LUT: ou se faz em código, ou se usa o plugin no Resolve.

## Os looks já exportados (`looks/`)

Todos para Sony S-Log3 · S-Gamut3 (a A7 IV), saída Rec.709 full, 65³. Os `.cube` não vão pelo Git: no PC, copie
a pasta do Mac.

| Arquivo | Look | Situação |
|---|---|---|
| `osmo_500t_slog3-sgamut3.cube` | Vision3 500T: interior com janela, quente e denso | usado na publi Intel |
| `osmo_cinema_slog3-sgamut3.cube` | commercial · cinema: limpo, preto denso | 2º lugar na publi Intel |
| `osmo_250d_slog3-sgamut3.cube` | Vision3 250D: luz do dia, mais claro e amarelo | não usado |
| `osmo_beauty_slog3-sgamut3.cube` | commercial · beauty: pele suave | não usado |
| `osmo_warm-print_slog3-sgamut3.cube` | 35mm print · warm print: bem quente | não usado |
| `osmo_answer-print_slog3-sgamut3.cube` | 35mm print · answer print | não usado |

Look novo: no app, carregue um quadro do material, escolha o estoque, ajuste, ponha a textura em "clean" e use
**export LUT** com a entrada certa (`709` para material já em Rec.709; `log` com a câmera e o gamut certos). Nome:
`osmo_<look>_<entrada>.cube`, e guarde aqui.

**Os seis looks acima são só os já exportados, não uma lista fechada.** O editor pode buscar outros looks nos 126 do
site, caso a caso, conforme a proposta do vídeo pedir (época, clima, tipo de material), sem pedir licença ao dono
para escolher. Escolheu um look novo: exporta como descrito acima, guarda aqui e registra na tabela e na entrega o
motivo da escolha.

## Como aplicar

**No Resolve** (projeto editado nele): o plugin OFX da Osmo (Apple Silicon, validado no Resolve Studio 21.1) leva cor
e textura. A API de script não insere OFX em nó de cor nem lê os parâmetros dele: o ajuste é pela página Color.

**Em código (ffmpeg)**, nesta ordem:
1. Decodificar em 16 bits (`format=gbrp16le`) antes de qualquer LUT, para não aparecer banding.
2. Correção por clipe (exposição, balanço) antes do LUT.
3. LUT: `lut3d=file=<arquivo>:interp=tetrahedral`. Em material log, o LUT `log` da Osmo **substitui** a LUT técnica
   do projeto; nunca as duas.
4. Halation, grafismos (por cima do grão ficam limpos, por baixo ficam integrados) e o grão por último.

**Fidelidade máxima:** o dono passa o master limpo pelo próprio app e exporta em ProRes 4444, com a textura deles
(passo manual: o agente não opera a janela de arquivos do sistema).

## Entrega

- Grão gasta bitrate: master em ProRes 422 HQ, upload com bitrate alto, e confira a peça já processada pela
  plataforma. Em vertical curto, reduza o grão ou fique só na cor.
- A saída é SDR Rec.709: não serve para HDR.

## Ainda não confirmado

Faixa do LUT no ffmpeg (full × legal), LUT `log` da Osmo contra a LUT técnica + `709`, e os termos de uso comercial
da Osmo. A documentação completa da Ilha antiga está em `Ilha de Edição/_arquivo/LINHA-MESTRA (Ilha antiga)/`.
