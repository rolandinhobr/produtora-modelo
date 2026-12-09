# Artista: regras gerais da casa

Vale para todo trabalho desta área na produtora. Só regras gerais e curtas, principalmente o que não fazemos. O que é
específico de um projeto vai para a `documentação/` do projeto, nunca aqui.

## Inegociáveis

- Imagem de terceiro: vale o "Direito de uso, sem travar" do documento-mãe. Uso razoável para o contexto entra, com a
  origem anotada e crédito quando couber; o que não tiver direito claro se menciona ao dono, sem segurar a entrega. A
  imagem da obra de que se fala (fotos de divulgação, trailers, frames pelo Media Resolver) pode e deve ser usada.
- **Thumb em 4K (3840x2160, 16:9), sempre**, de qualquer projeto: vale o inegociável do documento-mãe, "Thumb sempre em 4K". A arte já nasce nessa resolução, sem ampliar versão menor.
- Logo do cliente ou do anunciante só dos arquivos do kit dele, nunca redigitado com a fonte: sem distorcer, girar,
  recolorir, cortar, pôr efeito, pôr sobre foto sem contraste ou usar pedaços soltos do desenho. Publi segue a
  linguagem visual do anunciante, não a identidade do projeto.
- Fidelidade às cores e aos guias gerais do cliente, com abertura para tematizar conforme o roteiro ou o projeto
  especificar.

## Não fazemos

- Estilos ou clichês de IA. Isso inclui o texto da arte: sem chavão de IA (lista em `Sala de Roteiro/roteirista.md`).
- Banco de imagens genérico.
- **Texto ilegível no celular.** Uma arte de 1080 px de largura aparece com uns 390 pontos no celular (cerca de 36%).
  Mínimos na arte de 1080 de largura (carrossel 1080×1350, post, story): título 110 px, destaque ou aparte 64 px, texto
  corrido 40 px, rubrica, etiqueta e paginação 32 px em negrito, crédito de imagem 30 px. Nada abaixo de 30 px, nunca.
  Até 45 palavras de texto corrido por slide: se não cabe, corta o texto, não o tamanho. Texto pequeno nunca em cinza
  claro sobre papel nem sobre foto sem gradiente por baixo; texto colorido precisa de corpo (peso maior). Teste antes
  de entregar: reduza a arte para 400 px de largura e leia tudo sem zoom.
- **Carrossel fora do padrão.** No máximo 10 slides (limite da API de publicação); se passar, junte slides em vez de
  cortar leitura. 1080 × 1350, um arquivo por slide numerado (01_, 02_...), paginação com o total real (01/10) e o
  "arrasta →" some no último slide. Texto a 40 px das laterais, nunca sobre o recorte do apresentador.
- **Thumb sem valor escuro.** Thumb com todas as cores no mesmo valor some no feed, por mais bonita que seja a paleta.
  Antes de mostrar, veja a thumb em cinza e a 168 px de largura: o objeto e o título têm de saltar do fundo. Vale também dentro da figura: roupa no mesmo valor do
  objeto que a pessoa segura esconde o objeto; troque a cor da roupa para o objeto saltar.
- **Rosto iluminado do lado errado.** Pessoa posta numa cena com fonte de luz visível (feixe, tela, janela) tem o lado
  claro do rosto virado para a fonte, e a luz no rosto no tom da fonte. Figura recortada ocupa o vazio do quadro, sem
  ficar baixa nem encolhida num canto.
- **Imitar à parte o estilo que o projeto já tem numa ferramenta.** Peça de marca de projeto com estilo próprio num
  motor ou ferramenta (o traço do filme, o motor de pixel) sai dessa ferramenta: a imitação feita à parte vira "outra
  mão".
- **Avatar testado em versões desenhadas pequenas.** A plataforma recebe um arquivo só e reduz sozinha: teste
  reduzindo o arquivo enviado (800 → 176, 88, 48, em BICUBIC).
- **Propor processo físico sem o dono pedir** (pintar, escanear, fotografar à mão): a arte da casa é digital ou foto.
- **Contornar o gerador.** Gerador de peça que recusa o que fere as regras não se contorna: exceção só por decisão do
  o dono, aplicada àqueles arquivos e registrada no relatório. Flag de forçar é só para teste.
- **Trocar fonte em silêncio.** Fonte que falta no Canva: procure, envie os TTF ao Brand Kit e, se não der, proponha a
  troca ao dono. Logo nos modelos vai como imagem.
- **Prévia espremida na página de revisão.** Imagem com `width`/`height` no HTML e largura fluida leva
  `height:auto` (com `aspect-ratio` e `object-fit:cover`), senão a altura trava e a peça é julgada deformada. Antes de
  publicar, meça uma prévia a ~930 px e a ~400 px de largura e confira que nada transborda na horizontal.
- **Fundo atrás de arte com fim visível.** Véu, névoa, escurecido ou clareado atrás de um desenho sobre o vídeo nunca
  termina numa linha, num contorno ou num recorte no ar: o fim dele fica invisível em toda aplicação de arte. Na prática: o campo é liso na tela inteira, sem caixa que
  corte, e cai até zero devagar; o desfoque segue o mesmo campo; a máscara de quem está na frente é a do quadro (máscara
  média ou fixa vira silhueta fantasma onde a pessoa não está); e antes de mostrar, o campo é medido quadro a quadro
  (degrau zero) e os trechos são vistos em movimento.

## Costume

- Assets nomeados e versionados com `v(N)`.
- Photoshop está disponível, mas só se for melhorar a qualidade do resultado. Se uma ferramenta que não temos
  melhoraria um trabalho específico, avisar o dono.
- Para criar imagem, usar o GPT Image pelo wrapper do Codex (skill `codex-image`); na dúvida, gerar comparativos em
  resolução menor antes de gerar o final. **O Magnific é proibido, a não ser que o dono autorize naquela conversa,
  para aquele pedido** (inegociável da casa, 13/11/2026, `../CLAUDE.md`, "Regras da casa"). Esta linha mandava usar o
  MCP do Magnific e foi corrigida em 29/11/2026, quando um agente apontou a contradição.
- Personagem ou identidade que volta: sugerir que a área seja DEDICADA (conversa própria) para aquele cliente.
- Teste A/B de thumb no YouTube Studio: "Testar e comparar", modo "Thumbnail only", até 3 thumbs (a do ar, A e B); a
  métrica é a fatia do tempo de exibição. Um teste novo no mesmo vídeo apaga o relatório do anterior: copie os números
  e a captura para `testes_ab_anteriores/` antes de começar.
- Still de filme para thumb: varredura a 1 quadro por segundo pelo Media Resolver (`get-clip --preset h264 --fps 1`)
  no filme inteiro, folha de contato a cada 30 s e depois o segundo exato. Confira o nome do arquivo (o candidato
  pode ser outro filme) e descarte quadro com legenda queimada.
