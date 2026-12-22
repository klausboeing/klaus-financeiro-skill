import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
import collections, motor
g, renda = motor.gastos('2026-07-01', '2026-09-30')
M = ['2026-07', '2026-08', '2026-09']
t = collections.defaultdict(lambda: collections.defaultdict(float))
for x in g: t[x['cat_plano']][x['mes']] += x['valor']
tot = collections.defaultdict(float)
for k in motor.TODAS:
    v = [t[k][m] for m in M]; [tot.__setitem__(m, tot[m] + t[k][m]) for m in M]
    print(f"{k:55s}", ' '.join(f'{x:9.0f}' for x in v), f'| média {sum(v)/3:8.0f}')
print('TOTAL', ' '.join(f'{tot[m]:9.0f}' for m in M), sum(tot.values()) / 3)
ri = collections.defaultdict(float)
for x in renda: ri[(x['categoria'], x['mes'])] += x['valor']
for k, v in sorted(ri.items()): print(k, round(v))
nov = [x for x in g if x['parcela_nova']]
print('parcelas novas jul-set', len(nov), round(sum(x['valor'] for x in nov)))
for x in nov: print('  ', x['data'], x['origem'], x['descricao'][:35], x['valor'], x['parcela'])
