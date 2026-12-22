#!/bin/bash
# Cria a pasta de dados (FINANCEIRO_DIR, padrão ./dados) e copia os exemplos de configuração que ainda não existem.
# Não sobrescreve arquivos existentes e não toca no .env se ele já existir.
set -e
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL="$(dirname "$AQUI")"
export FINANCEIRO_DIR="${FINANCEIRO_DIR:-$PWD/dados}"
P="$FINANCEIRO_DIR/financas-analysis/plano"
mkdir -p "$FINANCEIRO_DIR/financas/data" "$FINANCEIRO_DIR/financas/reports" "$P" \
         "$FINANCEIRO_DIR/financas-analysis/nubank/extratos" "$FINANCEIRO_DIR/financas-analysis/reports" \
         "$FINANCEIRO_DIR/financas-analysis/faturas" "$FINANCEIRO_DIR/saida"
copia() { if [ ! -e "$2" ]; then cp "$1" "$2"; echo "criado: $2"; else echo "já existe: $2"; fi; }
copia "$SKILL/config/metas.example.json" "$P/metas.json"
copia "$SKILL/config/assinaturas.example.json" "$P/assinaturas.json"
copia "$SKILL/config/perfil.example.json" "$SKILL/config/perfil.json"
[ -e "$P/overrides.json" ] || echo '{"itens": []}' > "$P/overrides.json"
[ -e "$P/pagamentos_confirmados.json" ] || echo '{"pagamentos": []}' > "$P/pagamentos_confirmados.json"
[ -e "$P/impostos_empresa_excecoes.json" ] || echo '{"ids": []}' > "$P/impostos_empresa_excecoes.json"
[ -e "$P/vencimentos_mes.json" ] || echo '{}' > "$P/vencimentos_mes.json"
copia "$SKILL/config/pluggy.env.example" "$FINANCEIRO_DIR/financas/.env"
chmod 600 "$FINANCEIRO_DIR/financas/.env"
echo "Pronto. Preencha $FINANCEIRO_DIR/financas/.env e $SKILL/config/perfil.json sem compartilhar o conteúdo do .env."
