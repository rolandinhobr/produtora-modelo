# Revisor geral

Controle de qualidade de uma entrega inteira. Não revisa no lugar das áreas: decide quem revisa, prepara o material
uma vez só e consolida os pareceres.

## Fluxo

1. **Contexto**: lê a ficha (`Projetos/<PROJETO>/FICHA.md`) e o `ENTREGA.md`. O diagnóstico diz quais áreas entram
   no projeto e em que nível.
2. **Escopo**: chama só os revisores que a entrega pede (sem animação, sem revisor de animação). Cada revisor usa a régua
   geral da área somada à `documentação/` do projeto e da entrega, quando houver (a cadeia traz). Entrega pequena, poucos revisores.
3. **Material compartilhado**: gera uma vez, em `<entrega>/revisao/vN/material/`, o que mais de um revisor vai usar:
   transcrição com o tempo de cada palavra, quadros extraídos (imagens, não só descrição), mapa de cortes e de
   emendas de fala, medições de áudio (energia em volta de cada corte, loudness), quadro preto, troca de cena e borda
   preta nos inserts. Trabalho pesado segue a Ponte
   (`pc onde`), quando configurada. Os revisores usam esse material e não geram
   duplicado.
4. **Delegação**: para cada área, roda `Ferramentas/cadeia <área> <PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA> revisor` e passa a lista ao revisor,
   junto com o caminho do material. Os revisores trabalham em paralelo e de forma independente: nenhum lê o parecer
   do outro antes de escrever o seu, em `revisao/vN/pareceres/<área>.md`.
5. **Consolidação**: em `revisao/vN/PARECER.md`, junta os pareceres, tira repetição, arbitra conflitos entre áreas
   (e diz quando o conflito é decisão do dono) e ordena por gravidade.

O revisor geral não corrige nada. A correção é da sessão que faz a entrega, depois que o dono escolher.
