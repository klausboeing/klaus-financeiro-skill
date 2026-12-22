#!/bin/bash
# Pipeline somente leitura: extrai dados da Pluggy, carrega no SQLite e gera a análise de 12 meses.
# FINANCEIRO_DIR aponta para a pasta de dados (padrão: ./dados). As credenciais ficam em $FINANCEIRO_DIR/financas/.env
# e nunca são impressas.
set -e
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export FINANCEIRO_DIR="${FINANCEIRO_DIR:-$PWD/dados}"
PIPE="$FINANCEIRO_DIR/financas"
mkdir -p "$PIPE/data" "$PIPE/reports"
cd "$PIPE"
LOG="$PIPE/reports/cron.log"
exec >>"$LOG" 2>&1
echo "=== $(date '+%F %T %Z') start ==="
python3 "$AQUI/pluggy_full_extract.py"
python3 "$AQUI/load_pluggy_extract_to_sqlite.py" --extract-dir "$(ls -dt data/pluggy_full_extract/*/ | head -n 1)" --db data/finance.db
python3 "$AQUI/pluggy_finance_analysis.py" --months 12
python3 "$AQUI/../cards/analise_cartoes.py" || echo "aviso: analise_cartoes.py falhou"
echo "=== $(date '+%F %T %Z') ok ==="
