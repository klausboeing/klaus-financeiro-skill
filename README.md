# Skill Financeiro

Pacote portável, no padrão aberto Agent Skills, para acompanhar finanças pessoais e familiares somente leitura: monitor diário, cards PNG de orçamento, fechamento mensal, boletos, antecipação de cartões e guia Regularize PGFN.

## Estrutura

```
financeiro/
  SKILL.md                 instruções principais para o assistente
  README.md                este guia
  references/
    rotinas.md             as 6 rotinas, com horários, passos e regras de entrega
    regras-categorizacao.md
    visual-cards.md
    integracoes.md
  scripts/
    preparar_dados.sh      cria a pasta de dados e copia os exemplos
    run_pipeline.sh        atalho para o pipeline
    caminhos.py            caminhos portáveis (FINANCEIRO_DIR)
    perfil.py              leitura de config/perfil.json
    fontes.py              localiza a fonte DejaVu
    requirements.txt
    pipeline/              extração Pluggy, carga SQLite, análise de 12 meses
    cards/                 classificação dos cartões e relatórios
    bank/                  leitura das contas bancárias
    plano/                 motor, acompanhamento, gamificação e cards
    painel/                cálculos do caixa do mês usados pelos cards
  config/
    pluggy.env.example
    metas.example.json
    assinaturas.example.json
    perfil.example.json
```

## Instalação

```bash
pip install -r scripts/requirements.txt
export FINANCEIRO_DIR="$HOME/financeiro-dados"
bash scripts/preparar_dados.sh
```

Depois:
1. Preencha `$FINANCEIRO_DIR/financas/.env` com as credenciais da Pluggy. Não mostre o conteúdo a ninguém.
2. Ajuste `$FINANCEIRO_DIR/financas-analysis/plano/metas.json` e `assinaturas.json` com os seus números.
3. Ajuste `config/perfil.json`: apelidos das contas, quais são do dia a dia e quais são do colchão, cartões e ciclos de fechamento, fragmentos mascarados de CPF do cônjuge e do fornecedor de gás, `regras_categorizacao` (fornecedores locais de água, luz, gás, internet, proteção do carro, mercados e farmácias), exclusões de boletos e metas de antecipação.
4. Rode `bash scripts/pipeline/run_pipeline.sh` e depois os comandos do SKILL.md.

Variáveis opcionais:
- `FINANCEIRO_CONFIG`: outra pasta para o `perfil.json`.
- `FINANCEIRO_PERFIL`: caminho direto do `perfil.json`.
- `FINANCEIRO_CPF_TITULAR`: CPF do titular, usado só para reconhecer transferências entre contas próprias. Nunca é impresso.
- `FINANCEIRO_FONTE_DIR`: pasta da fonte DejaVu Sans, se não for encontrada.

## Como usar em cada assistente

### Cursor
Copie a pasta `financeiro` para `.cursor/skills/financeiro/` no projeto, ou para `~/.cursor/skills/financeiro/`. Peça, por exemplo, "use a skill financeiro para gerar os cards de hoje".

### Claude Code
Copie a pasta para `~/.claude/skills/financeiro/` (uso pessoal) ou `.claude/skills/financeiro/` (projeto). A skill é acionada pelo nome ou automaticamente quando o pedido combina com a descrição.

### Codex
Copie a pasta para `~/.codex/skills/financeiro/` ou para a pasta de skills configurada no seu ambiente. Se a sua versão não carregar skills, peça para ler `SKILL.md` antes de começar.

### ChatGPT (Projects ou Custom GPT)
1. Crie um Project ou um Custom GPT.
2. Cole o conteúdo de `SKILL.md` nas instruções.
3. Anexe `references/`, `config/*.example.json` e, se o ambiente executar código, a pasta `scripts/`.
4. Se o ChatGPT não tiver acesso à Pluggy ou ao seu computador, exporte os dados antes e envie os arquivos, sempre sem o `.env`.

### Grok Bot
Salve a pasta como skill na biblioteca de skills ou peça ao assistente para seguir o `SKILL.md`. As rotinas podem ser agendadas com os horários de `references/rotinas.md`, sempre rodando no computador do assistente.

## Privacidade

- O pacote não contém credenciais, CPFs, extratos nem banco de dados.
- Os dados reais ficam em `FINANCEIRO_DIR`, fora do pacote.
- Não compartilhe `.env`, `finance.db`, extratos, PDFs nem `config/perfil.json` preenchido.

## Limitações conhecidas

- As regras de lojas e estabelecimentos nos scripts refletem o uso original e podem precisar de ajuste para outras famílias.
- O card de caixa e investimentos depende dos extratos da Pluggy e dos dados públicos da CVM.
- Alguns textos de saída dos scripts usam o caractere de menos tipográfico em tabelas; isso não afeta os cálculos.
