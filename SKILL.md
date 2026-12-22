---
name: financeiro
description: Gestão financeira pessoal e familiar somente leitura: monitor diário via Pluggy e extratos por e-mail, cards PNG de orçamento semanal/mensal e fixos, fechamento mensal, varredura de boletos, análise de antecipação de cartões e emissão de guia Regularize PGFN. Use quando o usuário pedir acompanhamento financeiro, cards de gastos, fechamento do mês, boletos a pagar ou planejamento de quitação de cartões.
---

# Financeiro: gestão financeira pessoal e familiar (somente leitura)

Esta skill organiza as finanças da casa: lê dados bancários, classifica gastos, acompanha o plano de orçamento, gera cards em PNG e prepara lembretes de contas. Ela só lê e organiza. Todo texto para o usuário sai em português do Brasil (pt-BR), sem travessões.

## Regras invioláveis

1. **Somente leitura.** Nunca movimente dinheiro, pague contas, faça Pix, agende pagamentos ou altere configurações bancárias, débito automático ou cadastros. A Pluggy é usada só para consulta.
2. **Credenciais.** Nunca leia em voz alta, imprima, copie, envie ou versione o arquivo `.env` nem credenciais, tokens ou chaves da Pluggy. Os scripts leem o `.env` sozinhos.
3. **Privacidade de CPF.** Nunca guarde o CPF do titular e nunca repita os dígitos de CPF de ninguém. Quando precisar citar uma pessoa sem nome, use a forma mascarada `CPF ***.XXX.XXX-**` apenas se o próprio dado já vier mascarado, ou um apelido do `config/perfil.json`.
4. **Colchão é privado.** A reserva (colchão), os investimentos, a pontuação, os desafios e as metas de antecipação são assuntos privados do titular. Não entram em mensagens para grupo familiar.
5. **Aprovação antes de enviar.** Nada vai para grupo de WhatsApp, e-mail ou qualquer outra pessoa sem o OK explícito do titular, dado no mesmo dia. Uma aprovação antiga nunca vale para outro dia. Mostre antes, no privado, o texto e as imagens exatamente como seriam enviados.
6. **Dados atrasados.** Se alguma conta ou cartão estiver com dados atrasados (último lançamento com mais de 3 dias), avise o titular no privado.
7. **Não repetir.** Não mande mensagem só para repetir o que o titular já sabe. No monitor diário, só avise quando houver mudança real, alerta novo ou extrato novo.

## Pré-requisitos e configuração inicial

1. Python 3.10 ou mais novo e as dependências: `pip install -r scripts/requirements.txt` (Pillow, pandas, numpy). Para boletos e extratos em PDF, instale também o `pdftotext` (pacote poppler-utils). A fonte DejaVu Sans é localizada automaticamente; se faltar, defina `FINANCEIRO_FONTE_DIR`.
2. Defina `FINANCEIRO_DIR` como a pasta de dados (padrão: `./dados`).
3. Rode `bash scripts/preparar_dados.sh`. Ele cria a estrutura de pastas e copia os exemplos:
   - `config/pluggy.env.example` vai para `<FINANCEIRO_DIR>/financas/.env`: preencha `client_id`, `secreat_id` e `items_id` da Pluggy sem mostrar o conteúdo.
   - `config/metas.example.json` vai para `<FINANCEIRO_DIR>/financas-analysis/plano/metas.json`: renda, tetos dos fixos, tetos do dia a dia por categoria, teto semanal e metas por mês.
   - `config/assinaturas.example.json` vai para `<FINANCEIRO_DIR>/financas-analysis/plano/assinaturas.json`: assinaturas ativas, canceladas, rebaixadas e compras avulsas.
   - `config/perfil.example.json` vai para `config/perfil.json`: apelidos e grupos das contas (dia a dia ou colchão), cartões e ciclos de fechamento, fragmentos mascarados de CPF usados na categorização, exclusões de boletos, metas de antecipação e dados do Regularize.
4. Atualize os dados: `bash scripts/pipeline/run_pipeline.sh` (extrai da Pluggy, carrega o SQLite e gera os relatórios dos cartões).
5. Extratos de contas que a Pluggy não cobre (por exemplo conta PJ e reservas) chegam por e-mail. Salve os anexos em `<FINANCEIRO_DIR>/financas-analysis/nubank/extratos/` e registre saldos de reserva em `nubank/guardado.json`.

Detalhes de conexão por assistente estão em [references/integracoes.md](references/integracoes.md).

## Os 6 fluxos principais

A especificação completa (horários, entradas, saídas, validações e entrega) está em [references/rotinas.md](references/rotinas.md). Todos os horários são de `America/Sao_Paulo`.

1. **Monitor diário (todo dia, por volta das 08:00).** Roda o pipeline, compara saldos das contas e dívida dos cartões com o snapshot anterior (sempre separados), roda `acompanhar.py --so-novos` para alertas novos do plano, confere no e-mail (somente leitura) o extrato semanal da conta PJ e, no dia 1º, o extrato mensal da reserva. Só avisa o titular se houver mudança real, alerta novo ou extrato novo.
2. **Acompanhamento diário com cards (todo dia, por volta das 09:00).** Atualiza a Pluggy, verifica contas atrasadas, roda `acompanhar.py` e gera os PNGs em alta definição `02_categorias`, `03_fixos` e `04_extrato_variaveis`. Confere se o total do extrato bate com o total do mês no `02_categorias`. Às segundas, calcula a gamificação. Monta uma mensagem curta para o grupo, mostra tudo ao titular no privado e só envia ao grupo com aprovação no mesmo dia.
3. **Fechamento mensal (dia 1º, por volta das 09:00).** Atualiza a Pluggy, roda `acompanhar.py --mes AAAA-MM` do mês encerrado, gera o card simples para o grupo, os 6 cards completos privados, os cards do mês novo e a pontuação mensal. Envia tudo ao titular no privado e pede aprovação para mandar só o card simples ao grupo.
4. **Varredura mensal de boletos (dia 1º, por volta das 08:00).** Procura boletos dos últimos 45 dias no e-mail e no WhatsApp (somente leitura), confere faturas fechadas, aplica exclusões e aliases, ordena por vencimento e entrega cada linha digitável ou Pix copia e cola em uma mensagem separada, só com os dígitos. Salva `boletos_AAAA-MM.csv`.
5. **Antecipação de cartões (dia 15, por volta das 09:00).** Soma o saldo do dia a dia sem colchão e sem investimentos, calcula a folga mantendo o piso mínimo até o próximo salário e recomenda quanto antecipar e em qual cartão, comparando com a meta do mês. Resposta só no privado.
6. **Guia Regularize PGFN (dia 5, por volta das 09:00).** Consulta o portal oficial em horário útil, emite a guia vigente e as atrasadas sem alterar débito automático, para se aparecer login Gov.br ou captcha, e entrega os PDFs com cada código de barras em mensagem separada.

## Comandos principais

```bash
export FINANCEIRO_DIR="$PWD/dados"
bash scripts/pipeline/run_pipeline.sh
cd scripts/plano
python3 acompanhar.py                       # resumo do mês e alertas; grava status_atual.json
python3 acompanhar.py --so-novos            # só imprime se surgiu alerta novo
python3 acompanhar.py --mes 2026-11         # mês específico (fechamento)
python3 card_orcamento_respiro.py --hd --partes "$FINANCEIRO_DIR/saida/card_temas"
python3 card_extrato_variaveis.py --hd
python3 card_fechamento_simples.py --ref 2026-11-30 --hd
python3 card_fechamento.py --ref 2026-11-30 --hd --partes "$FINANCEIRO_DIR/saida/fechamento"
python3 gamificacao.py                      # placar de pontos (privado)
python3 ifood_match.py pendentes            # linhas genéricas do iFood a cruzar com recibos
```

## Categorização

Siga [references/regras-categorizacao.md](references/regras-categorizacao.md). Pontos principais: Pix mensal de gás vai para Água, luz e gás; Pix mensal para o cônjuge é a mesada da casa; `JIM.COM*` é compra por InfinitePay, classificada pela loja; iFood de farmácia e fraldas vão para Saúde e farmácia; impostos da empresa pagos pela conta PJ ficam fora do dia a dia; pagamento de fatura de cartão e transferência entre contas próprias nunca contam como gasto. Ajustes manuais aprovados pelo titular vão em `overrides.json`.

## Visual dos cards

Siga [references/visual-cards.md](references/visual-cards.md): PNG em alta resolução, nunca PDF, imagens separadas por tema e completas, paleta neutra dentro do limite, amarela perto do limite, vermelha quando estourou e verde só para conquistas.

## Perguntas avulsas do dia a dia

Quando o titular fizer uma pergunta solta sobre finanças:

1. Atualize os dados se a última execução do pipeline tiver mais de algumas horas (`bash scripts/pipeline/run_pipeline.sh`).
2. Consulte o `finance.db` somente em modo leitura (`sqlite3 "file:...finance.db?mode=ro"`) ou use `acompanhar.py` e `status_atual.json`.
3. Responda curto, em pt-BR, com os números e a data até onde cada fonte tem dados. Separe sempre saldo das contas, colchão, investimentos e dívida dos cartões.
4. Aplique as regras de categorização e as exceções (impostos da empresa, pagamento de fatura, transferências próprias).
5. Se pedirem um card, gere PNG em alta definição e envie a imagem.
6. Se a resposta for para o grupo familiar, trate como post: mostre antes no privado e espere o OK do mesmo dia.
7. Nunca ofereça pagar, transferir ou alterar nada. No máximo, liste o que está pendente para o titular decidir.

## Regras regionais (`regras_categorizacao`)

Fornecedores locais (água, luz, gás, internet, proteção do carro, mercados e farmácias da região) e rótulos dos cards são configurados na seção `regras_categorizacao` de `config/perfil.json` (veja `config/perfil.example.json`). Nenhum nome regional ou valor real do plano fica no código.
