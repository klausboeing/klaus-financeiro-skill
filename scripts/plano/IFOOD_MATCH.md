# Cruzamento iFood x Gmail (linhas genéricas)

Linhas genéricas: cartão `IFD*BR` (ou `IFD*` sem nome de loja) e Pix para `IFOOD.COM AGENCIA DE RESTAURANTES ONLINE S.A.`.
O motor (`motor.py`) aplica, nesta ordem de prioridade:
1. `overrides.json`: ajustes manuais aprovados pelo usuário (chave: transaction_id; fallback: descrição + valor exato + data ±3 dias).
2. `ifood_matches.json`: resultado deste cruzamento (mesma regra de chave).
Quando há loja conhecida, o card mostra `iFood <loja>` no subtítulo da categoria.

`ifood_match.py` não acessa o Gmail. O agente da rotina faz a busca (SÓ LEITURA) e grava o resultado com o script.

## Classificação (feita pelo script a partir de loja + itens)
- farmácia, drogaria, fralda, higiene, remédio -> `Saúde e farmácia`
- mercado, hortifruti, conveniência, padaria, açougue -> `Supermercado e padaria`
- o resto -> `Restaurantes e delivery`

## Texto para colar no prompt da rotina diária (monitor)

```
Cruzamento iFood (depois de atualizar os dados, antes de gerar o card):
1. Rode: python3 scripts/plano/ifood_match.py pendentes
   Sai um JSON com "pendentes" (linhas genéricas do iFood dos últimos 45 dias ainda sem resultado), cada uma com id, data, valor e gmail.query.
2. Se "total" for 0, pule para o passo 5.
3. Para cada pendente, no Gmail do usuário (namespace user-Gmail), SOMENTE LEITURA: use só search_emails e read_email.
   Nunca responda, envie, rotule, arquive, mova ou apague nada.
   - search_emails com a query de gmail.query (from:ifood.com.br numa janela de -3/+2 dias). Se vier vazio, tente gmail.query_valor.
   - Ignore propaganda (news.ifood.com.br, pesquisas, vagas do LinkedIn). Só vale e-mail de pedido/recibo.
   - Abra os candidatos com read_email e aceite se: data do pedido entre 2 dias antes e 1 dia depois da data da linha
     e total do pedido igual ao valor (diferença de até R$ 0,05, ver gmail.valor_aceito). Se houver mais de um, fique com a data mais próxima.
   - Achou: python3 ifood_match.py gravar --id <id> --email-id <id da mensagem> --loja "<nome da loja como aparece no e-mail>" --itens "<resumo curto dos itens, até 120 caracteres>"
     (a categoria sai sozinha; só passe --categoria se a regra errar claramente).
   - Não achou: python3 ifood_match.py sem-email --id <id>
     (linhas com mais de 7 dias não são buscadas de novo; as recentes tentam de novo no dia seguinte).
4. Não copie para o relatório dados pessoais do e-mail (endereço, telefone, nome de quem pediu). Só loja, itens resumidos e categoria.
5. Siga com acompanhar.py / card_orcamento.py como sempre. Se alguma linha mudou de categoria, cite numa linha no resumo: "iFood <loja> R$ X foi para <categoria>".
```

## Comandos úteis
- `python3 ifood_match.py status` mostra o cache inteiro.
- Para corrigir um casamento, rode `gravar` de novo com o mesmo `--id` (sobrescreve).
- Ajuste manual (ex.: usuário diz o que foi): adicionar item em `overrides.json` com id, data, descricao, valor, cat_plano, recebedor, nota.

## Situação em 31/10/2026
Busca só leitura no Gmail (from:ifood.com.br, from:ifood, valores exatos) não achou nenhum e-mail de pedido do iFood entre jun e out/2026.
A conta só tem propaganda (news.ifood.com.br) e um e-mail de boas-vindas de 2024. As 9 linhas genéricas do período ficaram como `sem_email`.
O 18/10 IFD*BR R$ 184,37 está em `overrides.json` (fralda, Saúde e farmácia).
