# Referências: estantes e acervo

Duas fontes, um painel (`galeria/`, porta 8768):
- **Estantes** (`estante.py`, skill `/referencias`): o que o dono junta para um projeto, ainda não analisado. Ver
  "Estante de um projeto" no fim.
- **Acervo** (`acervo.py`): o que a produtora aprendeu.

## Acervo

Onde a produtora guarda as referências que aprendeu. Hoje quem alimenta é a `/engenharia-reversa`; o formato é geral
para que outras formas de registrar referência (salvar um link, uma imagem, uma referência de cliente) entrem no mesmo
acervo e na mesma galeria, mudando só `tipo` e `origem.via`.

- Acervo: `Referências/acervo/<id>/`, na raiz da produtora. Fica fora do Git (como os projetos): é de cada máquina.
- `ref` (linha de comando) e `galeria/` (página local, porta 8768) mexem no acervo pela mesma biblioteca, `acervo.py`.
- `vigia.py`: espera o "Usar no chat" da galeria e acorda a sessão que a abriu.
- Pastas são rótulos (`pasta` na ficha), não diretórios: mover não muda caminho. Pastas vazias ficam em
  `Referências/pastas.json`. Apagar manda para `Referências/.lixeira/`; "Apagar de vez" só pela galeria, com
  confirmação.

## Uma referência

```
Referências/acervo/<aaaa-mm-dd-nome>/
  ficha.json   obrigatório
  receita.md   como refazer (quando foi aprendida)
  capa.jpg     cartão da galeria
  previa.mp4   trecho leve (480p, até 2 min) que toca na galeria
  quadros/     quadros que explicam a receita
```

## ficha.json (esquema `referencia/1`)

| Campo | O que é |
|---|---|
| `titulo`, `tipo`, `origem` | obrigatórios. `tipo`: `video` (hoje). `origem`: `via` (quem registrou: `engenharia-reversa`), `link`, `arquivo`, `autor`, `trecho` |
| `foco` | o que interessava na referência (a resposta à pergunta inicial) |
| `resumo` | uma linha |
| `tags` | lista curta, para a busca |
| `pasta` | rótulo de organização, `A/B` para subpasta; vazio = sem pasta |
| `veredito` | `aprendeu` (`sim`, `em parte`, `não`), `grau` e `complexidade` (1 a 5), `grau_teto` (opcional: o grau com o que falta), `parte_mais_dificil`, `camadas` (`[{camada, grau, como}]`) |
| `faltando` | `[{o_que, para_que, como_obter, custo}]` |
| `fontes` | `[{link, tipo, confianca, nota}]`; `confianca`: `confirmada`, `plausível`, `marketing`, `contradita` |

O `ref salvar` dá o `id`, as datas, os rótulos das escalas e a lista de arquivos; recusa ficha sem os obrigatórios ou
com veredito incompleto. Escalas de grau e complexidade: `../engenharia-reversa/SKILL.md`, passo 6.

## Estante de um projeto

A pasta `referencias/` do projeto, em `Projetos/<PROJETO>/referencias/` (estantes antigas em
`<Área>/<Projeto>/referencias/` ainda são lidas). Também vale uma pasta chamada `refs`, `references`, `inspiração` ou `moodboard` até dois níveis abaixo
do projeto. Fica fora do Git com o projeto.

- **A pasta manda.** Cada referência é um arquivo dela (imagem, vídeo, áudio, PDF, texto, atalho `.webloc`/`.url`),
  em subpastas se o dono quiser; `links.txt` (um link por linha) também vale. Subpasta é a pasta do painel: mover e
  apagar pelo painel mexem no disco. Arquivo renomeado ou movido pelo Finder é reconhecido na varredura pelo tamanho.
- Escondidos na pasta: `.indice.json` (esquema `estante/1`), `.miniaturas/<id>.jpg` e `.lixeira/`.
- Item do índice: `id`, `caminho` (relativo à estante; vazio para link do `links.txt`), `tipo` (`imagem`, `video`,
  `audio`, `pdf`, `texto`, `link`, `outro`), `titulo`, `nota`, `tags`, `link`, `area` (quando caiu na geral vindo de
  uma área sem pasta), `autor`, `site`, `duracao`, `largura`/`altura`, `miniatura`, `origem` (`pasta`, `chat`,
  `links.txt`), `adicionado`, `analisada` (id no acervo, depois da engenharia reversa), `lixeira`.
- Comandos: `ref estante | estantes | varrer | adicionar | editar` (ver `ref --help`).
