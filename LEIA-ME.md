# Produtora (modelo): LEIA-ME

Departamentos: Projetos (porta de entrada), Sala de Roteiro, Ilha de Edição, Ilha de Animação, Ilha de Áudio, Estúdio
de Arte, Gestão de Redes e Gestão de Arquivos, mais as ferramentas da casa. As regras estão no `CLAUDE.md` da raiz (o
documento-mãe) e no de cada área.

Quer só a área Projetos, sem as outras? Veja a [instalação leve](INSTALACAO-LEVE.md).

## Começar numa máquina nova (Mac com chip Apple)

1. Crie a sua cópia pelo botão **Use this template** e clone-a.
2. Abra o app do Claude, aba Code, e comece uma sessão na pasta clonada (aceite confiar nela).
3. Mande qualquer mensagem: o onboarding dá as boas-vindas, pergunta onde a produtora fica, prepara as pastas,
   oferece instalar a caixa de ferramentas e cria na barra lateral uma sessão por área. Para refazer: `/onboarding`.
   A caixa também roda à mão: `Ferramentas/caixa/instalar.sh`.
4. Opcional, conforme o seu uso (são capítulos independentes; ignore os que não servem):
   - **NAS + Drive** (`Gestão de Arquivos/`, `Ferramentas/nas/`): a mídia mora num NAS e sobe para o Drive. Os
     endereços vêm como `<PLACEHOLDER>` para você preencher.
   - **Ponte Mac ↔ PC com GPU**: delega render pesado a um PC. Não vem no Git; vive fora da produtora.
   - **Media Resolver**: `Ferramentas/media-resolver/media-resolver setup`.
5. Para o primeiro projeto, abra uma sessão na pasta `Projetos/` e peça para cadastrar um projeto.

## O que o Git leva e o que não leva

Leva a estrutura, os documentos, as skills (`.claude/skills/`), os gatilhos (`.claude/settings.json`) e as
ferramentas (`Ferramentas/`). Dos projetos, leva só os documentos de decisão (ficha, `documentação/`, `ENTREGA.md`,
`ROTEIRO.md`, pedidos); a mídia e o que a produção gera ficam fora. Nada que seja de uma máquina entra: configurações,
chaves e caches ficam em `.ferramentas/`.

## Atualizações do modelo

`/atualizar-modelo` compara a sua documentação com a do repositório-modelo (o remoto `modelo`, que ele configura na
primeira vez), mostra o que mudou desde a última atualização e adota, item por item, só o que você aceitar. A última
versão adotada fica em `.modelo-versao`.

## Valores a preencher

Procure por `<...>` nos documentos (`<IP-DO-NAS>`, `<SEU-EMAIL>`, `<SEU-USUARIO-GITHUB>`, `<USUARIO>`): são dados pessoais
do autor original, trocados por marcadores. O texto "o dono" quer dizer você.
