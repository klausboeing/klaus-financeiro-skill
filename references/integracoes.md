# Integrações

A skill precisa de quatro fontes. Todas são usadas somente para leitura.

## Pluggy (Open Finance)

- Crie uma aplicação no painel da Pluggy e conecte as contas pelo Meu Pluggy.
- Coloque `client_id`, `secreat_id` e `items_id` em `<FINANCEIRO_DIR>/financas/.env`. O arquivo deve ter permissão 600.
- `scripts/pipeline/pluggy_full_extract.py` autentica (POST só para obter a chave de API) e depois só faz consultas GET de itens, contas, transações, faturas, empréstimos e investimentos.
- `load_pluggy_extract_to_sqlite.py` grava tudo no `finance.db` local.
- Os scripts do plano abrem o banco em modo leitura.
- Nunca imprima o conteúdo do `.env`.

## E-mail (Gmail ou outro)

Usado para extratos semanais da conta PJ, extrato mensal da reserva, boletos, faturas em PDF, recibos do iFood e confirmações de pagamento de fatura.

- **Com conector de e-mail (MCP):** use apenas busca e leitura de mensagens e anexos. Nunca responda, envie, rotule, arquive, mova ou apague.
- **Sem conector:** use IMAP em modo somente leitura (`readonly=True` no select, ou `BODY.PEEK`), ou a API do provedor com escopo de leitura.
- Salve anexos em pastas de dados e leia PDFs com `pdftotext -layout`.

## WhatsApp

- Consulta de boletos recebidos: somente leitura.
- Post no grupo familiar: sempre por um envio que dependa de aprovação humana. Mostre antes, no privado, o texto e as imagens, e só envie com o OK explícito do titular no mesmo dia.
- Se o assistente não tiver integração com WhatsApp, entregue o material pronto ao titular para ele mesmo encaminhar.

## Navegador (Regularize PGFN)

- Precisa de um navegador que o assistente consiga controlar, ou de acesso manual do titular.
- Portal oficial: `https://www.regularize.pgfn.gov.br/`, de segunda a sexta, das 7h às 22h (horário de Brasília), fechado em feriados.
- Se aparecer login Gov.br, captcha ou verificação, pare e peça ao titular para entrar.
- Só consulte e emita guias. Não altere débito automático nem cadastros.

## Por assistente

| Assistente | Scripts | Agendamento |
|---|---|---|
| Cursor, Claude Code, Codex | rodam no terminal local | cron, launchd ou agendador do sistema |
| Grok Bot | rodam no computador do assistente | rotinas do próprio Grok Bot |
| ChatGPT | só se o ambiente permitir executar Python e acessar arquivos; senão, use a skill como guia e peça os arquivos exportados | tarefas agendadas do ChatGPT, com limitações de acesso a dados |
