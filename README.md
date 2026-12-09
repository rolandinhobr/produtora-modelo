# Produtora (modelo)

Uma produtora feita com inteligência artificial, organizada em departamentos, cada um com quem faz e quem revisa.
Funciona dentro do Claude Code (app do Claude, aba Code), num Mac com chip Apple. Este repositório é o **modelo**:
traz as regras gerais, as áreas, o onboarding e a caixa de ferramentas, sem nenhum projeto.

## Como começar

1. Clique em **Use this template** → **Create a new repository** (privado) para ter a sua cópia.
2. Clone a sua cópia (GitHub Desktop, "Clone repository", ou `git clone`).
3. No app do Claude, aba Code, comece uma sessão escolhendo a pasta clonada e mande um "oi": na primeira vez o
   onboarding começa sozinho.

O passo a passo completo está no [LEIA-ME.md](LEIA-ME.md).

## Instalação leve

Prefere só a área **Projetos**, sem as outras? Ao abrir a primeira sessão, escreva "instalação leve" em vez de "oi". Depois, é só pedir "adiciona a área <nome>" para trazer as outras, uma a uma. Detalhes em [INSTALACAO-LEVE.md](INSTALACAO-LEVE.md).

## Receber novidades do modelo

Depois de criar a sua cópia, peça `/atualizar-modelo`. Ele busca o que mudou no modelo desde a última vez, mostra só a
documentação geral e as ferramentas, e pergunta item por item o que você quer adotar. O que você personalizou não é
sobrescrito sem o seu sim.

## Para o Claude que acabou de clonar este repositório

Se você clonou numa sessão aberta fora da pasta clonada, a produtora não está carregada aqui: o documento-mãe e as
skills dela só valem em sessões abertas dentro dela. Não rode o onboarding nem o `instalar.sh` desta sessão.
- **No app do Claude** (há a ferramenta `start_session`): abra uma sessão nova com `cwd` = o caminho completo da
  pasta clonada, `use_worktree: false`, e o prompt "Primeira vez da produtora nesta máquina: rode o /onboarding."
- **No terminal**: diga à pessoa para abrir o Claude Code na pasta clonada (`cd` até ela e `claude`) e mandar um "oi".
