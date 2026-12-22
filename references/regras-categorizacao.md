# Regras de categorização e exceções

O motor (`scripts/plano/motor.py`) junta cartões e contas sem dupla contagem e aplica as regras abaixo. Os documentos usados para reconhecer pessoas ficam em `config/perfil.json` (`documentos_mascarados`), sempre no formato mascarado.

## Categorias do plano

- **Fixos:** Financiamento da casa; Água, luz e gás; Esposa (mesada da casa); Contas fixas (telefone, internet, proteção do carro, tarifas).
- **Comprometido do cartão:** Parcelas antigas (cartão); Assinaturas e serviços fixos (cartão), como contador, telefone e anuidade.
- **Assinaturas:** apps, IA e streaming, com linha própria nos fixos do mês.
- **Dia a dia (flexíveis):** Supermercado e padaria; Restaurantes e delivery; Saúde e farmácia; Carro e transporte; Casa e manutenção; Roupas e beleza; Diversos.
- **Outros:** Juros, multas e IOF; Pagamentos grandes pontuais.

## Regras pessoais e de loja

| Situação | Categoria | Observação |
|---|---|---|
| Pix mensal de cerca de R$ 270 a R$ 280 para o fornecedor de gás | Água, luz e gás | reconhecido pelo fragmento mascarado `fornecedor_gas` do perfil |
| Pix mensal para o cônjuge, por volta do dia 15 | Esposa (mesada da casa) | reconhecido pelo fragmento mascarado `conjuge` do perfil |
| Cobranças `JIM.COM*` | pela loja depois do asterisco | é compra por maquininha InfinitePay, não juros nem tarifa; sem loja identificável vai para Diversos |
| iFood de farmácia (por exemplo `IFD*COMERCIO DE MEDICA`, `IFD*DIMED`) | Saúde e farmácia | |
| iFood de comida | Restaurantes e delivery | |
| Fraldas | Saúde e farmácia | mesmo quando compradas pelo iFood |
| `IFD*BR` genérico ou Pix para o iFood sem nome de loja | conforme o recibo | cruzar, somente leitura, com os e-mails de recibo do iFood (`scripts/plano/IFOOD_MATCH.md`) |
| Postos e combustível | Carro e transporte | |
| Farmácias e drogarias | Saúde e farmácia | |
| Salão, barbearia, estética | Roupas e beleza | |

## Exceções

- **Impostos da empresa** pagos pela conta PJ (DAS, DARF, GPS, tributos): são exceção. Nunca entram no dia a dia, na semana, nos totais por categoria nem no total do plano. Aparecem apenas como linha separada e discreta. A regra é por descrição (`motor.NU_IMPOSTO_EMPRESA_RX`) e pode ser complementada por identificadores em `impostos_empresa_excecoes.json`.
- **Pagamentos de fatura de cartão** nunca contam como gasto, porque as compras já foram contadas no cartão. Isso inclui faturas pagas por Pix ou boleto a partir da conta bancária, como a do Mercado Pago. Se o pagamento foi confirmado por e-mail do emissor mas ainda não aparece na Pluggy, registre em `pagamentos_confirmados.json`.
- **Transferências entre contas próprias** são excluídas: reconhecidas pelo nome do titular (`titular.nomes_regex`), por par de saída e entrada de mesmo valor entre contas acompanhadas, ou pelo CPF do titular se `FINANCEIRO_CPF_TITULAR` estiver definido.
- **Aplicações e resgates** de investimento não são gasto nem renda.
- **Conta PJ por e-mail:** as saídas contam como gastos da casa, exceto pagamento de fatura, transferências próprias e impostos da empresa.

## Competência

Cada compra, inclusive no cartão, conta no mês em que foi feita. Parcelas antigas (parcela 2 em diante) contam no mês da fatura, como valor já comprometido.

## Ajustes manuais

Quando o titular disser o que foi um gasto, registre em `overrides.json` com id, data, descrição, valor, categoria e nota. O ajuste manual tem prioridade sobre as regras e sobre o cruzamento do iFood.

## Regras regionais e pessoais (`config/perfil.json`)

Fornecedores locais (companhias de água e energia, provedores de internet, distribuidoras de gás, proteção veicular, supermercados e farmácias regionais) e rótulos de exibição dos cards ficam na seção `regras_categorizacao` de `config/perfil.json`. Os scripts mesclam automaticamente essas regex e apelidos com os padrões genéricos do código, mantendo o código-fonte 100% portável e livre de dados regionais.
