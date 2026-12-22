"""Card 'Orçamento do mês' em alta definição (escala 2x).
31/10/2026: virou atalho para card_orcamento.py --hd (o layout e as categorias ficam num script só).
Uso: python3 card_orcamento_hd.py [--ref AAAA-MM-DD] [--out arquivo.png] [--mobile]"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
import os, runpy, sys
if '--hd' not in sys.argv: sys.argv.insert(1, '--hd')
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'card_orcamento.py'), run_name='__main__')
