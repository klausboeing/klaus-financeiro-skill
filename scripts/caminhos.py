"""Caminhos portáveis da skill Financeiro.

FINANCEIRO_DIR: pasta de trabalho com os dados (padrão: ./dados no diretório atual).
  dados/financas/.env                      credenciais da Pluggy (nunca ler nem imprimir o conteúdo)
  dados/financas/data/finance.db           banco SQLite gerado pelo pipeline
  dados/financas/data/pluggy_full_extract/ extrações brutas da Pluggy
  dados/financas/reports/                  relatórios e log do pipeline
  dados/financas-analysis/plano/           JSONs de estado do plano (metas, assinaturas, status...)
  dados/financas-analysis/nubank/          extratos da conta PJ recebidos por e-mail (CSV/OFX/PDF)
  dados/financas-analysis/reports/         relatórios dos cartões (parcelamentos, projeção)
  dados/financas-analysis/faturas/         PDFs de faturas de cartão (opcional)
  dados/saida/                             cards PNG gerados
FINANCEIRO_CONFIG: pasta com perfil.json (padrão: <skill>/config).
"""
import os

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(SCRIPTS)
DADOS = os.path.abspath(os.environ.get('FINANCEIRO_DIR') or os.path.join(os.getcwd(), 'dados'))
CONFIG = os.path.abspath(os.environ.get('FINANCEIRO_CONFIG') or os.path.join(SKILL, 'config'))

PIPELINE = os.path.join(DADOS, 'financas')
ANALISE = os.path.join(DADOS, 'financas-analysis')
DB = os.path.join(PIPELINE, 'data', 'finance.db')
EXTRATOS_PLUGGY = os.path.join(PIPELINE, 'data', 'pluggy_full_extract')
PLANO = os.path.join(ANALISE, 'plano')
NUBANK = os.path.join(ANALISE, 'nubank')
REPORTS = os.path.join(ANALISE, 'reports')
FATURAS = os.path.join(ANALISE, 'faturas')
SAIDA = os.path.join(DADOS, 'saida')
CARDS_CODE = os.path.join(SCRIPTS, 'cards')
BANK_CODE = os.path.join(SCRIPTS, 'bank')
PREVIEW = os.path.join(SCRIPTS, 'painel', 'preview.py')


def plano(nome):
    return os.path.join(PLANO, nome)


def saida(*partes):
    return os.path.join(SAIDA, *partes)
