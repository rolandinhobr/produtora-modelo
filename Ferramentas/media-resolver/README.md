# Media Resolver editorial

Serviço local instalado neste Mac para localizar mídia nas fontes autorizadas do Stremio, adquirir pelo TorBox, compartilhar um buffer entre projetos e entregar apenas o clipe de edição.

**Configuração:** [abrir painel local](http://127.0.0.1:17844/). O serviço já recebeu os 10 addons da conta e verificou a chave TorBox recuperada dessa configuração. As senhas de login não foram gravadas pelo Media Resolver.

## Pedir um clipe

```bash
Ferramentas/media-resolver/media-resolver get-clip "Silo" \
  --season 1 --episode 10 \
  --start 00:42:10 --end 00:42:35 \
  --project-assets "/caminho/do/projeto/assets"
```

Esse é um exemplo de uso; substitua o destino e os tempos pelo pedido editorial real. Os tempos são relativos ao começo do arquivo adquirido. A montagem e a duração podem variar entre releases.

O padrão é **MOV / ProRes 422 HQ / áudio PCM 24 bits a 48 kHz**, com dois segundos de margem antes e depois. `--before`, `--after`, `--fps`, `--audio-track` e `--preset` personalizam a entrega. Presets: `prores`, `dnxhr` (DNxHR HQX) e `h264` (MP4 compacto). A faixa de áudio usa índice a partir de zero. O vídeo é convertido para FPS constante; os metadados de cor da origem são preservados. Não é feita conversão automática de HDR para SDR.

A resposta é JSON, com caminhos absolutos:

```json
{
  "clip": "/projeto/assets/Titulo_S01E10_tempos_identificador/clip.mov",
  "provenance": "/projeto/assets/Titulo_S01E10_tempos_identificador/provenance.json",
  "cache_hit": true,
  "clip_reused": false
}
```

Cada entrega usa uma subpasta própria, publicada somente depois da validação. O serviço não substitui uma entrega existente que tenha sido alterada.

## Interface Python para agentes

O pacote não tem dependências Python externas. Pode ser instalado em um ambiente do projeto com `pip install /caminho/para/media-resolver`, ou carregado a partir da pasta deste código.

```python
from media_resolver import get_clip

resultado = get_clip(
    title="Silo", season=1, episode=10,
    start="00:42:10", end="00:42:35",
    project_assets="/caminho/do/projeto/assets",
    before=2, after=2,
)
```

O destino é obrigatório para evitar colocar arquivos no projeto errado. Use o mesmo arquivo de configuração em todos os agentes para compartilhar o buffer e as travas de concorrência. O painel é de configuração; a execução editorial acontece pela CLI/Python, sem uma API HTTP de execução exposta.

## Busca e escolha da fonte

```bash
~/.local/bin/media-resolver search "Silo" --type series
~/.local/bin/media-resolver resolve "Silo" --season 1 --episode 10
```

`resolve` lista candidatos, identificadores, motivos da pontuação e falhas de fontes, sem mostrar chaves ou links assinados. O ranking prefere 1080p, WEB-DL/BluRay, codecs mais simples para decodificar e disponibilidade confirmada no TorBox. Fontes CAM/TS de câmera são rejeitadas. ProRes/DNxHR e arquivos locais recebem preferência; HDR, AV1 e legendas incorporadas recebem penalidades. As indicações do release são heurísticas; o arquivo adquirido é inspecionado antes do recorte.

Use `--candidate-id` para fixar um candidato de `resolve`. A mesma mídia previamente adquirida tem prioridade na reutilização do cache; para escolher outro release, informe o candidato.

Se houver obras homônimas, tradução de título ou ausência no Cinemeta, o serviço pede um ID em vez de escolher o primeiro resultado. Informe `--imdb-id tt...`; a interface Python usa `media_id="tt..."`. Também é possível cadastrar um apelido em `title_overrides` na configuração privada, como `"silo": "tt14688458"`. O ID é o da obra; o serviço acrescenta temporada e episódio. Para filmes, omita temporada e episódio.

O catálogo Cinemeta é usado para metadados. Somente fontes presentes em `sources`, com `authorized: true`, justificativa `authorization` e `enabled: true`, podem fornecer mídia. `allowed_ids`, quando presente, restringe a fonte a IDs de obras ou episódios específicos. Desabilitar uma fonte também impede reutilizar entradas de cache atribuídas a ela. A autorização cadastrada representa a autorização informada pelo usuário; o serviço não deduz direitos de uso a partir de uma assinatura.

## Stremio e TorBox

O painel usa o vínculo oficial `link.stremio.com` e importa a coleção por `addonCollectionGet`. Não lê cookies, perfis ou armazenamento de navegadores. O token temporário do Stremio é descartado depois da importação; apenas a configuração necessária dos addons é mantida.

São aceitos streams `infoHash`/`fileIdx`, URLs HTTPS de arquivos completos e um catálogo equivalente de arquivos locais. O adaptador MediaFusion reconhece seu endereço de reprodução TorBox e extrai a identidade do torrent, permitindo aquisição pela API. Links de addons que anunciam download pendente não são tratados como episódios prontos.

A aquisição TorBox consulta disponibilidade, reaproveita aquisições da conta, cria uma aquisição quando necessária, espera `download_finished` e `download_present` e pede o link do arquivo selecionado. Não usa o índice Stremio como se fosse o ID de arquivo do TorBox: valida nome/episódio e rejeita pacotes ambíguos. O padrão espera até 15 minutos; se continuar pendente, uma nova chamada reaproveita a aquisição. O serviço não apaga torrents da conta TorBox; o TTL descrito aqui vale para o buffer deste Mac.

As configurações exportadas do Stremio podem ser importadas pelo painel ou por:

```bash
~/.local/bin/media-resolver import-addons /caminho/addons.private.json
~/.local/bin/media-resolver export-config /caminho/diagnostico.json
~/.local/bin/media-resolver export-config /caminho/config.private.json --include-secrets
```

A exportação padrão contém apenas diagnóstico. `--include-secrets` cria uma cópia reutilizável, com permissão 600, que deve permanecer privada. Para usar essa cópia diretamente: `media-resolver --config /caminho/config.private.json ...`. Uma cópia privada contém o buffer configurado e deve ter `cache_root` adaptado em outro Mac.

Para um arquivo fornecido diretamente pela publisher, veja [catalog.example.json](examples/catalog.example.json). Copie para um arquivo privado, ajuste o caminho, a obra e a autorização e habilite `authorized` apenas para sua fonte autorizada. Essa configuração equivalente pode ser usada com `--config`; o arquivo original será copiado para o buffer e preservado.

## Buffer e preservação dos projetos

Na produtora, o buffer fica em `.ferramentas/media-resolver/cache` e a configuração em `.ferramentas/media-resolver/config.json`, dentro da pasta e fora do Git (o atalho `Ferramentas/media-resolver/media-resolver` aponta os dois para lá).

- Os episódios completos são armazenados por SHA-256, com índice SQLite e travas entre processos. Pedidos simultâneos do mesmo episódio compartilham uma aquisição. Downloads com bytes idênticos também compartilham um único objeto após verificação do hash.
- O TTL é de **14 dias desde o último uso**. O início e o fim do recorte renovam o prazo. A limpeza diária remove objetos vencidos na próxima execução; se o Mac estiver desligado, roda quando o agendamento voltar a executar na sessão do usuário.
- A limpeza só atua em objetos e downloads incompletos gerenciados dentro do buffer. Revalida o vencimento após obter a trava, pula objetos em uso e não segue links simbólicos para arquivos de projeto. Arquivos temporários de uma aquisição interrompida também podem ser recolhidos após o TTL.
- Os clipes são arquivos independentes, não links para o buffer. Nenhum clipe final tem expiração automática. O original de um catálogo local também é preservado.
- Arquivos corrompidos no cache não são reutilizados. Downloads incompletos e renderizações inválidas não viram entregas finais. A reserva padrão é 5 GB, com máximo de 100 GB por arquivo e quatro horas de download; esses limites são configuráveis.

```bash
~/.local/bin/media-resolver doctor
~/.local/bin/media-resolver cleanup          # simulação
~/.local/bin/media-resolver cleanup --apply  # apenas objetos gerenciados e vencidos
```

Os arquivos privados têm permissões 600 e os diretórios privados, 700. URLs de addons podem conter credenciais; por isso ficam fora desta entrega. O serviço não adiciona criptografia própria ao arquivo de configuração. Também aceita `TORBOX_API_KEY` pelo ambiente, sem registrá-la na configuração.

## Proveniência e Resolve

Cada `provenance.json` contém: obra/episódio, fonte e autorização cadastrada, referência da aquisição, IDs TorBox quando usados, SHA-256 e tamanho da mídia integral e do clipe, data de aquisição/entrega, intervalo solicitado e efetivo, margens, pontos de entrada/saída dentro do clipe, codec, áudio, FPS e política de retenção. URLs assinadas, credenciais e a senha da conta não são incluídas.

Os clipes podem ser arrastados para o Resolve. Para importação explícita no Media Pool:

```bash
~/.local/bin/media-resolver import-resolve "/projeto/assets/entrega/provenance.json" \
  --project "Nome exato do projeto aberto"
```

O comando exige Resolve aberto com scripting local disponível, confere o nome do projeto e o hash do clipe e importa o arquivo. Não monta a timeline. Nenhum projeto de edição existente foi alterado durante a implantação.

## Instalação, manutenção e testes

Código: esta pasta. Comando: `Ferramentas/media-resolver/media-resolver` (não use `install-setup-service` nem `install-cleanup`: eles instalam serviços fora da pasta).

Os serviços usam uma cópia versionada em Application Support, para funcionar sem acesso automático à pasta Documents. Os LaunchAgents são `local.media-resolver.setup` (painel local) e `local.media-resolver.cleanup` (limpeza diária). Não há porta aberta para a rede externa.

Depois de alterar o código desta entrega, execute os dois comandos a partir dela para instalar uma nova versão. Configurações e versões anteriores são preservadas:

```bash
./bin/media-resolver install-cleanup
./bin/media-resolver install-setup-service
python3 -m unittest discover -s tests -v
```

Para parar os serviços sem apagar arquivos:

```bash
launchctl bootout "gui/$(id -u)/local.media-resolver.setup"
launchctl bootout "gui/$(id -u)/local.media-resolver.cleanup"
```

Separação dos módulos: `sources.py` resolve/rankeia; `torbox.py` adquire; `cache.py` gerencia buffer/TTL; `clipping.py` processa vídeo; `service.py` coordena a entrega; `resolve.py` importa no editor; `setup.py` conecta contas; `cli.py` expõe os comandos e instala os serviços.

Veja [VALIDACAO.md](VALIDACAO.md) para os testes realizados e a entrega de demonstração.

## Referências de protocolo

- [Protocolo oficial de addons Stremio](https://github.com/Stremio/stremio-addon-sdk/blob/master/docs/protocol.md)
- [Objeto stream do Stremio](https://github.com/Stremio/stremio-addon-sdk/blob/master/docs/api/responses/stream.md)
- [Vínculo de conta no Stremio Core](https://github.com/Stremio/stremio-core/blob/master/src/types/api/request.rs)
- [API oficial TorBox](https://www.postman.com/torbox/torbox-api/documentation/b6l9hbv/main-api)
- [Referência oficial TorrentsService](https://github.com/TorBox-App/torbox-sdk-js/blob/main/documentation/services/TorrentsService.md)
