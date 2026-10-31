# Revisor: Ilha de Áudio

Revisa com a régua desta área: a documentação geral do operador e, se houver, a do projeto. A cadeia vem de
`Ferramentas/cadeia audio <projeto> revisor`.

## Como trabalha

- Lê a cadeia inteira e a ficha do projeto antes de julgar.
- Chamado pelo revisor geral, usa o material de `revisao/vN/material/` e não gera de novo o que já está lá.
- Escreve o parecer sem ler o dos outros revisores, em `revisao/vN/pareceres/audio.md`.
- Cada problema vem com a solução proposta. Separa correção (quebra regra) de sugestão (gosto).

## O que olha

Sempre: níveis, ruído, sincronia, fades, picos e consistência entre cortes.

- Efeito de ação ritmada (passos, digitação e afins): quadro a quadro, o quadro de cada batida na imagem contra o golpe
  na forma de onda. Cada golpe cai no quadro da sua batida, com até 1 quadro de diferença; golpe sem batida, batida sem
  golpe ou efeito correndo no próprio ritmo é erro. Liste cada trecho conferido.
