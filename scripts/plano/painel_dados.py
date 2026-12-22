"""Dados do Page 'Painel financeiro' em JSON (só leitura).
Roda card_orcamento.py e card_saude.py em memória, captura os mesmos dados que os cards usam
(sem sobrescrever os PNGs: saídas vão para /tmp) e imprime um JSON único.
Uso: python3 painel_dados.py [--ref AAAA-MM-DD] [--out arquivo.json]"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
import argparse, contextlib, datetime as dt, io, json, os, runpy, sys
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import mobile

def _rodar(script, ref, alvo):
    cap = {}
    orig = getattr(mobile, alvo)
    def fake(*args, **kw): cap['args'] = args; return []
    setattr(mobile, alvo, fake)
    argv = sys.argv
    sys.argv = [script, '--ref', ref, '--mobile', '--out', f'/tmp/painel/{alvo}.png', '--mobile-dir', '/tmp/painel']
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf): runpy.run_path(os.path.join(AQUI, script), run_name='__main__')
    finally:
        sys.argv = argv; setattr(mobile, alvo, orig)
    saida = buf.getvalue(); i = saida.find('{')
    return cap['args'], (json.loads(saida[i:]) if i >= 0 else {})

def _limpo(x):
    if isinstance(x, dict): return {str(k): _limpo(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [_limpo(v) for v in x]
    if isinstance(x, (dt.date, dt.datetime)): return x.isoformat()
    if isinstance(x, float): return round(x, 2)
    if isinstance(x, (str, int, bool)) or x is None: return x
    return str(x)

def dados(ref):
    os.makedirs('/tmp/painel', exist_ok=True)
    (R, _), orc = _rodar('card_orcamento.py', ref, 'orcamento')
    (rf, D, C, G, rod, _), sau = _rodar('card_saude.py', ref, 'saude')
    ler = lambda n: json.load(open(os.path.join(caminhos.PLANO, n)))
    return _limpo(dict(ref=ref, gerado_em=dt.datetime.now().isoformat(timespec='minutes'),
                       orcamento=R, orcamento_resumo=orc, saude=dict(D=D, C=C, G=G, rodape=rod), saude_resumo=sau,
                       metas=ler('metas.json'), gamificacao=ler('gamificacao.json')))

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--ref', default=dt.date.today().isoformat()); ap.add_argument('--out')
    a = ap.parse_args()
    j = json.dumps(dados(a.ref), ensure_ascii=False, indent=1)
    if a.out: open(a.out, 'w').write(j)
    else: print(j)
