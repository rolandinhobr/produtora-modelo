---
name: revisar-remoto
description: Revisão de vídeo para mandar a quem está longe (cliente, equipe), numa página do site da produtora que abre sem login (rolandinho.com.br/revisao/<código>/). Só a revisão simples (notas por timecode com desenho e decisão), sem editor. O vídeo toca direto do Google Drive (área Revisões remotas, aberta por link) e as notas ficam no servidor; cada pessoa deixa as dela, e o Claude as lê depois. Use quando o dono pedir "manda pra revisão", "revisão remota", "link de revisão pro cliente", "artefato de revisão", ou quiser que outra pessoa revise um vídeo.
---

# /revisar-remoto [vídeo] · [ler]

`<remoto>` = o diretório real desta skill (`cd "<diretório base da skill>" && pwd -P`), que fica em
`Ferramentas/revisar-remoto/` da produtora:
- `pagina.html`: o modelo da página (o mesmo jeito do /revisar: desenho sobre o quadro, trecho com início e fim,
  decisão por versão, velocidade de 0,5× a 2× com as teclas < e >). Visual neutro, sem marca de cliente.
- `preparar.py`: corta o vídeo em pedaços (HLS fMP4), ajusta a qualidade para caber no artefato, copia o original
  para o Drive e monta a página.
- `web/publicar_web.py`: gera a página sem login a partir da pasta do preparar.py e sobe para o site; `--ler` baixa
  as notas. `web/notas.php` é o script de notas do servidor (`/revisao/api/notas.php`).
- `ler_notas.py`: transforma as notas (do site ou do artefato) em resumo e stills com o desenho.

Revisão aqui no Mac, com o editor, é o `/revisar`. Este é para quem está longe.

## Mandar uma versão (padrão: página no site, sem login)

**Desde 25/11/2026 a revisão remota é sempre a página no site da produtora** (o dono: "pessoas sem o compartilhamento
direto, só com o link aberto, possam comentar"; "quero agora usar sempre essa solução"). Quem recebe o link abre sem
conta nenhuma, digita o nome uma vez e comenta com caneta, círculo, seta, retângulo, trecho e decisão, como no
artefato. O vídeo toca direto do Drive; as notas ficam num script no servidor da Rolandinho (Servhost).

1. **Vídeo e versão**: o arquivo pronto (h264/aac, de preferência a cópia de revisão em 720p/1080p, que toca leve) e
   o rótulo (`v01`, `v02`...). O preparo é um encode: com a Ponte configurada, rode `pc onde encode --entrada <vídeo>`.
2. **Prepare**: `python3 <remoto>/preparar.py <vídeo> --saida <pasta> --versao vNN --titulo "<PROJETO> · <peça>"
   --subtitulo "<cliente · formato · duração>" --aviso "<o que mudou desde a última versão>"`.
   - `<pasta>`: na produtora, `Projetos/<PROJETO>/<ANO>/<FRENTE>/EDIÇÃO/<ENTREGA>/revisao-remota/`; fora dela,
     `~/EDIT_WORK/<SLUG>/revisao-remota/`. Sempre a mesma pasta para todas as versões da peça.
   - Ele também faz a **cópia leve** `<pasta>/web/video_vNN.mp4` (720p), que o publicar_web.py sobe para o nosso
     servidor e a página toca primeiro. O Drive fica de reserva: tocado pela API ele trava no meio, porque o Google
     passa a responder 403 "automated queries" (medido em 28/11/2026, na revisão do EL CAPITAN). Se a fonte falhar, o
     player volta sozinho ao mesmo ponto.
   - Ele copia o vídeo para a **área do Drive das revisões remotas**: `Meu Drive/Revisões remotas/<título>/` no
     <SUA-CONTA-FLOW>. A pasta `Revisões remotas` fica compartilhada como "qualquer pessoa com o link" (Leitor),
     e todo arquivo dentro herda (aberta em 25/11/2026). A página toca o vídeo pela API do Drive
     (`googleapis.com/drive/v3/files/<id>?alt=media&key=...`): o link de download comum o Google bloqueia em outro
     site. A chave é de navegador, só Drive API e só `https://rolandinho.com.br/*`, do projeto `sala-magica-publicador`
     (conta do Google Cloud que é dona dele, a u/0 do Chrome), guardada no Chaveiro (`revisao-remota-drive-key`).
     Confira: `curl -s -o /dev/null -w "%{http_code}" -r 0-1023 -H "Referer: https://rolandinho.com.br/" "https://www.googleapis.com/drive/v3/files/<id>?alt=media&key=<chave>"`
     dá 206. Se der 403/404, o arquivo não está aberto: abra você mesmo, pelo Chrome na <SUA-CONTA-FLOW> (`authuser=5`; se pedir login, 1Password + "Sim" no iPhone):
     Compartilhar > "Qualquer pessoa com o link" > Leitor.
3. **Publique no site**: `python3 <remoto>/web/publicar_web.py <pasta> --slug <nome-curto>`. Sobe a página e o
   script de notas por FTP numa sessão só (senha no Chaveiro, item `rolandinho-ftp`; o firewall da Servhost bloqueia
   rajadas) e imprime o link `https://rolandinho.com.br/revisao/<código>/`. O código fica em `<pasta>/web/codigo.txt`:
   versão nova da peça (preparar de novo com o novo `--versao`, publicar de novo) mantém o mesmo link e as notas.
   Guarde o link no `ENTREGA.md`.
4. **Confira** abrindo o link numa janela sem login: o vídeo toca e o quadro de notas carrega.
5. **Entregue o link** ao dono. Ele manda para quem quiser; não precisa compartilhar mais nada.

**O artefato do claude.ai** (publicação com o Artifact tool, banco `rev`) continua possível só quando o dono pedir:
nele, quem é de fora só grava sendo Editor convidado pelo e-mail.

## Ler as notas (`/revisar-remoto ler`)

1. `python3 <remoto>/web/publicar_web.py <pasta> --ler` grava `<pasta>/notas_bruto/web.json` (todas as pessoas) e
   `nomes_web.json`.
2. `<remoto>/../caixa/py <remoto>/ler_notas.py <pasta>/notas_bruto/web.json --versao vNN --saida <pasta>
   --video <original> --nomes <pasta>/notas_bruto/nomes_web.json` escreve `notas_vNN.md` e os stills com o desenho
   por cima.
3. Olhe os stills com desenho. Notas coladas na conversa entram na mesma lista.
4. Traduza cada nota numa mudança concreta (timecode, o quê, como) e execute, como no `/revisar`. A decisão manda:
   Aprovado leva à rotina de aprovação da área (e, no fim, à Lição de Casa).

## Regras

- As notas são das pessoas: nunca apague nem reescreva documentos da coleção `rev`.
- Não publique material de cliente para fora sem o dono pedir. A página do site é aberta para quem tem o link (o
  código é aleatório e a página não entra em busca); ela só se cria quando ele pede a revisão remota.
- As notas do servidor ficam em `/home/rolan/revisao-dados/<código>.json` (fora do site). Nunca apague.
