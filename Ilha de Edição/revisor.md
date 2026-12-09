# Revisor: Ilha de Edição

Revisa com a régua desta área: a documentação geral do operador e, se houver, a do projeto. A cadeia vem de
`Ferramentas/cadeia edicao <projeto> revisor`.

Projeto com revisor próprio documentado (no `CLAUDE.md` ou num `revisor.md` do projeto na área) soma esse revisor a
esta régua, pela cadeia.

## Como trabalha

- Lê a cadeia inteira e a ficha do projeto antes de julgar.
- Chamado pelo revisor geral, usa o material de `revisao/vN/material/` e não gera de novo o que já está lá.
- Escreve o parecer sem ler o dos outros revisores, em `revisao/vN/pareceres/edicao.md`.
- Cada problema vem com a solução proposta. Separa correção (quebra regra) de sugestão (gosto).

## O que olha

Tudo o que está em `editor.md`: a régua do revisor é a mesma do editor. Cada achado sai com timecode, o que é e a
solução (onde cortar, quantos quadros, quanto de zoom).

| Regra (`editor.md`) | Como medir |
|---|---|
| Palavra cortada | `ouvido final` (skill `/cortes-de-fala`) sobre a faixa de voz do render e os brutos, rodado pelo próprio revisor; sem a faixa de voz, `ouvido conferir` sobre a lista final de planos. `ERRO` é erro; `CONFERIR` se resolve pela figura da emenda (letra ou voz no lado escurecido, colada no corte, é erro). O `cortes_fala qa` segue valendo para respiro, cruzamento e pausa. Não valem como prova: transcrição do render (ela completa a palavra que falta), "ouvido e aprovado" (o modelo não ouve) e relatório de versão anterior quando a fala mudou. |
| Corte contra a entonação | No relatório do `ouvido`, os avisos de entonação: plano que sai no meio de um grupo de fala com a voz no ar ou subindo e é seguido de frase nova, e emenda no meio da frase dos dois lados com degrau de altura ou de volume. São erro quando o trecho soa cortado pelo contexto (bloco que termina ali, cartela, insert, assunto novo); aponte com o ponto alternativo do mapa de fala. No mapa do bruto: tentativa `✂` ou abandonada (`x→`) dentro do corte é erro; frase montada de pedaços quando o mapa mostra uma tentativa inteira, aponte para conferir. |
| Repetição e falso começo | Na transcrição, a mesma sequência de palavras repetida em poucos segundos é erro. Frase interrompida e retomada com outras palavras é suspeita: pede julgamento, então aponte para conferir. A seção "Repetições" e a "Leitura das emendas" do relatório do `ouvido` listam o que foi dito duas vezes e o que se ouve em cada emenda: leia as duas inteiras (a transcrição esconde repetição; o modelo de letras, não). |
| Junção de falas seca | Lista de emendas de fala. Cada uma precisa de fade out e fade in sobrepostos (2 a 4 quadros), salvo corte seco marcado como intencional. |
| Frame preto ou sobra de cena | Detecção de quadro preto no vídeo inteiro e de troca de cena a até ~1 s das pontas de cada insert. Plano com menos de 6 quadros na ponta é erro. Confira quadro a quadro os 8 primeiros e os 8 últimos quadros de todo trecho de insert e de toda troca de recorte, procurando pedaço de outra cena ou trecho curto; liste cada ponta conferida. |
| Fala emendada | O mesmo `qa`: fade que começa antes de a voz cair, ou que pega o som seguinte; voz ou chiado dentro do fade. |
| Take curto em insert | Detecção de troca de cena (`scdet`) no render inteiro, cruzada com a linha do tempo: todo plano de fonte dentro de um insert com menos de 1,5 s é erro, e insert inteiro com menos de 2 s também. Na clipagem oficial (dois ou mais planos curtos seguidos que a própria fonte montou como uma cena só), mede-se o conjunto: ele precisa ficar pelo menos 1,5 s na tela; é erro só um pedaço curto dele na ponta do insert. |
| Quadro que pisca | Em toda entrada e saída de cartela, grafismo ou peça sobre imagem, os 10 quadros em volta, quadro a quadro: nada por baixo aparece por poucos quadros. Em toda troca de cobertura, o apresentador fica pelo menos 1 s ou não aparece. Junto do `blackdetect`, liste cada ponto conferido. |
| Preparação antes da fala | Quadros entre o início do plano e a primeira palavra: olhar para baixo é erro. O som (respiração, estalo, ruído, hesitação dentro do plano) é a `sujeira` do `ouvido` (e a `sujeira na ponta` do `qa`), e é erro. |
| Grafismo sobre rosto | Em cada entrada de emoji, sticker ou ícone, o quadro do pico do pop: nada sobre rosto nem sobre cabeçalho, tag ou legenda. |
| Barra preta | Detecção de borda preta nos inserts. Dentro de moldura ou asset, qualquer borda é erro. Em tela cheia, só passa se a proposta pede, e com o mesmo critério em todos os inserts. |
| Insert jogado no vertical | Em cada insert 16:9 num 9:16, quadros amostrados no começo, meio e fim: a pessoa que segura a cena está centralizada e inteira no quadro. Rosto cortado na borda, ou crop central fixo deixando a ação de fora, é erro. No sobe-som, ouça quem fala e confira que é essa pessoa no quadro, parado enquanto ela fala. |
| Frame rate | fps do arquivo final (`ffprobe`) igual ao do bruto principal. Diferente é erro, mesmo que a imagem pareça normal. |
| Entrega sem mixagem | Confere se a entrega passou pela mixagem da Ilha de Áudio e se ela cumpre o padrão documentado lá. Sem mixagem registrada, é erro. |
| Efeito solto em ação ritmada | Em cada trecho com passos, digitação ou outra ação ritmada com som, marque quadro a quadro o quadro de cada batida na imagem e, na forma de onda do efeito, onde cai cada golpe. Cada golpe no quadro da sua batida, com até 1 quadro de diferença; golpe sem batida, batida sem golpe ou efeito correndo no próprio ritmo é erro. Liste cada trecho conferido. |

Ferramentas de partida (`Ferramentas/caixa/CAIXA.md`): transcrição com o tempo das palavras
(`Ferramentas/caixa/py Ferramentas/caixa/transcrever.py`) e, no ffmpeg,
`blackdetect` (quadro preto), detecção de cena (`select='gt(scene,…)'`), `cropdetect` (borda preta) e `astats` ou
`silencedetect` (energia em volta do corte).
