# Skills de Instagram: adaptação para português do Brasil

Outubro de 2026. Pacote de origem: [Jakeschincariol/instagram-agent-skill](https://github.com/Jakeschincariol/instagram-agent-skill) (13 skills, MIT).

## Resumo

- **O que não funcionava em português.** As 13 skills liam bem em português, porque o Claude entende as instruções em inglês. O que falhava eram os cinco scripts que dão nota, medem tempo e limpam texto: eram feitos para o inglês e davam resultado errado em português.
- **O que mudou.** Tudo foi refeito em português do Brasil, e as decisões vieram de quatro frentes:
  - três pesquisas na web;
  - uma medição própria em 149 Shorts de 15 criadores brasileiros, incluindo cinco canais de cultura pop, cinema, séries e livros;
  - testes de paridade com o original em inglês, que continua funcionando com `--lang en` e dá notas idênticas às dele.
- **Achados que mudaram a adaptação:**
  1. **Criador brasileiro fala rápido.** A mediana é de 6,1 sílabas/s (189 palavras por minuto) com a edição. A literatura sugeria 150 palavras/min. Com o número da literatura, todo roteiro sairia com tempo superestimado em uns 25%. A skill usa 6,0 sílabas/s e calcula o tempo por **sílaba**, não por palavra.
  2. **O pontuador de ganchos em português pega gancho ruim melhor que o original** (AUC 0,92 contra 0,83) e, como o original, **não prevê viral** (0,46, cara ou coroa entre os mais e os menos vistos de um canal). Serve para matar gancho fraco antes de gravar, não para escolher entre dois bons.
  3. **As fórmulas em inglês traduzidas nomeavam só 15% dos ganchos brasileiros.** Com 14 fórmulas brasileiras (9 da pesquisa e 5 achadas nos Shorts), chegou a 37% dos vídeos de monólogo. Entre as novas: O Detalhe Que Ninguém Viu, Explicado / Teoria, Acabou de Acontecer e Em Tal Data, as mais comuns em cultura pop.
  4. **O Brasil tem regra que o original não tinha.** O Guia CONAR de influenciadores, em vigor desde 13/05/2026, pede "parceria paga" e #publi visíveis antes do "... mais". A legenda agora é revisada para isso, e também para bets, crédito "sem consulta", ganho garantido e antes e depois em saúde.
- **Defeitos do original corrigidos:**
  - o humanizador partia emoji composto (👨‍👩‍👧);
  - o pesquisador de virais lia "1,2 mi" como 12 views;
  - qualquer palavra contava como "palavra-chave" de CTA;
  - o pontuador em inglês inflava a nota com palavras maiúsculas depois de ponto.

## 1. O que estava quebrado em português

| Ferramenta | Problema | Efeito |
|---|---|---|
| Nota do gancho e planilha de tempos | Só reconheciam letras sem acento ("cláusula" virava "cl" + "usula") | Contagem de palavras, tempo e detecção de loop errados |
| Nota do gancho | Palavras de tensão, números falados, "você" e aberturas fracas só em inglês | "Você está perdendo dinheiro sem saber" levava 30 (FRACO); "You are losing money without knowing it", 52 |
| Planilha de tempos | 165 palavras/min, número do inglês | Tempo errado para roteiro em português |
| Humanizador | Léxico de vícios de IA só em inglês ("delve", "tapestry") | Não achava "mergulhar", "vale ressaltar", "no cenário atual" |
| Revisor de legenda | Hashtag com acento cortada (#educação virava #educa); CTAs só em inglês | Contagem e pedido errados |
| Pesquisa de virais | Números "1,2 mi" e "9,6 mil" lidos como 12 e 96 | Ranking errado |

## 2. O que a pesquisa trouxe

Os detalhes e as fontes de cada ponto estão em `~/.claude/instagram/fonte-ptbr/pesquisa/`.

- **Fala e tela.**
  - Os estudos brasileiros medem fala espontânea em 4,2 a 5,1 sílabas/s. Não há medição publicada de criador de vídeo curto, por isso medimos (seção 3).
  - Para o texto da tela, o guia de legendagem da Netflix para PT-BR dá até 42 caracteres por linha e 17 por segundo. A skill usa até uns 35 caracteres por card.
- **Instagram em 2025-2026.**
  - 5 hashtags por post (desde 18/12/2025).
  - Carrossel com até 20 itens.
  - A grade do perfil virou 3:4 em janeiro de 2025.
  - Posts de contas profissionais aparecem no Google desde 10/07/2025, o que dá mais peso ao termo de busca na legenda.
  - Os três sinais que Mosseri citou: tempo de exibição, curtidas por alcance e envios por alcance.
- **Brasil.**
  - Público: 147 milhões alcançáveis, 57% mulheres, faixa principal de 25 a 34 anos.
  - Opinion Box 2026: 77% salvam posts e 84% compartilham. 68% já receberam DM automática, e 70% deles aprovam.
  - O WhatsApp é o balcão: é a principal ferramenta de venda digital para 74% dos pequenos negócios (Sebrae).
  - Janela de postagem de partida: 18h às 21h (Brasília). Valide no Insights.
- **Ganchos e tom** (consenso de praticantes; não existe estudo de saturação):
  - Batidos: "ninguém te conta" literal, "99% das pessoas", "isso mudou minha vida", "confia em mim", "este é o seu sinal".
  - Funcionam: o erro que você cometeu, "quanto custa", POV e "quando você...", "antes eu... hoje...", autoironia, minissérie "Parte 1".
  - Rejeição: guru, promessa de ganho rápido, publi escondida, linguagem de venda traduzida.
- **Regras.**
  - Guia CONAR 2026 (publi).
  - Lei 14.790/2023 e Anexo X do CONAR, de 27/09/2026 (bets).
  - CDC, art. 54-C (crédito "sem consulta").
  - Conselhos de saúde: CFM 2.336/2023, CFO 196/2019, CFN 856/2026.
  - CVM (finfluencer) e LGPD (dado captado em DM).
- **Vícios de IA em português.**
  - Não há estudo de frequência como o de Kobak et al. em inglês. Montamos o léxico com fontes brasileiras e da Wikipédia, e cada item tem peso pela força da evidência.
  - O travessão em português é legítimo, e hoje o ChatGPT o usa menos que gente. Mesmo assim, o leitor de rede brasileiro ainda o lê como IA, então o humanizador o tira.
  - Aspas curvas deixaram de pesar: o iPhone as produz sozinho.

## 3. A medição própria

Selecionamos 15 canais brasileiros em sete grupos de nicho:

| Nicho | Canais |
|---|---|
| finanças | Primo Rico, Me Poupe!, o dono Perini |
| ciência | Ciência Todo Dia, Manual do Mundo, Nerdologia |
| humor | Porta dos Fundos |
| fitness | Renato Cariani, Leandro Twin |
| negócios | Joel Jota |
| podcast | Cortes do Flow |
| cultura pop, cinema, séries e livros | Pipocando, Carol Moreira, Jovem Nerd, Pipoca e Nanquim |

De cada canal, os 5 Shorts mais vistos e os 5 menos vistos. Baixamos só as legendas automáticas com o tempo de cada palavra, sem vídeo e sem login.

| Medida | Resultado |
|---|---|
| Velocidade de fala (mediana) | 6,14 sílabas/s, quartis 5,4 a 6,8 (189 palavras/min) |
| Cultura pop / finanças / negócios | 5,9 / 6,4 / 6,9 sílabas/s |
| Gancho real x gancho ruim de propósito | AUC 0,92; 15 de 15 ruins abaixo da mediana |
| Mais vistos x menos vistos do mesmo canal | AUC 0,46 (não prevê) |
| Fórmulas nomeadas | 37% dos Shorts de monólogo; 3 de 30 nos de diálogo, esquete e podcast |
| Paridade com o original (26 ganchos) | diferença mediana de -1,4 ponto, correlação de 0,78 |

Dois ajustes vieram dos dados:
- "Olha" e "você sabia" saíram da lista de aberturas fracas, porque aparecem em Shorts de alto desempenho.
- Cinco fórmulas foram criadas a partir dos ganchos que nenhuma fórmula nomeava.

**Limites:**
- São Shorts do YouTube, não Reels: o Instagram não tem views públicas coletáveis sem login.
- A cobertura das fórmulas foi medida na mesma amostra usada para ajustar, então é otimista.
- São 10 vídeos por canal.

## 4. O que mudou em cada skill

| Skill | O que mudou |
|---|---|
| `/ig-reel` | Nota e tempo em português (sílabas, "R$ 18 mil" contado como se fala); 40 fórmulas; texto de tela até ~35 caracteres; área segura conservadora; CTA brasileiro por tipo de conteúdo; regra de nicho regulado; exemplo com notas reais do script |
| `/ig-human` | Léxico PT-BR com pesos; português de Portugal convertido; troca só quando a concordância aguenta (o resto é sinalizado); voz medida por "pra/tá/a gente"; emoji composto preservado |
| `/ig-caption` | Checagem de publi (CONAR 2026) e de nicho regulado; CTAs brasileiros; hashtag com acento; termo de busca pensado também para o Google |
| `/ig-viral` | Lê números do app em português; cabeçalho em português; legendas `pt-orig`; ferramentas usadas no Brasil |
| As outras 9 | Localizadas: exemplos brasileiros, WhatsApp, LGPD na DM automática, horários de Brasília, "você/cê/tu", fórmulas brasileiras citadas. Mesma estrutura e mesmas regras de segurança |

## 5. Onde está cada coisa

- **Skills em uso:** `~/.claude/skills/ig-*`
- **Repositório da adaptação, com histórico git:** `~/.claude/instagram/fonte-ptbr/`
  - o primeiro commit é o original intacto;
  - `LEIAME.md` explica como reinstalar e como desfazer;
  - `pesquisa/` tem as 4 pesquisas com fontes, os scripts de calibração e o teste de ponta a ponta.
- **Original em inglês guardado:** `~/.claude/instagram/original-en/`
- **Perfil de voz:** `~/.claude/instagram/voice.md`. Ainda não existe. É o próximo passo: preencha a partir do modelo ou mande 3 Reels seus para eu montar.
