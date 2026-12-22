# Especificação visual dos cards

## Formato

- Sempre **PNG**, nunca PDF.
- **Alta resolução**, para o texto continuar nítido quando o titular der zoom no celular. Use `--hd` (escala 2x).
- **Celular em primeiro lugar:** formato retrato, fonte grande, uma coluna.
- **Uma imagem completa por tema.** Nunca mande uma imagem longa única e nunca corte por altura. Cada imagem precisa ter título e terminar em um bloco completo.
- Ordem do post diário: texto, `02_categorias`, `03_fixos`, `04_extrato_variaveis`.

## Paleta

| Situação | Cor |
|---|---|
| Dentro do limite | neutra (azul acinzentado), nunca verde |
| Perto do limite | amarela |
| Acima do limite | vermelha |
| Conquista | verde, usado só para conquistas |

- A dica sobre categoria que estourou aparece em vermelho suave, sem negrito.
- O vermelho forte fica reservado para o saldo e para a barra de progresso.

## Card de gastos variáveis (02_categorias)

- Gráficos de consumo da semana e do mês no topo.
- Uma barra de progresso por categoria, com limite, valor gasto e saldo restante.
- Abaixo de cada categoria, uma linha curta começando pela quantidade de compras, com os maiores gastos e uma dica quando estiver perto do limite.
- No rodapé: barras totais do mês e da semana, e a divisão do gasto entre cartão e conta.

## Card de fixos (03_fixos)

- Fixos agrupados, mostrando um a um só o que está pendente ou estourou.
- Linha de detalhe com o que foi pago (data e valor) e o que falta.
- No texto do grupo, falar só do que falta: "só faltam R$ X".

## Extrato de variáveis (04_extrato_variaveis)

- Estilo extrato bancário: data e hora, descrição, categoria, valor e conta.
- Cada gasto marcado explicitamente como CARTÃO ou CONTA.
- Rodapé com totais separados de cartão e conta.
- O total precisa bater com o total do mês do `02_categorias`.

## Fechamento

- **Grupo:** só o card simples (`card_fechamento_simples.py`): veredito, entrou, saiu, sobrou, barra da meta, um ponto bom, um ponto de atenção e o combinado do mês.
- **Privado:** os 6 cards completos (`card_fechamento.py`) e os cards do mês novo.

## Privacidade: grupo e privado

- O grupo familiar recebe o texto curto e os cards diários, ou o card simples do fechamento, sempre depois do OK do titular no mesmo dia.
- Ficam só no privado: colchão e reserva, investimentos, pontuação e gamificação, desafios, metas de antecipação, fechamento completo e alertas de dados atrasados.
- Nomes de pessoas aparecem, quando necessário, com CPF mascarado.
