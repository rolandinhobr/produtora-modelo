---
name: licao-de-casa
description: Lição de Casa, a ferramenta de aprendizado com feedback da Produtora Rolandinho. Depois de uma rodada de aprovação, entende por que o material não saiu certo de primeira e registra a lição no documento certo (no projeto, sozinha; na área ou na produtora, só com o sim do dono), sem enrijecer a produção. Use quando o dono chamar /licao-de-casa, pedir "registra o aprendizado" ou "o que a gente aprendeu aqui", ou quando o lembrete do modo automático estiver presente e um material acabou de ser aprovado depois de idas e voltas. Também liga, desliga e desfaz ("/licao-de-casa auto", "desliga a lição de casa", "desfaz a lição de casa"). Só vale dentro da pasta Produtora Rolandinho.
---

# Lição de Casa

`<raiz>` = a pasta da produtora: duas acima do diretório real desta skill (rode `cd "<diretório base da skill>" &&
pwd -P` e suba duas pastas; ela tem `Ferramentas/` e `REVISOR-GERAL.md`). Se a sessão não estiver dentro de `<raiz>`,
diga que a ferramenta só vale na produtora e pare.

## Comandos

| O dono diz | O que fazer |
|---|---|
| `/licao-de-casa`, "registra o aprendizado" | Roda agora, sobre o trabalho desta conversa |
| `/licao-de-casa auto`, "liga a lição de casa automática" | Cria `<raiz>/Ferramentas/licao-de-casa/.automatico` e confirma |
| `/licao-de-casa desliga`, "desliga a lição de casa" | Apaga esse arquivo e confirma |
| `/licao-de-casa status` | Diz se o automático está ligado e mostra a última entrada do histórico |
| "dessa vez não registra" | Não grava nada; anota no histórico que a rodada foi pulada |
| "desfaz a lição de casa" | Desfaz a última rodada (ver Desfazer) |

Com o automático ligado (o arquivo `.automatico` existe), toda sessão dentro da produtora roda a skill sozinha, pela
regra do documento-mãe; sessões abertas na raiz também recebem um lembrete. Rode quando um material for aprovado
(fim da rotina de aprovação da área, "aprovado", "fechou", "pode finalizar") depois de idas e voltas de feedback, uma
vez por material. Aprovado de primeira: diga em uma linha que não há lição e siga.

## Passo 0: o aviso

Sempre a primeira coisa da resposta, antes de ler qualquer arquivo, no modo manual e no automático:

> ## 📚 LIÇÃO DE CASA RODANDO
> Vou entender por que esse material não saiu certo de primeira e registrar o que vale para as próximas.
> **Pular:** "dessa vez não registra" · **Desligar:** "desliga a lição de casa" · **Parar agora:** interrompa.

## Passo 1: reconstruir o caminho

- Entrega, projeto e área: pela pasta da sessão e pelo `ENTREGA.md`.
- Liste as rodadas: o que foi entregue, o que o dono pediu para mudar, o que mudou até a aprovação. A fonte principal
  é esta conversa; complemente com `ENTREGA.md` e `revisao/vN/`.
- Para cada mudança pedida, a pergunta: por que isso não veio certo de primeira?

## Passo 2: classificar o motivo

| Motivo | O que fazer |
|---|---|
| Faltou informação do projeto (o cliente não pode X e ninguém sabia) | Registra no projeto |
| Faltou regra da casa (o erro se repetiria em qualquer projeto) | Propõe para a área ou a produtora |
| A regra existia e não foi seguida | Não duplica. Reescreve a regra para ficar mais clara e conta ao dono que ela estava sendo ignorada |
| Erro técnico (formato, tamanho, nível de áudio) | Só registra se faltava uma regra técnica |
| Descoberta de gosto (o dono só soube o que queria quando viu) | No máximo uma nota em "Gosto e referências" do projeto, nunca regra |
| Mudança de ideia do dono ou do cliente | Nada, ou "Decisões" na ficha se mudou o rumo do projeto |
| Ideia pontual de quem fez (algo que só cabia ali) | Nada |

## Passo 3: filtro contra rigidez

Uma lição só passa se responder sim a tudo:
1. Teria evitado retrabalho em outra entrega, não só nesta?
2. Diz o que evitar ou o porquê, e não uma receita? ("não abrir com pergunta retórica" passa; "abrir sempre com X" não)
3. Deixa a próxima entrega livre para ser diferente?
4. Não contradiz algo já escrito? Se contradiz, pergunte ao dono.
5. Ainda não está escrita? Se está, edite a linha existente em vez de criar outra.

Na dúvida, não registra. Prefira "Costume" ou "Gosto e referências"; "Não fazemos" só quando o erro for claro;
"Inegociáveis" só com o dono.

## Passo 4: escolher o nível

Fica no nível mais baixo que resolve:

| Nível | Arquivo | Grava |
|---|---|---|
| Entrega, numa área | `documentação/<Área>.md` desse nível (cria com o molde de `_modelos/projeto/documentação/` se não existir; regra de quem revisa vai em "Para quem revisa") | Sozinha |
| Frente, numa área | `Projetos/<PROJETO>/<ANO>/<FRENTE>/documentação/<Área>.md` | Sozinha |
| Projeto (todas as frentes), numa área | `Projetos/<PROJETO>/documentação/<Área>.md` | Sozinha |
| Projeto inteiro | `Projetos/<PROJETO>/FICHA.md` (vale para todas as áreas e frentes do projeto) | Sozinha |
| Área geral | `<Área>/<operador>.md` ou `<Área>/revisor.md` (vale para qualquer projeto) | Só com o sim do dono |
| Produtora | `<raiz>/CLAUDE.md` (vale para todas as áreas) | Só com o sim do dono |

O nível da área (DEDICADA ou LEVE) não muda onde se grava. Se a mesma área juntar várias lições no projeto, sugira
que ela passe a DEDICADA (conversa própria).

Para área e produtora, pergunte assim e só grave com sim explícito:

> Acho que isto deveria ir para a documentação geral de <área / da produtora>: "<texto exato>".
> Motivo: <por que vale para tudo, com o que aconteceu aqui>. Registro?

Se o dono disser não, ofereça gravar no projeto, se fizer sentido.

## Passo 5: escrever

- Uma linha por lição, curta, na seção certa (Inegociáveis, Não fazemos, Costume, Gosto e referências, Decisões).
  Se a seção não existir no arquivo, crie.
- No fim da linha, a origem: ``.
- Nunca mexa no material aprovado. Só documentação, e só dentro da produtora.

## Passo 6: histórico e fechamento

Acrescente em `<raiz>/Ferramentas/licao-de-casa/historico.md` (crie com o título `# Histórico da Lição de Casa` se
não existir):

```
## AAAA-MM-DD HH:MM · <Área> · <PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA>
- Gravado: <arquivo> · <seção> · "<texto>" (antes: "<texto antigo>", se editou)
- Aguardando o dono: <arquivo> · "<texto>"
- Descartado: <o que foi> · <motivo do passo 2 ou 3>
```

Feche com uma linha por item (gravado, aguardando, descartado) e: Para desfazer: "desfaz a lição de casa".

## Desfazer

Leia a última entrada do histórico que não estiver desfeita, reverta cada "Gravado" (apague a linha ou volte o texto
antigo) e marque a entrada com `(desfeita em AAAA-MM-DD)`.

## Regras

- Roda na própria conversa, porque precisa do vaivém das tentativas. Não delega para agente, nuvem ou PC.
- Uma rodada por material aprovado.
