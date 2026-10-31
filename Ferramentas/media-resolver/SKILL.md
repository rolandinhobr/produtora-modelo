---
name: media-resolver
description: Obtém trechos (clipes) de filmes ou episódios de séries pelo Media Resolver da produtora (fontes do Stremio + TorBox) e os entrega na pasta de assets do projeto. Use quando pedirem um trecho, clipe, cena ou episódio de filme ou série para um projeto de vídeo, ou mencionarem Stremio, TorBox ou Media Resolver.
---

# Media Resolver: trechos de filmes e episódios

`<mr>` = o diretório real desta skill (`cd "<diretório base da skill>" && pwd -P`), que fica em
`Ferramentas/media-resolver/` da produtora. O comando é `<mr>/media-resolver`. Ele consulta as fontes configuradas do
Stremio, adquire a mídia pelo TorBox quando precisa, guarda o arquivo completo num cache temporário e entrega um clipe
independente na pasta do projeto.

Tudo fica dentro da produtora, fora do Git: configuração em `.ferramentas/media-resolver/config.json` e cache em
`.ferramentas/media-resolver/cache/`. Cada máquina tem a sua configuração.

## Antes de usar

```bash
<mr>/media-resolver status
```

Confira se há fontes habilitadas e se `torbox_key_available` é `true`. Na primeira vez numa máquina, estará vazio:
rode `<mr>/media-resolver setup` em segundo plano e mande a pessoa ao painel local (http://127.0.0.1:17844/) para
conectar as fontes e a chave do TorBox. Se algo falhar, use `doctor`. Autenticação só no painel ou no site oficial:
não peça senhas ou chaves no chat, não imprima o arquivo de configuração e não inclua URLs assinadas em respostas ou
registros. Não use `install-setup-service` nem `install-cleanup`: eles instalam serviços fora da pasta.

## Pedir um trecho

1. Confirme a obra, a temporada, o episódio, o início, o fim e a pasta de destino quando faltar algum. Os tempos se
   referem ao **arquivo da versão adquirida**: confira o conteúdo antes de usar o clipe.
2. Na dúvida sobre a obra, pesquise e confira o ano ou o ID:
   `<mr>/media-resolver search "TÍTULO" --type series` (ou `--type movie`).
3. Para ver as versões encontradas e os motivos da escolha:
   `<mr>/media-resolver resolve "TÍTULO" --season 1 --episode 2`.
4. Peça o trecho para a pasta de **assets do projeto**, fora do cache:

   ```bash
   <mr>/media-resolver get-clip "TÍTULO" --season 1 --episode 2 \
     --start 00:10:00 --end 00:10:25 --project-assets "<pasta de assets do projeto>"
   ```

   O comando devolve JSON com `clip` e `provenance`, em caminhos absolutos. Confira que os dois existem, leia os
   metadados com `ffprobe` e assista ao trecho (episódio, intervalo, áudio e imagem). Informe os caminhos entregues e
   o que não deu para verificar.

O padrão é MOV ProRes 422 HQ, áudio PCM 24 bits/48 kHz, com 2 s de margem antes e depois. Para um MP4 menor,
`--preset h264`. Para fixar uma versão listada por `resolve`, `--candidate-id ID`. Título ambíguo: `--imdb-id tt...`,
confirmado antes. Filme: sem `--season` e `--episode`.

## Cache e limites

- O arquivo completo fica no cache por 14 dias desde o último uso. Como não há serviço de limpeza instalado, rode
  `<mr>/media-resolver cleanup --apply` depois de entregar um clipe (ele só apaga o que venceu). Não mova nem edite
  arquivos dentro do cache.
- Não há comando para exportar o episódio inteiro como entrega. Se pedirem, explique o limite e combine destino e
  formato antes. O arquivo do cache nunca é entrega final.
- O `provenance.json` registra origem, hashes, intervalo e formato: guarde junto do clipe. Não substitua versões
  aprovadas nem apague material do projeto.
- Use só fontes e obras cujo acesso e uso estejam autorizados para o projeto. Ter um addon ou uma assinatura não prova
  direito de uso ou de publicação.
- Não busque nem baixe por outro método em paralelo quando o Media Resolver atende. Não altere fontes, configuração ou
  código para contornar uma falha: relate o erro concreto primeiro.
- A importação no DaVinci Resolve (`import-resolve`) é opcional e exige o nome exato do projeto aberto. Só declare
  importação feita depois de conferir no Resolve.

Se falhar, informe o erro resumido e o que deu para verificar, sem credenciais. Uma aquisição pendente pode ser
retomada repetindo o pedido. Não diga que um clipe está pronto sem conferir os arquivos finais.
