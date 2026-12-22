"""Placar de pontos do casal (o casal). Só leitura dos dados; grava gamificacao.json.
Regras (rotina semanal):
  semana dentro do teto de restaurantes = 10 pts (a partir de 02/11: teto semanal de R$ 1.000 rateado pelos tetos do mês; antes: teto mensal x 7/30)
  assinatura cancelada (cobrança recorrente sumiu) = 15 pts
  mês sem compra parcelada nova = 30 pts
  mês sem cheque especial = 20 pts
  100 pts = prêmio do casal
  sequência = semanas seguidas dentro do teto semanal de mercado + restaurantes (a partir de 02/11: R$ 501,17 por semana; antes: mensal x 7/30 = R$ 653,33), só essas duas categorias (confirmado pelo usuário em 31/10)
Semanas de segunda a domingo; só semanas fechadas pontuam. Plano começou em 15/10/2026: a 1a semana (15 a 18/10) é parcial e o teto é proporcional aos dias.
Uso: python3 gamificacao.py [--ref AAAA-MM-DD]"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
import argparse, json, os, sys, re, sqlite3, datetime as dt, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor
AQUI = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(caminhos.PLANO, 'gamificacao.json')
INICIO = dt.date(2026, 10, 15)
PTS = dict(semana_restaurante=10, assinatura_cancelada=15, mes_sem_parcelamento=30, mes_sem_cheque_especial=20)
META = 100
REST = 'Restaurantes e delivery'; MERC = 'Supermercado e padaria'
STREAK_CATS = [MERC, REST]   # só mercado + restaurantes (usuário confirmou em 31/10: nenhuma outra categoria)
ASSIN = ('Assinaturas', 'Assinaturas e serviços fixos (cartão)')
ap = argparse.ArgumentParser(); ap.add_argument('--ref'); a = ap.parse_args()
ref = dt.date.fromisoformat(a.ref) if a.ref else dt.date.today()
metas = json.load(open(os.path.join(caminhos.PLANO, 'metas.json'))); tf = metas['tetos_flexiveis']
# 31/10/2026: plano oficial = Agressivo. Semanas a partir de 02/11: cap = teto semanal de R$ 1.000 rateado pelos tetos do mês
# (mercado 1.750 + restaurantes 400 de 4.290 = R$ 501,17). Semanas antes de 02/11 seguem o teto antigo (mensal x 7/30 = R$ 653,33).
VIG_SEM = (metas.get('plano_oficial') or {}).get('semana_vigente_desde', '0000-00-00')
_ant = ((metas.get('plano_oficial') or {}).get('anterior') or {}).get('tetos_flexiveis', tf)
def caps(seg):
    if seg.isoformat() >= VIG_SEM:
        t = motor.tetos_flex_semana(metas, seg); return t[REST], sum(t[c] for c in STREAK_CATS)
    return _ant[REST] * 7 / 30, sum(_ant[c] for c in STREAK_CATS) * 7 / 30
cap_r, cap_s = caps(dt.date.fromisoformat(VIG_SEM) if VIG_SEM > '0000' else dt.date(2026, 11, 2))   # caps vigentes (novo plano)
cap_r_ant, cap_s_ant = caps(dt.date(2026, 10, 26))
g, _ = motor.gastos('2026-04-01', ref.isoformat())
# data do último dado de cartão/conta (para avisos)
c = sqlite3.connect(f'file:{caminhos.DB}?mode=ro', uri=True)
ult = {r[0]: r[1] for r in c.execute('select account_id,max(date) from transactions group by account_id')}
CAIXA_CC = perfil.id_conta_corrente_principal(c)
_CARTOES_G = perfil.cartoes(c)
_PRINCIPAIS = [a for a in perfil.ids_cartao_principal(c) if a in ult] or [a for a, r_ in _CARTOES_G.items() if a in ult and not r_['parado']]
# ---------- semanas
semanas = []; s0 = INICIO
while True:
    seg = s0 - dt.timedelta(days=s0.weekday()); dom = seg + dt.timedelta(days=6)
    ini = max(seg, INICIO); fim = min(dom, ref)
    if ini > ref: break
    dias = (dom - ini).days + 1; fechada = dom < min(ref + dt.timedelta(days=1), dt.date.today())
    tot = collections.defaultdict(float)
    for x in g:
        if ini.isoformat() <= x['data'] <= fim.isoformat(): tot[x['cat_plano']] += x['valor']
    _cr, _cs = caps(seg); cr = _cr * dias / 7; cs = _cs * dias / 7
    vr = round(tot[REST], 2); vs = round(sum(tot[k] for k in STREAK_CATS), 2)
    semanas.append(dict(inicio=ini.isoformat(), fim=dom.isoformat(), dias=dias, fechada=fechada,
                        restaurantes=vr, teto_restaurantes=round(cr, 2), dentro_restaurantes=vr <= cr,
                        mercado_restaurantes=vs, teto_sequencia=round(cs, 2), dentro_sequencia=vs <= cs,
                        pontos=PTS['semana_restaurante'] if fechada and vr <= cr else 0))
    s0 = dom + dt.timedelta(days=1)
seq = 0
for s in reversed([s for s in semanas if s['fechada']]):
    if s['dentro_sequencia']: seq += 1
    else: break
aberta = next((s for s in semanas if not s['fechada']), None)
# ---------- assinaturas que sumiram: cobrança mensal em pelo menos 3 dos 4 meses anteriores e ausente no mês de ref (já passado o dia de cobrança)
def chave(x):
    t = (str(x['recebedor'] or '') + ' ' + str(x['descricao'] or '')).upper()
    if 'GOOGLE ONE' in t or re.search(r'DL\*GOOGLE GOOGLE|^GOOGLE GOOGLE', t) or (('DL*GOOGLE' in t) and 'GOOGLE' == str(x['recebedor'] or '').split()[-1].upper()): return 'Google One'
    w = re.sub(r'[^A-Z ]', ' ', str(x['recebedor'] or x['descricao']).upper()).split()
    return w[0] if w else '?'   # 1a palavra: junta variações do mesmo serviço (FLUKE / FLUKE FLUKE)
mref = f'{ref.year}-{ref.month:02d}'
meses_ant = [motor_m for motor_m in sorted({x['data'][:7] for x in g}) if motor_m < mref][-4:]
hist = collections.defaultdict(dict)
for x in g:
    if x['cat_plano'] in ASSIN and x['valor'] > 0: hist[chave(x)].setdefault(x['data'][:7], x['data'])
ult_cartao = max([ult[a] for a in _PRINCIPAIS] or ['0000-00-00'])
canceladas = []; a_confirmar = []
for k, ms in hist.items():
    n_ant = sum(1 for m in meses_ant if m in ms)
    if n_ant >= 3 and mref not in ms:
        dia = int(sorted(ms.values())[-1][8:10])
        item = dict(assinatura=k, ultima_cobranca=sorted(ms.values())[-1], dia_cobranca=dia)
        if dt.date(ref.year, ref.month, min(dia, 28)) + dt.timedelta(days=3) <= dt.date.fromisoformat(ult_cartao): canceladas.append(item)
        else: a_confirmar.append(item)
# contas que são fixas cobradas no cartão (TIM, anuidade) não são assinaturas canceláveis: ficam fora
canceladas = [x for x in canceladas if not re.search(r'^TIM$|ANUIDADE|CONTABIL', x['assinatura'])]
a_confirmar = [x for x in a_confirmar if not re.search(r'^TIM$|ANUIDADE|CONTABIL', x['assinatura'])]
# exceções: assinaturas que o usuário confirmou que continua pagando; um mês sem cobrança NÃO conta como cancelamento
ASSJ = json.load(open(os.path.join(caminhos.PLANO, 'assinaturas.json')))   # lista de assinaturas (ativas, canceladas, rebaixadas) confirmada pelo usuário
NUNCA_CANCELADA = {x['nome']: x.get('nota', '') for x in ASSJ['ativas'] if x.get('nunca_cancelada')}
excecoes = [dict(x, motivo=NUNCA_CANCELADA[x['assinatura']]) for x in canceladas + a_confirmar if x['assinatura'] in NUNCA_CANCELADA]
canceladas = [x for x in canceladas if x['assinatura'] not in NUNCA_CANCELADA]
a_confirmar = [x for x in a_confirmar if x['assinatura'] not in NUNCA_CANCELADA]
# canceladas confirmadas pelo usuário (assinaturas.json): pontuam quando a renovação passa sem cobrança; nunca viram alerta de "sumiu"
_CANC = ASSJ.get('canceladas', [])
_rx_canc = [re.compile(x['rx']) for x in _CANC]
_txt = lambda x: (str(x['recebedor'] or '') + ' ' + str(x['descricao'] or '')).upper()
canceladas = [x for x in canceladas if not any(r.search(x['assinatura']) for r in _rx_canc)]
a_confirmar = [x for x in a_confirmar if not any(r.search(x['assinatura']) for r in _rx_canc)]
canceladas_confirmadas = []
for x, r in zip(_CANC, _rx_canc):
    ren = dt.date.fromisoformat(x['renovacao'])
    cobrou = [y for y in g if y['data'] > x['cancelada_em'] and r.search(_txt(y)) and y['valor'] > 0]
    item = dict(assinatura=x['nome'], ultima_cobranca=x['ultima_cobranca'], dia_cobranca=ren.day, renovacao=x['renovacao'], cancelada_em=x['cancelada_em'],
                confirmado_pelo_usuario=True, cobrou_depois=bool(cobrou))
    if not cobrou and ren + dt.timedelta(days=3) <= min(ref, dt.date.fromisoformat(ult_cartao)): canceladas.append(item)
    canceladas_confirmadas.append(item)
# ---------- mês: parcelamento novo e cheque especial
novas = [x for x in g if x.get('parcela_nova') and x['data'][:7] == mref]
st = json.load(open(os.path.join(caminhos.PLANO, 'status_atual.json')))
cheque = [dict(conta=x['conta'], saldo=x['saldo']) for x in st.get('contas', []) if (x.get('usado') or 0) > 0 or (x.get('saldo') or 0) < 0]
import calendar
fim_mes = dt.date(ref.year, ref.month, calendar.monthrange(ref.year, ref.month)[1])
mes_fechado = dt.date.today() > fim_mes   # só fecha depois do último dia
conquistas = []
for s in semanas:
    if s['pontos']: conquistas.append(dict(data=s['fim'], tipo='semana_restaurante', pontos=s['pontos'], texto=f"semana {s['inicio'][8:10]}/{s['inicio'][5:7]} dentro do teto de restaurantes", confirmado=True))
for x in canceladas:
    conquistas.append(dict(data=x.get('renovacao', x['ultima_cobranca']), tipo='assinatura_cancelada', pontos=PTS['assinatura_cancelada'], texto='assinatura recorrente saiu da fatura', detalhe=x['assinatura'] + (f" (cancelada em {x['cancelada_em'][8:10]}/{x['cancelada_em'][5:7]}, renovação de {x['renovacao'][8:10]}/{x['renovacao'][5:7]} passou sem cobrança)" if x.get('renovacao') else f" (cobrava todo dia {x['dia_cobranca']:02d}, sem cobrança em {mref})"), confirmado=True))
if not novas:
    conquistas.append(dict(data=ref.isoformat(), tipo='mes_sem_parcelamento', pontos=PTS['mes_sem_parcelamento'], texto=f"{['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro'][ref.month-1]} sem compra parcelada nova", confirmado=mes_fechado,
                           detalhe='dados de cartão: ' + ', '.join(f"{r_['apelido']} até {ult.get(a, '?')}" for a, r_ in _CARTOES_G.items() if not r_['parado']) + '; confirma no fechamento do mês'))
total = sum(x['pontos'] for x in conquistas)
res = dict(
    gerado_em=dt.datetime.now().isoformat(timespec='seconds'), ref=ref.isoformat(), inicio_plano=INICIO.isoformat(),
    regras=dict(pontos=PTS, meta_premio=META, teto_semanal_restaurantes=round(cap_r, 2), teto_semanal_sequencia=round(cap_s, 2), vigente_desde=VIG_SEM,
                teto_semanal_restaurantes_anterior=round(cap_r_ant, 2), teto_semanal_sequencia_anterior=round(cap_s_ant, 2),
                categorias_sequencia=STREAK_CATS,
                notas=['semana = segunda a domingo; só semana fechada pontua; 1a semana (15 a 18/10) parcial com teto proporcional aos dias',
                       'a sequência usa só mercado + restaurantes (confirmado pelo usuário em 31/10)',
                       f'plano Agressivo a partir de {VIG_SEM[8:10]}/{VIG_SEM[5:7]}: cap da sequência R$ {cap_s:.2f} e de restaurantes R$ {cap_r:.2f} por semana; semanas antes disso (até 01/11) seguem R$ {cap_s_ant:.2f} e R$ {cap_r_ant:.2f}'.replace('.', ','),
                       'Google One nunca conta como cancelada: usuário ainda paga; se faltar um mês, provavelmente cobrou em outro lugar ou atrasou',
                       'assinatura cancelada = cobrança em 3 dos 4 meses anteriores e nenhuma no mês, já passado o dia de cobrança',
                       'canceladas confirmadas pelo usuário (assinaturas.json) pontuam quando a data de renovação passa sem cobrança (com 3 dias de folga)']),
    pontos_total=total, faltam_para_premio=max(META - total, 0),
    sequencia_semanas=seq, semana_aberta=aberta, semanas=semanas,
    mes=dict(mes=mref, fechado=mes_fechado, parcelamentos_novos=len(novas), cheque_especial=cheque,
             pontos_cheque_especial=0 if cheque else (PTS['mes_sem_cheque_especial'] if mes_fechado else 0)),
    assinaturas_canceladas=canceladas, assinaturas_a_confirmar=a_confirmar, assinaturas_excecao=excecoes, assinaturas_canceladas_confirmadas=canceladas_confirmadas,
    conquistas=sorted(conquistas, key=lambda x: x['data']),
    ultima_conquista=sorted(conquistas, key=lambda x: x['data'])[-1] if conquistas else None,
    avisos=[f"conta corrente Caixa com lançamentos só até {ult.get(CAIXA_CC, '?')[8:10]}/{ult.get(CAIXA_CC, '?')[5:7]}: Pix dessa conta depois disso ainda não entram nas semanas",
            'cheque especial: conta Caixa ficou em ' + (f"R$ {cheque[0]['saldo']:.2f}".replace('.', ',') if cheque else 'positivo') + f' no fim de {mref}, por isso o mês não ganha os 20 pts' if cheque else 'sem cheque especial no mês'])
json.dump(res, open(OUT, 'w'), ensure_ascii=False, indent=1)
print(json.dumps({k: res[k] for k in ('pontos_total', 'sequencia_semanas', 'assinaturas_canceladas', 'assinaturas_a_confirmar', 'mes', 'ultima_conquista')}, ensure_ascii=False, indent=1))
for s in semanas: print(s)
