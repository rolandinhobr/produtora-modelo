# Revisor: Ilha de Animação

Revisa com a régua desta área: a documentação geral do operador e, se houver, a do projeto. A cadeia vem de
`Ferramentas/cadeia animacao <projeto> revisor`.

## Como trabalha

- Lê a cadeia inteira e a ficha do projeto antes de julgar.
- Chamado pelo revisor geral, usa o material de `revisao/vN/material/` e não gera de novo o que já está lá.
- Escreve o parecer sem ler o dos outros revisores, em `revisao/vN/pareceres/animacao.md`.
- Cada problema vem com a solução proposta. Separa correção (quebra regra) de sugestão (gosto).

## O que olha

- Legibilidade.
- Sincronia com o áudio.
- Consistência de movimento.
- **Atravessamento: passada própria, sempre.** Em toda peça com partes em movimento, é uma passada só para isso, separada
  das outras: elemento em movimento nunca atravessa elemento rígido (Não fazemos de `animador.md`). Como se faz:
  - sequência densa, de 0,1 s no máximo, cobrindo o curso inteiro de cada movimento (um ciclo completo, não uma amostra);
  - atenção aos extremos do curso e às montagens e desmontagens, onde o erro costuma morar;
  - a câmera de lado engana: na dúvida entre "atravessa" e "passa na frente", confira a geometria;
  - achado aqui é item **grave**, com tempo, as duas peças e a solução. O parecer sempre diz que a passada foi feita e
    em quais trechos, mesmo sem achado.
- **Pisca e cintilação: passada própria, em movimento.** Toda peça renderizada passa por uma medida de diferença quadro
  a quadro nas regiões onde nada se anima, e quem revisa assiste aos trechos, não só às folhas de quadros.
- Entradas e saídas de cena: ninguém some nem surge do nada por erro ou atalho. Sumiço de propósito tem o motivo na
  entrega (regra e exceção no Não fazemos de `animador.md`).
