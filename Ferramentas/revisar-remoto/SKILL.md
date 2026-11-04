---
name: revisar-remoto
description: Revisão de vídeo para mandar a quem está longe (cliente, equipe) como artefato do claude.ai. Só a revisão simples (notas por timecode com desenho e decisão), sem editor. O vídeo vai em pedaços publicados junto com a página e a cópia em qualidade cheia vai para o Google Drive; cada pessoa deixa as notas dela, e o Claude as lê depois. Use quando o dono pedir "manda pra revisão", "revisão remota", "link de revisão pro cliente", "artefato de revisão", ou quiser que outra pessoa revise um vídeo.
---

# /revisar-remoto [vídeo] · [ler]

`<remoto>` = o diretório real desta skill (`cd "<diretório base da skill>" && pwd -P`), que fica em
`Ferramentas/revisar-remoto/` da produtora:
- `pagina.html`: o modelo da página (o mesmo jeito do /revisar: desenho sobre o quadro, trecho com início e fim,
  decisão por versão, velocidade de 0,5× a 2× com as teclas < e >). Visual neutro, sem marca de cliente.
- `preparar.py`: corta o vídeo em pedaços (HLS fMP4), ajusta a qualidade para caber no artefato, copia o original
  para o Drive e monta a página.
- `ler_notas.py`: transforma as notas gravadas no artefato em resumo e stills com o desenho.

Revisão aqui no Mac, com o editor, é o `/revisar`. Este é para quem está longe.

## Mandar uma versão

1. **Vídeo e versão**: o arquivo pronto (h264/aac de preferência) e o rótulo (`v01`, `v02`...). O cortador é um
   encode: com a Ponte configurada, rode `pc onde encode --entrada <vídeo>` e siga.
2. **Prepare**: `python3 <remoto>/preparar.py <vídeo> --saida <pasta> --versao vNN --titulo "<PROJETO> · <peça>"
   --subtitulo "<cliente · formato · duração>" --aviso "<o que mudou desde a última versão>"`.
   - `<pasta>`: na produtora, `Projetos/<PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA>/revisao-remota/`; fora dela,
     `~/EDIT_WORK/<SLUG>/revisao-remota/`. É sempre a mesma pasta para todas as versões da peça.
   - O JSON que ele imprime traz os arquivos a publicar, o tamanho, a qualidade e o link do Drive.
   - O link do Drive abre para quem já tem acesso à pasta `Revisões remotas`. Para o cliente, o dono compartilha a
     pasta ou o arquivo no Drive (não mexa no compartilhamento do Drive sem ele pedir).
3. **Publique** com o Artifact tool:
   - Primeira versão: `file_path` = `<pasta>/index.html`, `root` = `<pasta>`, `files` = a lista `arquivos` do JSON,
     `icon` = `"video"`, uma `description` de uma frase e
     `capabilities` = `{"db": {"rules": [{"path": "rev", "read": "view", "write": "owner"},
     {"path": "rev/{self}", "write": "interact"}]}, "user": {"scopes": ["profile"]}}`.
     (Cada pessoa lê as notas de todos e só escreve as próprias.)
   - Uma chamada leva até 255 arquivos e 64 MB: acima disso, publique em partes no mesmo `url` (cada publicação
     acrescenta arquivos).
   - **Versão nova**: mesmo `url`, sem `capabilities` (fica o que está guardado), com os arquivos da versão nova.
     Cada versão do artefato guarda no máximo 511 arquivos e 256 MB: mantenha só a versão atual e a anterior,
     tirando as mais velhas com `null` em `files` (as notas antigas continuam guardadas, só o vídeo sai).
   - Guarde o `url` no `ENTREGA.md` da entrega (na produtora) ou ao lado da pasta.
4. **Confira** uma vez: `ArtifactData` `list` da coleção `rev` (vazia é o normal numa versão nova). Abra o link e veja
   se o vídeo toca.
5. **Entregue o link** ao dono, já com o jeito de compartilhar. O artefato nasce privado, e quase todo revisor é de
   fora da conta (as duas contas do dono são organizações separadas). Pelas regras do claude.ai, quem é de fora só
   grava notas se for **convidado pelo e-mail como Editor** e se o artefato **não tiver link público**. Com "qualquer
   pessoa com o link" ligado, todo mundo de fora vira leitor, até o Editor. Colaborador só basta para membros da mesma
   organização. Como o Editor também pode publicar versões da página, o dono decide se dá esse acesso a cliente.
   Quem fica como leitor (link público, Leitor, Comentador, sem conta) escreve as notas do mesmo jeito: elas ficam
   guardadas no navegador da pessoa, e ela as manda pelo botão "Copiar minhas notas". Se depois ganhar acesso de
   Editor, a página oferece mandar o que ficou guardado.

## Ler as notas (`/revisar-remoto ler`)

1. `ArtifactData` `list` da coleção `rev` no `url` da peça, com `out_dir` = `<pasta>/notas_bruto`: sai um
   `<id>.json` por pessoa em `<pasta>/notas_bruto/rev/`.
2. Nomes: `ArtifactData` `profiles` com esses ids; grave `{id: nome}` em `<pasta>/notas_bruto/nomes.json`.
3. `<remoto>/../caixa/py <remoto>/ler_notas.py <pasta>/notas_bruto/rev --versao vNN --saida <pasta> --video <original>
   --nomes <pasta>/notas_bruto/nomes.json` escreve `notas_vNN.md` e os stills com o desenho por cima. O `caixa/py`
   usa o Python da pasta, com o Pillow que o desenho precisa.
4. Olhe os stills com desenho. Notas que chegaram coladas na conversa (o texto do "Copiar minhas notas": tempo,
   quadro e texto de cada uma, mais a decisão) entram na mesma lista. O desenho delas não vem junto, só o aviso
   "[com desenho no quadro]".
5. Traduza cada nota numa mudança concreta (timecode, o quê, como) e confirme a lista antes de executar, como no
   `/revisar`. A decisão manda: Aprovado leva à rotina de aprovação da área (e, no fim, à Lição de Casa).

## Regras

- As notas são das pessoas: nunca apague nem reescreva documentos da coleção `rev`.
- Não publique material de cliente para fora sem o dono pedir: o artefato é privado até ele compartilhar.
