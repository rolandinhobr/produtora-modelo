---
name: atualizar-modelo
description: Compara a documentação e as ferramentas desta produtora com as do repositório-modelo e adota, item por item, só o que a pessoa aceitar. Use quando ela pedir "/atualizar-modelo", "tem novidade no modelo?", "atualiza minha produtora" ou "compara com o modelo".
---

# Atualizar do modelo

Traz novidades do repositório-modelo sem sobrescrever o que a pessoa personalizou. Nada é adotado sem o sim dela.

1. **Conectar (só na primeira vez).** Se `git remote` não lista `modelo`, pergunte a URL do repositório-modelo e rode
   `Ferramentas/atualizar-modelo/atualizar_modelo.py conectar <URL>`.
2. **Ver o que mudou.** `atualizar_modelo.py mudancas`. Para cada arquivo ele diz se a pessoa também o alterou.
3. **Apresentar em grupos**, em linguagem simples (regras gerais, ferramentas, áreas), com uma frase do que muda em cada.
   Arquivos que a pessoa não alterou: proponha adotar em bloco. Os que ela alterou: mostre `atualizar_modelo.py ver
   <arquivo>` e combine à mão, preservando as escolhas dela.
4. **Adotar** com `atualizar_modelo.py adotar <arquivos>` só o que ela aceitou; para os alterados, edite o arquivo
   dela em vez de sobrescrever.
5. **Fechar** com `atualizar_modelo.py fechar`, mesmo que ela tenha recusado itens (eles voltam a aparecer só se o modelo
   mudar de novo).

Valores `<ASSIM>` nos documentos são marcadores: ajude a preencher se a pessoa quiser.
