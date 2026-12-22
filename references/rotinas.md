# Rotinas da skill Financeiro

Todas as rotinas rodam no computador do assistente, nunca no computador pessoal do titular, e usam o fuso `America/Sao_Paulo`. Todas são somente leitura: nada é pago, transferido ou alterado em bancos. Os comandos abaixo assumem `FINANCEIRO_DIR` definido e a configuração feita conforme o SKILL.md.

| Rotina | Quando (cron sugerido) | Entrega |
|---|---|---|
| 1. Monitor de finanças | `0 8 * * *` | privado, só se houver novidade |
| 2. Gastos variáveis e fixos | `0 9 * * *` | revisão privada; grupo só com OK no mesmo dia |
| 3. Fechamento mensal | `0 9 1 * *` | privado; card simples no grupo só com OK no mesmo dia |
| 4. Boletos do mês | `0 8 1 * *` | privado |
| 5. Antecipação do dia 15 | `0 9 15 * *` | privado |
| 6. Guia Regularize PGFN | `0 9 5 * *` | privado |

Se o assistente não tiver cron, use o agendador próprio dele com os mesmos horários.

## 1. Monitor de finanças (diário, por volta das 08:00)

**Objetivo:** perceber mudanças relevantes sem incomodar o titular à toa.

**Passos:**
1. Rode `bash scripts/pipeline/run_pipeline.sh`. Se falhar, avise que a atualização falhou e até quando há dados.
2. Leia saldos das contas, saldos dos cartões, faturas e últimos lançamentos no `finance.db` (modo leitura).
3. Compare com o snapshot anterior (arquivo privado de estado, por exemplo `<FINANCEIRO_DIR>/financas/reports/monitor_snapshot.json`). Mantenha **saldo das contas** e **dívida dos cartões** separados. O colchão e os investimentos aparecem à parte.
4. Rode `cd scripts/plano && python3 acompanhar.py --so-novos`: só mostra alertas novos desde a última execução (categoria acima do teto, parcelamento novo, cheque especial, fatura próxima ou vencida sem pagamento, assinatura acima do esperado ou cancelada que voltou a cobrar).
5. Confira o e-mail, somente leitura, procurando o extrato semanal da conta PJ e, no dia 1º, o extrato mensal da reserva (caixinhas). Se chegou extrato novo, salve os anexos em `financas-analysis/nubank/extratos/` e atualize `nubank/guardado.json`.
6. Faça o cruzamento do iFood descrito em `scripts/plano/IFOOD_MATCH.md`, se houver linhas pendentes.
7. Grave o novo snapshot.

**Quando avisar:** só se houver mudança real de saldo ou dívida, lançamento novo relevante, alerta novo do plano ou extrato novo. Se o saldo mudou sem lançamento correspondente, diga isso e explique quando os lançamentos aparecerem.

**Cuidados:** um saldo de cartão igual a zero vindo da Pluggy enquanto o limite disponível não mudou é falha de dado, não pagamento. Impostos da empresa pagos pela conta PJ aparecem só como linha discreta, fora do dia a dia.

## 2. Gastos variáveis e fixos (diário, por volta das 09:00)

**Objetivo:** preparar o post diário do grupo familiar para revisão privada.

**Passos:**
1. Atualize a Pluggy (`bash scripts/pipeline/run_pipeline.sh`).
2. Verifique atraso de dados: para cada conta e cartão, compare a data do último lançamento com hoje. Mais de 3 dias é atraso e deve ser avisado ao titular no privado.
3. Rode `python3 acompanhar.py`.
4. Gere os PNGs em alta definição:
   - `python3 card_orcamento_respiro.py --hd --partes "$FINANCEIRO_DIR/saida/card_temas"` gera `02_categorias.png` e `03_fixos.png` (e outras partes).
   - `python3 card_extrato_variaveis.py --hd` gera `04_extrato_variaveis.png`.
5. Confira se o total do extrato (`04_extrato_variaveis`) bate com o total do mês mostrado no `02_categorias`. Se não bater, investigue antes de mostrar.
6. **Gamificação só às segundas:** `python3 gamificacao.py`. Semana anterior dentro do teto de restaurantes soma 10 pontos; assinatura cancelada confirmada soma 15. A pontuação é privada e nunca vai ao grupo. Só grave pontos novos se o titular aprovar.
7. Monte a mensagem curta do grupo: 2 ou 3 linhas, com `*negrito*` no estilo WhatsApp, sem alertas assustadores e sem citar gastos individuais. Na linha dos fixos, escreva "só faltam R$ X".
8. Envie ao titular, no privado: o texto proposto e as três imagens na ordem `02_categorias`, `03_fixos`, `04_extrato_variaveis`. Pergunte se pode mandar ao grupo.
9. Só envie ao grupo se o titular aprovar explicitamente **no mesmo dia**. Aprovação de outro dia não vale.

**Modelos de texto:**
- Dia comum: "*Semana de dia a dia:* já foram *R$ X* de R$ Y. Dá uns *R$ Z por dia* até domingo. / Dos fixos de <mês>, só faltam *R$ W*."
- Semana estourada: "*Semana de dia a dia:* já foram *R$ X* de R$ Y, então o teto desta semana já foi usado. / Dos fixos de <mês>, só faltam *R$ W*."
- Segunda-feira: "*Semana nova de dia a dia:* começa com *R$ Y* cheios, uns *R$ Z por dia* até domingo. / A semana passada fechou em *R$ X* de R$ Y. / Dos fixos de <mês>, só faltam *R$ W*."

## 3. Fechamento mensal (dia 1º, por volta das 09:00)

1. Atualize a Pluggy.
2. Rode `python3 acompanhar.py --mes AAAA-MM` para o mês encerrado.
3. Card simples do grupo: `python3 card_fechamento_simples.py --ref AAAA-MM-DD --hd` (último dia do mês). Uma imagem: veredito em uma linha, entrou, saiu e sobrou, barra da meta, um ponto bom, um ponto de atenção e o combinado do mês. Sem nomes de contas, faturas por cartão, categorias ou projeções.
4. Cards completos privados: `python3 card_fechamento.py --ref AAAA-MM-DD --hd --partes "$FINANCEIRO_DIR/saida/fechamento"` gera 6 imagens: resultado, semanas, categorias, dívida dos cartões, patrimônio e colchão, lições.
5. Cards do mês novo: `python3 card_orcamento_respiro.py --hd --partes ...`.
6. Pontuação mensal (`gamificacao.py`): +30 por mês sem parcelamento novo, +20 por mês sem cheque especial. Ao chegar a 100 pontos, registre o prêmio (privado).
7. Envie tudo ao titular no privado e peça aprovação para mandar **só o card simples** ao grupo, no mesmo dia.

## 4. Boletos do mês (dia 1º, por volta das 08:00)

1. Busque no e-mail, somente leitura, mensagens dos últimos 45 dias com boletos, faturas e contas. Leia anexos PDF com `pdftotext -layout`.
2. Consulte, somente leitura, boletos recebidos no WhatsApp.
3. Confira no `finance.db` as faturas de cartão já fechadas e inclua as que o perfil mandar incluir.
4. Aplique a lista de exclusões do `config/perfil.json` (`boletos.exclusoes`): contas em débito automático, itens ignorados e contas pagas por outra via. Junte aliases (`boletos.aliases`) para não duplicar o mesmo boleto com nomes diferentes.
5. Marque como pago o que já aparece debitado no extrato.
6. Ordene por vencimento.
7. Entrega ao titular, no privado:
   - uma lista com emissor, valor e vencimento, ordenada por vencimento;
   - o total do mês;
   - os vencidos ainda em aberto;
   - os PDFs que não foi possível ler;
   - **cada linha digitável ou Pix copia e cola em uma mensagem separada, contendo só os dígitos** (ou só o código Pix), para copiar com toque longo no celular.
8. Salve `boletos_AAAA-MM.csv` com as colunas `vencimento,emissor,descricao,valor,linha_digitavel_ou_pix,como_pagar,fonte,obs`.

## 5. Antecipação do dia 15 (dia 15, por volta das 09:00)

1. Atualize a Pluggy.
2. Some o saldo do dia a dia, **excluindo o colchão e os investimentos** (grupos definidos no perfil).
3. Calcule a folga até o próximo salário, mantendo o piso mínimo de caixa (`antecipacao.piso_minimo_caixa`):
   - saldo do dia a dia
   - menos faturas a vencer
   - menos fixos ainda pendentes
   - menos o que falta do teto semanal do dia a dia
   - menos eventual devolução ao colchão prevista para o mês (`antecipacao.devolucao_colchao_por_mes`)
   - menos o piso mínimo.
4. Recomende qual cartão priorizar: o de maior juros ou, se não houver juros, o de maior peso na dívida.
5. Compare com a meta de antecipação do mês (`antecipacao.metas_por_mes`).
6. Se não houver folga segura acima do piso, recomende pular o mês.
7. Responda só no privado. A skill não faz o pagamento.

## 6. Guia Regularize PGFN (dia 5, por volta das 09:00)

1. Consulte o portal oficial `https://www.regularize.pgfn.gov.br/`. O portal funciona de segunda a sexta, das 7h às 22h (horário de Brasília), e fecha em feriados. Fora desse horário, avise e tente no próximo horário útil.
2. Se aparecer login Gov.br, captcha ou código de verificação, **pare** e peça ao titular para entrar. Nunca tente contornar.
3. Emita a guia (DARF/DAS) da parcela vigente e das atrasadas, se houver. Não altere débito automático nem qualquer configuração.
4. Entregue ao titular, no privado: os PDFs das guias e **cada código de barras em mensagem separada, só com os dígitos**. Se houver débito automático cadastrado, avise, porque a baixa automática pode atrasar.
