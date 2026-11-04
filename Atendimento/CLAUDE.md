# Atendimento

Área da Produtora Rolandinho (documento-mãe: `../CLAUDE.md`). Faz: os e-mails das caixas da produtora, o contato com
clientes e parceiros, a prospecção e o comercial em geral (propostas, orçamentos, follow-ups). Nasceu em 04/11/2026,
a pedido do dono, e abriga a Secretária Robótica e o painel Mesa Comercial.

- **Operador:** `secretaria.md`, regras gerais da casa para quem atende (a Secretária e os agentes dela).
- **Revisor:** `revisor.md`, como esta área revisa.
- **Mesa Comercial (o painel da secretária):** `Secretária Robótica/` é o sistema inteiro: caixas IMAP/SMTP, painel local
  em http://127.0.0.1:17850/ (duplo clique em `Abrir Mesa Comercial.command`), CLI dos agentes, voz, tabelas de preço e
  o servidor MCP de e-mail. O manual completo é o `CLAUDE.md` dessa pasta (persona em `SECRETARIA.md`, equipe em
  `AGENTES.md`, voz em `VOZ.md`). `~/Arquivos/Secretária Robótica` é atalho para esta pasta, para os caminhos antigos
  continuarem valendo. A pasta fica **fora do Git** (e-mails, banco e senhas são de cada máquina).
- **Projetos:** esta pasta guarda só o geral da área. O que é de um projeto ou cliente mora nele, em
  `Projetos/<PROJETO>/<ANO>/<FRENTE>/`: a documentação da área fica em `documentação/Atendimento.md` de cada nível, só
  quando há decisão a registrar. Quando um contato vira trabalho, o produtor (`Projetos/`) abre o projeto; o Atendimento
  segue como a voz com o cliente.
- **Prospecção:** a documentar. Nenhuma regra escrita ainda; ela nasce do uso, pela Lição de Casa.
- **Arquivo:** `_arquivo/` guarda a documentação desta área em projetos encerrados. Não se lê por padrão; só quando o
  o dono pede uma consulta, começando por `_arquivo/ÍNDICE.md`.
- **Rotina de aprovação:** nada sai para fora sem o "ok" do dono naquele item (e-mail, proposta, resposta). Os arquivos
  seguem a Gestão de Arquivos (`Gestão de Arquivos/`). O último passo é sempre a Lição de Casa
  (`Ferramentas/licao-de-casa/`).
