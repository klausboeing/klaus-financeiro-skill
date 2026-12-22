"""PROTÓTIPO "respiro" de card_orcamento.py (mesmos dados): mais espaço entre blocos, número em destaque por bloco, cor só para avisar.
Gera card PNG detalhado: por categoria flexível, limite/gasto/saldo do mês e da semana.
Uso: python3 card_orcamento.py [--ref AAAA-MM-DD] [--out arquivo.png] [--hd]
31/10/2026 (22h): Assinaturas (apps e IA) virou linha dos fixos; Pix, Outros e Compras online viraram Diversos;
parcelas antigas do cartão ganharam bloco próprio (Parcelas do cartão) entre o dia a dia e os fixos.
--hd desenha em escala 2x (mesmo layout, texto mais nítido); card_orcamento_hd.py chama este script com --hd."""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil, fontes  # noqa: E402
import argparse, json, calendar, datetime as dt, os, sys, collections
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor
ap = argparse.ArgumentParser(); ap.add_argument('--ref'); ap.add_argument('--out', default=caminhos.saida('card_orcamento.png'))
ap.add_argument('--mobile', action='store_true', help='também gera a versão celular (1080 px, uma imagem por seção)')
ap.add_argument('--mobile-dir', default=caminhos.saida('cards_mobile'))
ap.add_argument('--hd', action='store_true', help='desenha em escala 2x (alta definição)')
ap.add_argument('--partes', metavar='PASTA', help='também salva uma imagem por tema nesta pasta (01_semana_e_mes.png, 02_categorias.png, ...)')
a = ap.parse_args()
ref = dt.date.fromisoformat(a.ref) if a.ref else dt.date.today()
metas = json.load(open(caminhos.plano('metas.json')))
NOMES = {'Supermercado e padaria':'Supermercado','Restaurantes e delivery':'Restaurantes e delivery','Pix para outras pessoas':'Pix outras pessoas',
 'Saúde e farmácia':'Saúde e farmácia','Carro e transporte':'Carro e transporte','Outros (serviços, pet, educação, impostos)':'Outros',
 'Compras online':'Compras online','Assinaturas':'Assinaturas (apps e IA)','Casa, roupas e beleza':'Casa, roupas e beleza','Casa e manutenção':'Casa e manutenção','Roupas e beleza':'Roupas e beleza','Diversos':'Diversos'}
ini_m = ref.replace(day=1); dim = calendar.monthrange(ref.year, ref.month)[1]
# verde só para conquistas (31/10/2026): semana ou mês já fechado dentro do teto, conta paga, parcela que acaba
VERDE, VERDE_L = '#22c55e', '#86efac'; MES_FECHADO = ref.day >= dim
ini_s = motor.semana_do_card(ref)   # segunda-feira real da semana de ref (02/12/2026: 30/11), pode ser do mês anterior
# 02/12/2026: semana em andamento = segunda a domingo da semana de ref, recortada ao mês (só os dias do mês contam no gasto e no teto):
# ref 02/12 -> semana 30/11 a 06/12, conta 01/12 a 06/12 (6 dias, teto 6/7). Antes o card pulava para a semana seguinte (07/12 a 13/12).
fim_s = min(ini_s + dt.timedelta(days=6), dt.date(ref.year, ref.month, dim))   # fim exibido: domingo ou último dia do mês
ini_w = max(ini_s, ini_m); ND_W = (fim_s - ini_w).days + 1                     # janela que conta no mês e nº de dias dela
# 31/10/2026: semana de segunda a domingo, nunca começando no mês anterior (ref 01/11 -> 02/11 a 08/11);
# plano oficial = Agressivo a partir de 02/11 (R$ 1.000 rateados pelos tetos do mês); semana de 26/10 a 01/11 ainda no teto antigo
tetos = motor.tetos_flex_mes(metas, f'{ref.year}-{ref.month:02d}')
TETO_SEM = {k_: v_ * ND_W / 7 for k_, v_ in motor.tetos_flex_semana(metas, ini_s, dim).items()}; REGIME_SEM = motor.regime_semana(metas, ini_s)
g, _ = motor.gastos(min(ini_m, ini_s).isoformat(), ref.isoformat())
gm = collections.defaultdict(float); gs = collections.defaultdict(float)
fonte = collections.defaultdict(float)
pay = collections.defaultdict(lambda: collections.defaultdict(float)); ncomp = collections.defaultdict(int)
import re
def curto(n):
    n = re.sub(r'\(.*?\)', '', str(n)).upper()
    n = re.sub(r'^(DL|IFD|MP|EC|PG|DM|B91)\*', '', n)
    n = re.sub(r'[&*.,/-]', ' ', n)
    n = re.sub(r'\b(LTDA|S ?A|CIA|ME|EIRELI|INC|COM|DO BRASIL|DE|DA|DO|E|BR|SUPERMERCADOS?|SUPERMECADOS|COMERCIO|ALIMENTOS|INSTITUICAO|PAGAMENTO|PAGAMENTOS|TECNOLOGIA|AGENCIA|RESTAURANTES|ONLINE|LT|PARTIC)\b', ' ', n)
    w = [p for p in n.split() if len(p) > 1 or p.isdigit()]
    if not w: return 'Outros'
    t = ' '.join(w[:2]).title()
    t = {'Ifood Com':'iFood','Ifood':'iFood','Chatgpt Via':'ChatGPT','Chatgpt Openai':'ChatGPT','Chatgpt':'ChatGPT','Grok Xai':'Grok/xAI','Google Grok':'Grok (Google)',
         'Github':'GitHub','Mercado Pago':'Mercado Pago','Mercado Livre':'Mercado Livre','Shpp Brasil':'Shopee','Runway Pro':'Runway','Simple Premium':'Simple','Suno':'Suno',
         'Uber':'Uber', **perfil.apelidos_lojas()}.get(t, t)
    return t[:22]
for x in g:
    k = x['cat_plano']
    if k not in tetos: continue
    if ini_m.isoformat() <= x['data'] <= ref.isoformat():
        gm[k] += x['valor']
        fonte['cartao' if x['origem'].startswith('Cartão') else 'conta'] += x['valor']
        if x['valor'] >= 1:
            ncomp[k] += 1
            pix_pessoa = 'Pix' in x['origem'] and re.match(r'CPF|\d{2}\.\d{3}\.\d{3} ', str(x['recebedor']).upper())
            pay[k]['Pix pessoa' if (k == 'Pix para outras pessoas' or pix_pessoa) else (str(x['recebedor'])[:22] if (x.get('ajuste') or 'Nu Empresas' in x['origem']) and x.get('recebedor') else curto(x['recebedor']))] += x['valor']
    if ini_w.isoformat() <= x['data'] <= ref.isoformat(): gs[k] += x['valor']
cats = sorted(tetos, key=lambda k: -tetos[k])
# ---- dia a dia por semana dentro do mês (31/10/2026): semanas de segunda a domingo recortadas ao mês,
# para a soma das barras bater com o gasto do mês; teto da semana = regime da segunda-feira (motor.tetos_flex_semana) x dias no mês/7
fim_m = dt.date(ref.year, ref.month, dim); SEMS = []
_seg = ini_m - dt.timedelta(days=ini_m.weekday())
while _seg <= fim_m:
    _a, _b = max(_seg, ini_m), min(_seg + dt.timedelta(days=6), fim_m); _nd = (_b - _a).days + 1
    _ts = motor.tetos_flex_semana(metas, _seg, dim)
    _tt = sum(v for k_, v in _ts.items() if k_ in tetos) * _nd / 7
    _gv = sum(x['valor'] for x in g if x['cat_plano'] in tetos and _a.isoformat() <= x['data'] <= min(_b, ref).isoformat())
    SEMS.append(dict(seg=_seg, ini=_a, fim=_b, dias=_nd, teto=round(_tt, 2), gasto=round(_gv, 2), futura=_a > ref, atual=(_seg == ini_s)))
    _seg += dt.timedelta(days=7)
def brl(v): s = f"{abs(round(v)):,.0f}".replace(',', '.'); return ("−" if round(v) < 0 else "") + s
MES = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
# fixos do mês (pelo campo mes do motor: cartão conta no mês da fatura)
mref = f'{ref.year}-{ref.month:02d}'; plano_m = metas['meses'].get(mref, {})
gf, renda_l = motor.gastos((ini_m - dt.timedelta(days=60)).isoformat(), (dt.date(ref.year, ref.month, dim) + dt.timedelta(days=45)).isoformat())
pf = collections.defaultdict(float)
for x in gf:
    if x['mes'] == mref: pf[x['cat_plano']] += x['valor']
CHAVE_FIX = motor.CHAVE_CONTAS_FIXAS
NOMES_FIX = {'Esposa (mesada da casa)': 'Mesada da casa', CHAVE_FIX: perfil.rotulo('rotulo_contas_fixas_longo', 'Contas fixas (internet, telefone, proteção do carro, tarifas)')}
FIX = [(k, NOMES_FIX.get(k, k), v) for k, v in motor.tetos_fix_mes(metas, f'{ref.year}-{ref.month:02d}').items()]
if 'Assinaturas e serviços fixos (cartão)' in motor.CARTAO_COMPROMETIDO:
    FIX.append(('Assinaturas e serviços fixos (cartão)', 'Assinaturas fixas (contador, TIM, anuidade)', plano_m.get('assinaturas_cartao', 0)))
# 31/10/2026 (22h): assinaturas de apps e IA saíram do dia a dia e viraram linha própria dos fixos
ASSJ = json.load(open(caminhos.plano('assinaturas.json')))
ASS_PREV = plano_m.get('assinaturas_digitais', (metas.get('assinaturas_digitais') or {}).get('previsto_mes', round(sum(s_['esperado'] for s_ in ASSJ['ativas']), 2)))
FIX.append(('Assinaturas', 'Assinaturas (apps e IA)', ASS_PREV))
if pf['Juros, multas e IOF'] > 0.5: FIX.append(('Juros, multas e IOF', 'Juros, multas e IOF', 0))
FIX = [(k, n, prev, round(pf[k], 2)) for k, n, prev in FIX]
# parcelas antigas do cartão: bloco próprio (não entram na tabela de fixos, mas contam nas saídas)
PK = 'Parcelas antigas (cartão)'
PPv = plano_m.get('parcelas_antigas', pf[PK]); PPg = round(pf[PK], 2)
# contas conhecidas de cada fixo: quando todas do mês já apareceram, a linha está paga (sobra de teto não é conta pendente)
CONTAS_FIXAS = {
    'Financiamento da casa': {'prestação': r'PRESTACAO HAB|PRESTAÇÃO HABITACIONAL'},
    'Água, luz e gás': {'água': perfil.juntar_rx(r'AGUAS E SANEAMENTO', 'agua_regex'), 'luz': perfil.juntar_rx(r'ENERGIA ELETRICA|COMPANHIA DE ENERGIA', 'luz_regex'), 'gás': perfil.juntar_rx(r'G[ÁA]S \(PIX\)|\bGAS LTDA', 'gas_regex')},
    'Esposa (mesada da casa)': {'mesada': r'^ESPOSA'},
    CHAVE_FIX: {perfil.rotulo('rotulo_protecao_carro', 'proteção do carro'): perfil.juntar_rx(r'PROTECAO VEICULAR', 'protecao_carro_regex'), 'internet': perfil.juntar_rx(r'INTERNET', 'internet_telefone_regex'), 'telefone': r'TIM S A', 'tarifa': r'CESTA'},
    'Assinaturas e serviços fixos (cartão)': {'contador': r'CONTABILIX', 'TIM': r'^TIM$|TIM\*', 'anuidade': r'ANUIDADE'},
}
ASS_CURTO = {'ChatGPT (Google Play)': 'ChatGPT', 'ChatGPT (OpenAI direto)': 'OpenAI', 'Grok (xAI)': 'Grok/X Premium', 'Oracle Cloud': 'Oracle',
             'Runway Pro': 'Runway', 'Simple Premium': 'Simple'}
ASS_LISTA = [(ASS_CURTO.get(s_['nome'], s_['nome']), s_['rx'], s_.get('esperado', s_.get('valor', 0)), 'canc' if 'cancelada_em' in s_ else 'ativa')
             for s_ in ASSJ['ativas'] + ASSJ.get('canceladas', [])]
CONTAS_FIXAS['Assinaturas'] = {n: rx for n, rx, v, t in ASS_LISTA if t == 'ativa' and v >= 20}   # as maiores: ChatGPT, Grok, Suno, Google One, Oracle
def nome_ass(x):
    txt = f"{x.get('recebedor') or ''} | {x.get('descricao') or ''}".upper()
    for n, rx, v, t in ASS_LISTA:
        if re.search(rx, txt): return n + (' (cancelada)' if t == 'canc' else '')
    return curto(x.get('recebedor') or x.get('descricao'))
contas_ok = collections.defaultdict(set)
for x in gf:
    if x['mes'] == mref and x['cat_plano'] in CONTAS_FIXAS and x['valor'] >= 1:
        txt = f"{x.get('recebedor') or ''} | {x.get('descricao') or ''}".upper()
        for nome, rx in CONTAS_FIXAS[x['cat_plano']].items():
            if re.search(rx, str(x.get('recebedor') or '').upper()) or re.search(rx, txt): contas_ok[x['cat_plano']].add(nome)
QUITADO = {k for k, cs in CONTAS_FIXAS.items() if set(cs) <= contas_ok[k]}
CURTO_FIX = perfil.nomes_curtos_fixos()
def nome_fix(x):
    for campo in (x.get('recebedor'), x.get('descricao')):
        u = str(campo or '').upper()
        for rx, nm in CURTO_FIX:
            if re.search(rx, u): return nm
    return curto(x.get('recebedor') or x.get('descricao'))
CONTA_PAL = {'Financiamento da casa': ('prestação', 'prestações'), 'Assinaturas': ('cobrança', 'cobranças'), 'Esposa (mesada da casa)': ('Pix', 'Pix'),
             'Parcelas antigas (cartão)': ('parcela', 'parcelas'), 'Juros, multas e IOF': ('cobrança', 'cobranças')}
def sub_fixo(k):
    """(texto cinza, faltando) do fixo k no mês: contagem primeiro, depois itens com nome curto, valor e data."""
    xs = [x for x in gf if x['mes'] == mref and x['cat_plano'] == k and abs(x['valor']) >= 0.5]
    pos = sorted([x for x in xs if x['valor'] > 0], key=lambda x: -x['valor']); neg = sum(x['valor'] for x in xs if x['valor'] < 0)
    falta = [n for n in CONTAS_FIXAS.get(k, {}) if n not in contas_ok[k]]
    s1, sp = CONTA_PAL.get(k, ('conta', 'contas')); n = len(pos)
    if not n: return 'nenhuma conta no mês', falta
    cab = f'{n} {s1 if n == 1 else sp}'
    dta = lambda x: f" ({x['data'][8:10]}/{x['data'][5:7]})"
    if k == 'Assinaturas':
        grp = collections.defaultdict(float)
        for x in pos: grp[nome_ass(x)] += x['valor']
        top = sorted(grp.items(), key=lambda kv: -kv[1])
        return f'{n} cobranças' + ''.join(f' · {nm_} R$ {brl(v)}' for nm_, v in top), falta
    if k == 'Parcelas antigas (cartão)':
        top = []; vistos = set()
        for x in pos:
            nm = nome_fix(x)
            if nm in vistos: continue
            vistos.add(nm); top.append(f'{nm} R$ {brl(x["valor"])}')
            if len(top) == 3: break
        return cab + ' · maiores: ' + ' · '.join(top), falta
    nm = (lambda x: '') if k == 'Esposa (mesada da casa)' else (lambda x: nome_fix(x) + ' ')
    est = ([f'estorno IOF −R$ {brl(-neg)}' if k == 'Juros, multas e IOF' else f'estorno −R$ {brl(-neg)}'] if neg <= -0.5 else [])
    com = cab + ''.join(' · ' + t for t in [f'{nm(x)}R$ {brl(x["valor"])}' + dta(x) for x in pos] + est)
    sem = cab + ''.join(' · ' + t for t in [f'{nm(x)}R$ {brl(x["valor"])}' for x in pos] + est)
    return (com, sem), falta
def falta_fixo(k, prev, pago): return 0 if k in QUITADO else max(prev - pago, 0)
def status_fixo(prev, pago, k=None):
    if pago < 0.5: return 'a pagar', '#475569', '#e2e8f0'
    if k in QUITADO: return ('acima', '#7f1d1d', '#fecaca') if pago > prev * 1.10 else ('pago', '#14532d', '#bbf7d0')
    if pago > prev * 1.10: return 'acima', '#7f1d1d', '#fecaca'
    if pago >= prev * 0.95: return 'pago', '#14532d', '#bbf7d0'
    return 'parcial', '#78350f', '#fde68a'
renda_real = sum(x['valor'] for x in renda_l if x['mes'] == mref)
# ---- dados do bloco Parcelas do cartão: itens da fatura do mês (n/N) ou, se a fatura ainda não chegou, projeção dos parcelamentos ativos
def _mm(a, b): return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])
def _mes_txt(ym): return f'{MES[int(ym[5:7]) - 1]}/{ym[2:4]}'
PARC = []   # dict(nome, cartao, valor, n, N)
for x in gf:
    if x['mes'] == mref and x['cat_plano'] == PK and x['valor'] >= 0.5:
        mt = re.match(r'(\d+)/(\d+)', str(x.get('parcela') or ''))
        if mt: PARC.append(dict(nome=nome_fix(x), cartao=('Caixa' if 'Caixa' in x['origem'] else 'Mercado Pago' if 'Mercado' in x['origem'] else x['origem'].replace('Cartão ', '')), valor=x['valor'], n=int(mt.group(1)), N=int(mt.group(2))))
# parcelamentos ativos (relatório dos cartões, posição da última fatura): base do saldo que falta e da projeção
ATIVOS = []
try:
    import csv as _csv
    for rw in _csv.DictReader(open(os.path.join(motor.ROOT, 'reports', 'cartoes_parcelamentos_ativos.csv'))):
        if _mm(rw['ultima_fatura_com_parcela'], mref) < 0: ATIVOS = []; break   # relatório mais novo que o mês do card: não serve
        n_ = int(rw['parcela_atual']) + _mm(rw['ultima_fatura_com_parcela'], mref); N_ = int(rw['total_parcelas'])
        if n_ <= N_: ATIVOS.append(dict(nome=nome_fix(dict(recebedor=rw['estabelecimento'], descricao=rw['descricao'])), cartao=('Caixa' if 'Caixa' in rw['cartao'] else rw['cartao']), valor=float(rw['valor_parcela']), n=n_, N=N_))
except Exception: ATIVOS = []
PARC_FONTE = 'fatura'
if not PARC:
    PARC_FONTE = 'projeção'; PARC = [dict(p_) for p_ in ATIVOS if p_['n'] >= 2]
for p_ in PARC + ATIVOS: p_['rest'] = p_['N'] - p_['n']; p_['fim'] = motor._addm(mref, p_['rest'])
PARC.sort(key=lambda p_: -p_['valor'])
P_FALTA_MES = max(PPv - PPg, 0) if PPg < PPv - 0.5 else 0
BASE_P = ATIVOS if ATIVOS else PARC   # ativos inclui as compras parceladas novas (parcela 1 no mês), que também já são dívida
P_FALTA_DEPOIS = round(sum(p_['valor'] * p_['rest'] for p_ in BASE_P), 2)
P_PROX = round(sum(p_['valor'] for p_ in BASE_P if p_['rest'] >= 1), 2)
P_ACABAM = sum(1 for p_ in PARC if p_['rest'] == 0)
P_FIM = max((p_['fim'] for p_ in BASE_P), default=mref)
NPT = min(6, len(PARC))
PH = 70 + 150 + (46 + 52*NPT if NPT else 0) + 50 + 60
# ---- evolução das parcelas (31/10/2026): 3 meses antes do card até 6 depois, por mês de fatura (mesma base do bloco);
# passado/atual = itens n/N da fatura (cat. Parcelas antigas); futuro (ou atual sem fatura) = parcelamentos ativos ainda dentro do N/M
def _cart(o): return 'Caixa' if 'Caixa' in o else 'Mercado Pago' if 'Mercado' in o else 'Inter' if 'Inter' in o else o.replace('Cartão ', '')
EV_MESES = [motor._addm(mref, k) for k in range(-3, 7)]
_ini_ev = dt.date(int(EV_MESES[0][:4]), int(EV_MESES[0][5:7]), 1) - dt.timedelta(days=50)
_ge, _ = motor.gastos(_ini_ev.isoformat(), (dt.date(ref.year, ref.month, dim) + dt.timedelta(days=45)).isoformat())
_real = collections.defaultdict(lambda: collections.defaultdict(float))
for x in _ge:
    if x['cat_plano'] == PK and x['mes'] in EV_MESES and x['mes'] <= mref: _real[x['mes']][_cart(x['origem'])] += x['valor']
_ativ_rel = []
try:
    for rw in _csv.DictReader(open(os.path.join(motor.ROOT, 'reports', 'cartoes_parcelamentos_ativos.csv'))): _ativ_rel.append(rw)
except Exception: pass
EVOL = []
for m_ in EV_MESES:
    if m_ < mref or (m_ == mref and sum(_real[m_].values()) >= 0.5):
        tipo = 'atual' if m_ == mref else 'realizado'; pc = dict(_real[m_])
    else:
        tipo = 'atual' if m_ == mref else 'previsto'; pc = collections.defaultdict(float)
        for rw in _ativ_rel:
            k_ = _mm(rw['ultima_fatura_com_parcela'], m_)
            if k_ < 0: continue
            if int(rw['parcela_atual']) + k_ <= int(rw['total_parcelas']): pc[_cart(rw['cartao'])] += float(rw['valor_parcela'])
        pc = dict(pc)
    EVOL.append(dict(mes=m_, tipo=tipo, fonte='fatura' if (m_ < mref or (m_ == mref and sum(_real[m_].values()) >= 0.5)) else 'projeção',
                     total=round(sum(pc.values()), 2), cartoes={k: round(v, 2) for k, v in sorted(pc.items(), key=lambda kv: -kv[1])},
                     sem_dados=(m_ < mref and sum(pc.values()) < 0.5)))
PCH = 620
PH += PCH
# ---- fatura do próximo mês (31/10/2026): o que já foi comprado no cartão e cai na fatura que vence no mês seguinte.
# Mesma regra de fechamento de cards/prep.py (bill_month: Caixa fecha no dia 1, Mercado Pago no dia 9, Bradesco no 28);
# parcelas = projeção dos parcelamentos já contratados (mesma base da evolução); fatura fechada = PDF da Caixa ou banco.
FP_MES = motor._addm(mref, 1)
import prep as _prep, sqlite3 as _sq
_rows_fp = _prep.build()
_BM = {r['id']: r['bill_month'] for r in _rows_fp}
FP_ULT = {}
for r in _rows_fp:
    if not r['future_pending']: FP_ULT[_cart(r['card'])] = max(FP_ULT.get(_cart(r['card']), ''), r['date'][:10])
FP = collections.OrderedDict()
def _fpe(c): return FP.setdefault(c, dict(dia=0.0, novas=0.0, outros=0.0, n=0, parc=0.0, fechada=None, venc=None, fonte=None))
for x in gf:
    if not x['origem'].startswith('Cartão') or x['cat_plano'] == PK or _BM.get(x['id']) != FP_MES: continue
    e = _fpe(_cart(x['origem'])); e['n'] += 1
    if x['cat_plano'] in tetos:
        if x.get('parcela_nova'): e['novas'] += x['valor']
        else: e['dia'] += x['valor']
    else: e['outros'] += x['valor']
for e_ in EVOL:
    if e_['mes'] == FP_MES:
        for c, v in e_['cartoes'].items(): _fpe(c)['parc'] += v
# fatura já fechada (vencimento no mês seguinte): PDF da Caixa (extras_card) e faturas do banco (só leitura)
_ACC = {}
try:
    _c = _sq.connect(f'file:{caminhos.DB}?mode=ro', uri=True)
    _ACC = {r[0]: r[1] for r in _c.execute("select account_id,account_name from accounts where type='CREDIT'")}
    _ACN = lambda nm: 'Caixa' if 'CAIXA' in nm.upper() else 'Mercado Pago' if 'MERCADO' in nm.upper() else 'Bradesco' if 'VISA FACIL' in nm.upper() else 'Inter'
    _due = collections.defaultdict(list)
    for aid, dd_, tc in _c.execute('select account_id,due_date,total_amount_cents from credit_card_bills'):
        if aid in _ACC: _due[_ACN(_ACC[aid])].append((dd_[:10], tc/100))
    for c, bl in _due.items():
        bl.sort()
        fut = [b for b in bl if b[0][:7] == FP_MES]
        if fut and fut[-1][1] >= 1: e = _fpe(c); e['fechada'], e['venc'], e['fonte'] = fut[-1][1], fut[-1][0], 'banco'
        elif bl and c in FP: FP[c]['venc'] = FP_MES + bl[-1][0][7:]   # dia de vencimento de costume
    import extras_card as _xc
    _fi, _ = _xc.fatura_informada()
    for aid, (v_, val_, _f) in _fi.items():
        if v_[:7] == FP_MES and aid in _ACC: e = _fpe(_ACN(_ACC[aid])); e['fechada'], e['venc'], e['fonte'] = val_, v_, 'PDF'
except Exception as _ex: print('aviso fatura próximo mês:', _ex, file=sys.stderr)
_PRJ = {}
try:
    for rw in _csv.DictReader(open(os.path.join(motor.ROOT, 'reports', 'cartoes_projecao_faturas.csv'))):
        if rw['fatura_vencimento_mes'] == FP_MES: _PRJ[_cart(rw['cartao'])] = rw
except Exception: pass
_ord = ['Caixa', 'Mercado Pago', 'Bradesco', 'Inter']
FP = collections.OrderedDict(sorted(FP.items(), key=lambda kv: _ord.index(kv[0]) if kv[0] in _ord else 9))
for c, e in FP.items():
    e['conhecido'] = round(e['dia'] + e['novas'] + e['outros'] + e['parc'], 2)
    e['sem_detalhe'] = round(e['fechada'] - e['conhecido'], 2) if e['fechada'] is not None and e['fechada'] - e['conhecido'] >= 1 else 0.0
    e['total'] = e['fechada'] if e['fechada'] is not None else e['conhecido']
    # fechamento: Caixa dia 1, Mercado Pago dia 9, Bradesco dia 28 (regra do prep.due_month)
    fch = {'Caixa': 1, 'Mercado Pago': 9, 'Bradesco': 28}.get(c)
    fm_ = mref if c == 'Bradesco' else FP_MES   # Caixa e MP fecham no próprio mês do vencimento; Bradesco no mês anterior
    e['fecha'] = f'{fm_}-{fch:02d}' if fch else None
    e['dados_ate'] = FP_ULT.get(c)
    e['dados_incompletos'] = bool(e['fecha'] and e['dados_ate'] and e['dados_ate'] < e['fecha'] and e['fechada'] is None)
    pr = _PRJ.get(c)
    e['media_compras'] = float(pr['gasto_variavel_medio_3_faturas']) if pr else None
    e['fixos_previstos'] = float(pr['assinaturas_e_fixos']) if pr else None
FP_TOTAL = round(sum(e['total'] for e in FP.values()), 2)
FP_NOTAS = []
def _dm(iso): return f'{iso[8:10]}/{iso[5:7]}'
FP_NOTAS.append(('Compras já feitas que caem nesta fatura, pela regra de fechamento de cada cartão; assinaturas = apps, IA e fixos no cartão. * Parcelas e total em aberto são estimados.', '#94a3b8'))
for c, e in FP.items():
    if e['fechada'] is not None and e['conhecido'] < 1:
        FP_NOTAS.append((f'{c}: fatura fechada de R$ {brl(e["fechada"])} ({"PDF da Caixa" if e["fonte"] == "PDF" else "banco"}), sem compras nos dados; só a tarifa fixa.', '#94a3b8'))
    elif e['fechada'] is not None and e['sem_detalhe'] >= 1:
        FP_NOTAS.append((f'{c}: fatura fechada de R$ {brl(e["fechada"])} ({"PDF da Caixa" if e["fonte"] == "PDF" else "banco"}); R$ {brl(e["sem_detalhe"])} sem detalhe nos dados (compras depois de {_dm(e["dados_ate"]) if e["dados_ate"] else "?"} ou parcelas a mais).', '#94a3b8'))
    elif e['fechada'] is None and e['dados_incompletos']:
        t_ = f'{c}: lançamentos só até {_dm(e["dados_ate"])}; o que entrar até o fechamento ({_dm(e["fecha"])}) ainda vai somar'
        extra = []
        if e['fixos_previstos'] and e['fixos_previstos'] >= 1 and e['outros'] < 1: extra.append(f'fixos ~R$ {brl(e["fixos_previstos"])}')
        if e['media_compras'] and e['media_compras'] >= 1 and e['dia'] + e['novas'] < 1: extra.append(f'compras ~R$ {brl(e["media_compras"])} pela média')
        if extra:
            e['total_estimado'] = round(e['total'] + ((e['fixos_previstos'] or 0) if e['outros'] < 1 else 0) + ((e['media_compras'] or 0) if e['dia'] + e['novas'] < 1 else 0), 2)
            t_ += ' (' + ', '.join(extra) + f'; total estimado R$ {brl(e["total_estimado"])})'
        FP_NOTAS.append((t_ + '.', '#fbbf24'))
_fn22 = ImageFont.truetype(fontes.caminho(False), 22)
def _wrap(t_, maxw=1830 - 160):
    out, cur = [], ''
    for w_ in t_.replace('R$ ', 'R$\u00a0').split(' '):
        if cur and _fn22.getlength(cur + ' ' + w_) > maxw: out.append(cur); cur = w_
        else: cur = (cur + ' ' + w_).strip()
    return out + ([cur] if cur else [])
FP_LINHAS = [(ln, c_) for t_, c_ in FP_NOTAS for ln in _wrap(t_)]
FPH = 70 + 46 + 52 * (len(FP) + 1) + 20 + 32 * len(FP_LINHAS) + 40
# ---- Caixa real do mês (dados) ----
# 31/10/2026 (23h): reaproveita os cálculos do bloco "Caixa do mês" de preview.py (rodado em memória, como resumo.py).
# Colchão Nubank (Nu Empresas) fica fora do saldo de uso; o valor dele não aparece no card.
def _caixa_real():
    import io, contextlib, runpy
    import mobile as _mb
    if getattr(motor, '_CX_EM_ANDAMENTO', False): return None   # preview.py -> painel_dados -> este script: não recursar
    _pag = _mb.paginar; _mb.paginar = lambda *a_, **k_: []; _argv = sys.argv; sys.argv = ['preview.py', ref.isoformat()]
    motor._CX_EM_ANDAMENTO = True
    try:
        with contextlib.redirect_stdout(io.StringIO()): G_ = runpy.run_path(caminhos.PREVIEW, run_name='__main__')
    finally:
        _mb.paginar = _pag; sys.argv = _argv; motor._CX_EM_ANDAMENTO = False
    return G_
_G = _caixa_real()
CX = None; CX_ABRE = CX_COMP = CX_APAGAR = []
if _G is not None:
    _mref = _G['mref']; _mprox = _G['mprox']
    CX_ABRE = list(_G['ABRE_USO']) if 'ABRE_USO' in _G else [(n_, v_) for n_, v_ in _G['ABRE'] if not n_.startswith('Nu')]   # só contas do dia a dia (regra única 01/11)
    CX = dict(ini=round(sum(v_ for _, v_ in CX_ABRE), 2), entradas=round(_G['entr'], 2), faturas=round(_G['fat_out'], 2),
              faturas_det=[(n_, round(v_, 2), d_) for n_, v_, d_ in _G['fpag']], fixos_conta=round(_G['fix_conta'], 2),
              dia_conta=round(_G['dia_conta'], 2), outros=round(_G['jur_conta'], 2), liquido=round(_G['liq_out'], 2),
              colchao_retirado=round(_G['nu_sai_t'], 2), uso_hoje=round(_G['uso'], 2),
              orcamento=round(_G['sobra_real'], 2), cartao_mes=round(_G['cart_mes'], 2))
    CX['saidas'] = round(CX['faturas'] + CX['fixos_conta'] + CX['dia_conta'] + CX['outros'], 2)
    CX['fim_calc'] = round(CX['ini'] + CX['liquido'] + CX['colchao_retirado'], 2)
    CX['dif_dados'] = round(CX['uso_hoje'] - CX['fim_calc'], 2)
    # faturas: as que vencem no próximo mês = já comprometido; as que vencem neste mês e não foram pagas = ainda a pagar no mês
    _fn = _G['fnov']
    CX_COMP = [(n_, round(v_, 2), venc_, tp_) for n_, v_, venc_, tp_ in _fn if venc_[:7] == _mprox]
    CX_APAGAR = [(n_, round(v_, 2), venc_, tp_) for n_, v_, venc_, tp_ in _fn if venc_[:7] == _mref]
    CX_COMP_FONTE = 'faturas'
    if not CX_COMP and FP_MES == _mprox:
        CX_COMP = [(n_, round(e_['total'], 2), None, 'lançado até agora') for n_, e_ in FP.items() if e_['total'] >= 1]; CX_COMP_FONTE = 'lançado'
    CX['comprometido_prox'] = round(sum(v_ for _, v_, _, _ in CX_COMP), 2)
    CX['a_pagar_no_mes'] = round(sum(v_ for _, v_, _, _ in CX_APAGAR), 2)
    # ponte orçamento -> caixa (a mesma de preview.py: orçamento − faturas pagas + cartão do mês = caixa)
    CX_PONTE = [('orçamento', CX['orcamento']), ('faturas pagas', -CX['faturas']), ('cartão do mês', CX['cartao_mes'])]
    _res = round(CX['liquido'] - sum(v_ for _, v_ in CX_PONTE), 2)
    if abs(_res) >= 1:
        _rp = plano_m.get('renda_prevista', metas.get('renda_base', 0))
        CX_PONTE.append(('renda prevista que ainda não entrou' if renda_real < 1 and abs(_res + _rp) < 1 else 'outros ajustes', _res))
    CX['ponte'] = [(n_, round(v_, 2)) for n_, v_ in CX_PONTE]
# ---- Caixa real do mês (desenho) ----
def _cx_draw(d, y):
    MESC = MES[ref.month-1]; MESP = MES[ref.month % 12]
    sgn = lambda v: ('−' if round(v) < 0 else '') + brl(abs(v))
    pass  # respiro: sem linha no início do bloco
    y += 10
    tit = f'Caixa real · {MESC}/{str(ref.year)[2:]}'
    d.text((X0, y), tit, font=F(34, True), fill='white')
    d.text((X0 + d.textlength(tit, font=F(34, True)) + 24, y+8), 'o dinheiro que entrou e saiu das contas de uso (sem o colchão)', font=F(24), fill='#94a3b8')
    y += 66
    VX = 1000; NX = 1040
    def row(lab, v, nota='', b=False, cor='#e2e8f0', zebra=False, ind=0):
        nonlocal y
        if zebra: d.rounded_rectangle((60, y-8, W-60, y+50), 14, fill='#273449')
        fn = F(30 if b else 28, b)
        d.text((X0 + ind, y+2), lab, font=fn, fill='white' if b or not ind else '#cbd5e1')
        t = sgn(v); d.text((VX - d.textlength(t, font=fn), y+2), t, font=fn, fill=cor)
        if nota: d.text((NX, y+7), nota, font=F(22), fill='#94a3b8')
        y += 58
    dd = lambda iso: f'{iso[8:10]}/{iso[5:7]}'
    row(f'Saldo inicial em 01/{ref.month:02d}', CX['ini'], ' · '.join(f'{n_} {sgn(v_)}' for n_, v_ in CX_ABRE if abs(v_) >= 1), b=True, cor='white', zebra=True)
    row('+ Entradas do mês', CX['entradas'], ('salário ' + ' · '.join(dd(r_['data']) for r_ in _G['renda_l'] if r_['mes'] == _mref)) if CX['entradas'] >= 1 else 'nada entrou ainda', cor='#a9bdd8' if CX['entradas'] >= 1 else '#e2e8f0')
    row('− Saídas do mês', -CX['saidas'], '' if CX['saidas'] >= 1 else 'nada saiu ainda', cor='#fca5a5' if CX['saidas'] >= 1 else '#e2e8f0', zebra=True)
    if CX['saidas'] >= 1:
        _fd = sorted(CX['faturas_det'], key=lambda t_: -t_[1]); _dts = sorted({dd(d_) for _, _, d_ in _fd})
        _dt = (' e '.join(x_[:2] for x_ in _dts[:-1]) + ' e ' + _dts[-1]) if len(_dts) > 1 else (_dts[0] if _dts else '')
        row('faturas pagas', -CX['faturas'], ' · '.join(f'{n_} {brl(v_)}' for n_, v_, _ in _fd) + (f', em {_dt}' if _dt else ''), ind=40)
        row('fixos pela conta', -CX['fixos_conta'], '', ind=40)
        row('dia a dia pela conta', -CX['dia_conta'], 'Pix, débito e boleto', ind=40)
        row('outros', -CX['outros'], 'juros e tarifas', ind=40)
    liq = CX['liquido']; cl = '#7c9cc4' if liq >= 0 else '#ef4444'
    d.rounded_rectangle((60, y-8, W-60, y+52), 14, fill='#334155')
    row('= Líquido do mês', liq, 'entradas menos saídas', b=True, cor=cl)
    y += 10
    # barra entradas vs saídas
    mx = max(CX['entradas'], CX['saidas'], 1); BW = W-80-(X0+200)
    if CX['entradas'] < 1 and CX['saidas'] < 1:
        d.text((X0, y), f'Sem entradas nem saídas nas contas até {ref.day:02d}/{ref.month:02d}.', font=F(24), fill='#cbd5e1'); y += 44
    for lab, v, col in ([] if CX['entradas'] < 1 and CX['saidas'] < 1 else [('Entradas', CX['entradas'], '#7c9cc4'), ('Saídas', CX['saidas'], '#ef4444')]):
        d.text((X0, y), lab, font=F(24), fill='#cbd5e1')
        d.rounded_rectangle((X0+200, y+2, W-80, y+30), 14, fill='#0f172a')
        bw = int(BW * v / mx)
        if bw > 28: d.rounded_rectangle((X0+200, y+2, X0+200+bw, y+30), 14, fill=col)
        t = brl(v); tx = X0+200+bw+12 if bw < BW - 140 else X0+200+bw-12-d.textlength(t, font=F(22, True))
        d.text((tx, y+4), t, font=F(22, True), fill='white')
        y += 44
    y += 16
    if CX['colchao_retirado'] >= 1:
        d.text((X0, y), f'Retirado do colchão no mês: R$ {brl(CX["colchao_retirado"])}', font=F(26), fill='#cbd5e1')
        d.text((X0, y+36), 'pagamentos feitos direto do colchão; entram nas saídas acima e não no saldo de uso', font=F(22), fill='#94a3b8')
        y += 80
    # saldo final em destaque
    fim = CX['uso_hoje']; cf = '#7c9cc4' if fim >= 0 else '#ef4444'
    d.rounded_rectangle((60, y, W-60, y+130), 20, fill='#0f172a', outline=cf, width=3)
    hoje_lab = f'Saldo de uso em {ref.day:02d}/{ref.month:02d}'
    d.text((X0+10, y+20), hoje_lab, font=F(30, True), fill='white')
    pt = [f'inicial {sgn(CX["ini"])}', f'líquido {sgn(liq)}']
    if CX['colchao_retirado'] >= 1: pt.append(f'do colchão {brl(CX["colchao_retirado"])}')
    sub = ' + '.join(pt) + (f' = {sgn(CX["fim_calc"])}' if len(pt) > 2 or abs(CX['dif_dados']) >= 1 else '')
    if abs(CX['dif_dados']) >= 1: sub += f'; {sgn(CX["dif_dados"])} de rendimentos que não entram como renda'
    d.text((X0+10, y+70), sub, font=F(22), fill='#94a3b8')
    t = f'R$ {sgn(fim)}'; d.text((W-90-d.textlength(t, font=F(52, True)), y+34), t, font=F(52, True), fill=cf)
    y += 130 + 26
    # já comprometido / a pagar (separado do saldo)
    if CX_APAGAR:
        t = f'Ainda a pagar em {MESC}: faturas R$ {brl(CX["a_pagar_no_mes"])}'
        d.text((X0, y), t, font=F(26, True), fill='#fbbf24')
        d.text((X0, y+36), ' · '.join(f'{n_} {brl(v_)} em {dd(vc_)}' + (' (prevista)' if tp_ == 'previsao' else '') for n_, v_, vc_, tp_ in CX_APAGAR), font=F(22), fill='#94a3b8')
        y += 80
    if CX_COMP or CX_COMP_FONTE == 'lançado':
        t = f'Já comprometido com {MESP}: R$ {brl(CX["comprometido_prox"])}'
        d.text((X0, y), t, font=F(26, True), fill='#fbbf24')
        d.text((X0 + d.textlength(t, font=F(26, True)) + 20, y+4), 'separado do saldo', font=F(22), fill='#94a3b8')
        if CX_COMP_FONTE == 'faturas':
            det = 'faturas: ' + ' · '.join(f'{n_} {brl(v_)} em {dd(vc_)}' + (' (prevista)' if tp_ == 'previsao' else '') for n_, v_, vc_, tp_ in CX_COMP)
        else:
            det = f'fatura de {MESP} lançada até agora: ' + ' · '.join(f'{n_} {brl(v_)}' for n_, v_, _, _ in CX_COMP)
        d.text((X0, y+36), det, font=F(22), fill='#94a3b8')
        y += 80
    y += 6
    d.text((X0, y), 'O orçamento conta o gasto na data da compra; o caixa conta quando o dinheiro sai da conta (o cartão só sai quando a fatura é paga).', font=F(22), fill='#94a3b8')
    y += 32
    pt = f'Orçamento {sgn(CX_PONTE[0][1])}' + ''.join(f' {"−" if v_ < 0 else "+"} {n_} {brl(abs(v_))}' for n_, v_ in CX_PONTE[1:] if abs(v_) >= 1) + f' = caixa {sgn(liq)}'
    d.text((X0, y), pt, font=F(22, True), fill='#cbd5e1')
    y += 32
    return y
class _Medir:
    def __init__(s, dr): s.dr = dr
    def text(s, *a_, **k_): pass
    def line(s, *a_, **k_): pass
    def rounded_rectangle(s, *a_, **k_): pass
    def textlength(s, t, font=None): return s.dr.textlength(t, font=font)
CXH = 0
if CX is not None:
    W, X0 = 1830, 80; F = lambda s_, b=False: ImageFont.truetype(fontes.caminho(b), s_)
    CXH = _cx_draw(_Medir(ImageDraw.Draw(Image.new('RGB', (10, 10)))), 0) + 140
FRH = 92
CH = 530   # gráfico do dia a dia por semana
W = 1830; RH = 108; top = 330; H = top + RH*len(cats) + 80 + 420 + 130 + CH + PH + FPH + (90 + 50 + FRH*len(FIX) + 90) + 330 + 470 + CXH
H += 300   # folga só na tela de rascunho; a altura final é recalculada na nova ordem (H2)
if a.hd:
    K = 2
    img = Image.new('RGB', (W*K, H*K), '#0f172a')
    class _SD:
        def __init__(s, dr): s.dr = dr
        def _b(s, b): return tuple(v*K for v in b)
        def text(s, xy, t, font=None, **kw): s.dr.text((xy[0]*K, xy[1]*K), t, font=font, **kw)
        def textlength(s, t, font=None): return s.dr.textlength(t, font=font)/K
        def rounded_rectangle(s, b, r=0, width=1, **kw): s.dr.rounded_rectangle(s._b(b), r*K, width=width*K, **kw)
        def rectangle(s, b, width=1, **kw): s.dr.rectangle(s._b(b), width=width*K, **kw)
        def ellipse(s, b, width=1, **kw): s.dr.ellipse(s._b(b), width=width*K, **kw)
        def line(s, b, width=1, **kw): s.dr.line(s._b(b), width=width*K, **kw)
    d = _SD(ImageDraw.Draw(img))
else:
    K = 1
    img = Image.new('RGB', (W, H), '#0f172a'); d = ImageDraw.Draw(img)
F = lambda s, b=False: ImageFont.truetype(fontes.caminho(b), s*K)
d.rounded_rectangle((30, 30, W-30, H-30), 36, fill='#1e293b')
d.text((80, 70), 'Orçamento do mês', font=F(60, True), fill='white')
d.text((80, 145), f'Gastos do dia a dia · valores em R$ · atualizado em {ref.day:02d}/{ref.month:02d}', font=F(28), fill='#94a3b8')
X0 = 80; xc = [830, 990, 1150, 1360, 1520, 1680]; BX0, BX1 = 470, 620  # right edges of numeric cols
# group headers
d.rounded_rectangle((710, 205, 1180, 250), 14, fill='#334155'); d.rounded_rectangle((1240, 205, 1710, 250), 14, fill='#334155')
t = f'Mês · {MES[ref.month-1]}/{str(ref.year)[2:]}'; d.text((945-d.textlength(t,font=F(28,True))/2, 211), t, font=F(28,True), fill='white')
t = f'Semana · {ini_s.day:02d}/{ini_s.month:02d} a {fim_s.day:02d}/{fim_s.month:02d}'; d.text((1475-d.textlength(t,font=F(28,True))/2, 211), t, font=F(28,True), fill='white')
for x, h in zip(xc, ['Limite','Gasto','Saldo']*2):
    d.text((x-d.textlength(h,font=F(26)), 270), h, font=F(26), fill='#94a3b8')
d.text((X0, 270), 'Categoria', font=F(26), fill='#94a3b8'); d.text((BX0, 270), '% do mês', font=F(26), fill='#94a3b8')
def cor(gasto, lim):
    p = gasto/lim if lim else 0
    return '#7c9cc4' if p <= 0.85 else ('#f59e0b' if p <= 1 else '#ef4444')
def linha(y, nome, lm, vm, ls, vs, bold=False, fundo=None, sub=None, dica=None):
    if fundo: d.rounded_rectangle((60, y-10, W-60, y+RH-14), 16, fill=fundo)
    f = F(30, bold)
    d.text((X0, y+5), nome, font=f, fill='white')
    p = vm/lm if lm else 0; c0 = cor(vm, lm)
    d.rounded_rectangle((BX0, y+12, BX1, y+36), 12, fill='#0f172a')
    fw = int((BX1-BX0)*min(p,1))
    if fw >= 24: d.rounded_rectangle((BX0, y+12, BX0+fw, y+36), 12, fill=c0)
    elif fw > 0: d.ellipse((BX0, y+12, BX0+24, y+36), fill=c0)
    pt = f'{p*100:.0f}%'; d.text((BX1+12, y+9), pt, font=F(24), fill=c0)
    vals = [(brl(lm),'#e2e8f0'),(brl(vm),'#e2e8f0'),(brl(lm-vm),(VERDE if MES_FECHADO and vm <= lm else cor(vm,lm))),(brl(ls),'#e2e8f0'),(brl(vs),'#e2e8f0'),(brl(ls-vs),cor(vs,ls))]
    for x,(v,c) in zip(xc, vals):
        fb = F(30, True) if c not in ('#e2e8f0',) or bold else f
        d.text((x-d.textlength(v,font=fb), y+5), v, font=fb, fill=c)
    xs = X0
    fs = F(22)
    if sub:
        d.text((xs, y+52), sub, font=fs, fill='#94a3b8'); xs += d.textlength(sub, font=fs)
    if dica:
        t = ('  ·  ' if sub else '') + dica
        d.text((xs, y+52), t, font=F(22), fill=('#c98a8a' if c0 not in ('#7c9cc4',) and 'estourou' in dica else c0))
y = top
TLm=TVm=TLs=TVs=0
MCATS = []; MFIX = []
for i,k in enumerate(cats):
    lm = tetos[k]; ls = TETO_SEM.get(k, lm*7/dim)
    TLm+=lm; TVm+=gm[k]; TLs+=ls; TVs+=gs[k]
    top3 = sorted(pay[k].items(), key=lambda kv: -kv[1])
    if k == 'Pix para outras pessoas': sub = f'{ncomp[k]} Pix no mês' + (f' · maior R$ {brl(max(x["valor"] for x in g if x["cat_plano"]==k and ini_m.isoformat()<=x["data"]<=ref.isoformat()))}' if ncomp[k] else '')
    elif not top3: sub = 'nenhuma compra no mês'
    else: sub = f'{ncomp[k]} compra' + ('s' if ncomp[k] != 1 else '') + ''.join(f' · {n} R$ {brl(v)}' for n, v in top3[:3])
    p = gm[k]/lm if lm else 0; resta = (dt.date(ref.year, ref.month, dim) - ref).days + 1
    if p > 1: dica = f'estourou R$ {brl(gm[k]-lm)}, segura até o fim do mês'
    elif p > 0.85: dica = f'faltam R$ {brl(lm-gm[k])} pra {resta} dia' + ('s' if resta != 1 else '') + f', uns R$ {brl((lm-gm[k])/resta)} por dia'
    else: dica = None
    MCATS.append(dict(nome=NOMES.get(k,k), lm=lm, vm=gm[k], ls=ls, vs=gs[k], sub=sub, dica=dica))
    linha(y, NOMES.get(k,k), lm, gm[k], ls, gs[k], fundo='#273449' if i%2==0 else None, sub=sub, dica=dica)
    y += RH
y += 10
d.rounded_rectangle((60, y-10, W-60, y+70), 18, fill='#334155')
f = F(32, True); d.text((X0, y+10), 'Total', font=f, fill='white')
for x, v in zip(xc, [TLm, TVm, TLm-TVm, TLs, TVs, TLs-TVs]):
    s = brl(v); d.text((x-d.textlength(s,font=f), y+10), s, font=f, fill='white')
y += 70 + 40
MK = dict(B1=y)
def barra(y, titulo, lim, gasto):
    p = gasto/lim if lim else 0; c0 = cor(gasto, lim)
    d.text((X0, y), titulo, font=F(30, True), fill='white')
    t = f'{brl(gasto)} de {brl(lim)} · {p*100:.0f}% usado · saldo {brl(lim-gasto)}'
    d.text((W-80-d.textlength(t,font=F(28)), y+2), t, font=F(28), fill=c0)
    d.rounded_rectangle((X0, y+50, W-80, y+90), 20, fill='#0f172a')
    fw = int((W-80-X0)*min(p,1))
    if fw > 40: d.rounded_rectangle((X0, y+50, X0+fw, y+90), 20, fill=c0)
barra(y, f'Mês · {MES[ref.month-1]}/{str(ref.year)[2:]}', TLm, TVm)
RIT_DIA = ref.day; RIT_Z = TLm * ref.day / dim; RIT_W = RIT_Z - TVm
t = f'dia {ref.day} de {dim} · no ritmo seria até R$ {brl(RIT_Z)} · você está R$ {brl(abs(RIT_W))} {"abaixo" if RIT_W >= 0 else "acima"}'
d.text((X0, y+102), t, font=F(24, True), fill='#7c9cc4' if RIT_W >= 0 else '#ef4444'); y += 115 + 40
MK['C1'] = y
barra(y, f'Semana · {ini_s.day:02d}/{ini_s.month:02d} a {fim_s.day:02d}/{fim_s.month:02d}', TLs, TVs)
SEM_N = (fim_s - max(ref, ini_s)).days + 1; SEM_A = TLs - TVs
if SEM_A >= 0:
    t = (f'em andamento · gasto até agora R$ {brl(TVs)} · faltam R$ {brl(SEM_A)} para {SEM_N} dia' + ('s' if SEM_N != 1 else '') + f' · uns R$ {brl(SEM_A / SEM_N)} por dia (contando hoje)')
    cs_ = '#7c9cc4'
else:
    t = f'passou R$ {brl(-SEM_A)} do teto da semana · faltam {SEM_N} dia' + ('s' if SEM_N != 1 else '') + ', segura o que der'; cs_ = '#ef4444'
d.text((X0, y+102), t, font=F(24, True), fill=cs_); y += 125 + 40
MK['D1'] = y
# ---- gráfico: dia a dia por semana ----
def cor_sem(gv, tt):
    p = gv/tt if tt else 0
    return '#7c9cc4' if p < 0.85 else ('#f59e0b' if p <= 1 else '#ef4444')
def tracejado(x0, x1, yy, c='#e2e8f0', w=3, dash=14, gap=9):
    xx = x0
    while xx < x1: d.line((xx, yy, min(xx+dash, x1), yy), fill=c, width=w); xx += dash + gap
tit = f'Dia a dia por semana · {MES[ref.month-1]}/{str(ref.year)[2:]}'
d.text((X0, y), tit, font=F(30, True), fill='white')
_soma = sum(s_['gasto'] for s_ in SEMS)
t = f'soma das semanas R$ {brl(_soma)} = gasto do mês'
d.text((W-80-d.textlength(t, font=F(24)), y+4), t, font=F(24), fill='#94a3b8')
lg_y = y + 48; xx = X0
for c_, lab in ((VERDE, 'semana fechada dentro do teto'), ('#7c9cc4', 'em andamento, abaixo de 85%'), ('#f59e0b', '85% a 100%'), ('#ef4444', 'acima do teto')):
    d.rounded_rectangle((xx, lg_y+4, xx+22, lg_y+26), 5, fill=c_); xx += 32
    d.text((xx, lg_y), lab, font=F(22), fill='#94a3b8'); xx += d.textlength(lab, font=F(22)) + 34
tracejado(xx, xx+44, lg_y+15); xx += 56; d.text((xx, lg_y), 'teto da semana', font=F(22), fill='#94a3b8')
CB = y + 395; CT = y + 160; CHH = CB - CT   # base e topo útil das barras
vmax = max([s_['teto'] for s_ in SEMS] + [s_['gasto'] for s_ in SEMS] + [1]) * 1.08
nS = len(SEMS); slot = (W - 80 - X0) / nS; bw = min(150, slot * 0.55)
d.line((X0, CB, W-80, CB), fill='#475569', width=2)
for i_, s_ in enumerate(SEMS):
    cx = X0 + slot * (i_ + 0.5); bx0, bx1 = cx - bw/2, cx + bw/2
    if s_['atual']: d.rounded_rectangle((cx - slot/2 + 8, CT - 50, cx + slot/2 - 8, CB + 100), 18, fill='#273449', outline='#38bdf8', width=3)
    yt = CB - CHH * s_['teto'] / vmax
    if not s_['futura']:
        c_ = cor_sem(s_['gasto'], s_['teto']); hb = CHH * s_['gasto'] / vmax
        if not s_['atual'] and s_['gasto'] <= s_['teto']: c_ = VERDE   # semana fechada dentro do teto
        if hb >= 2: d.rounded_rectangle((bx0, CB - hb, bx1, CB), 10 if hb >= 20 else 2, fill=c_)
        vt = f'R$ {brl(s_["gasto"])}'; yv = min(CB - hb, yt) - 40
        d.text((cx - d.textlength(vt, font=F(26, True))/2, yv), vt, font=F(26, True), fill=c_)
    else:
        d.rounded_rectangle((bx0, yt, bx1, CB), 10, outline='#334155', width=2)
        vt = 'a vir'; d.text((cx - d.textlength(vt, font=F(24))/2, yt - 40), vt, font=F(24), fill='#64748b')
    tracejado(bx0 - 14, bx1 + 14, yt)
    _ia = s_['seg'] if s_['seg'] < ini_m else s_['ini']   # semana que começou no mês anterior mostra a segunda real (30/11 a 06/12)
    lab = f'{_ia:%d/%m} a {s_["fim"]:%d/%m}' if (s_['fim'] - _ia).days >= 1 else f'{s_["ini"]:%d/%m}'
    d.text((cx - d.textlength(lab, font=F(24, s_['atual']))/2, CB + 14), lab, font=F(24, s_['atual']), fill='white' if s_['atual'] else '#cbd5e1')
    sub_ = f'teto {brl(s_["teto"])}' + (f' · {s_["dias"]} dia' + ('s' if s_['dias'] != 1 else '') + (f' (de {s_["ini"]:%d/%m})' if s_['seg'] < ini_m else '') if s_['dias'] < 7 else '')
    d.text((cx - d.textlength(sub_, font=F(20))/2, CB + 48), sub_, font=F(20), fill='#94a3b8')
    if s_['atual']:
        d.text((cx - d.textlength('em andamento', font=F(20, True))/2, CB + 74), 'em andamento', font=F(20, True), fill='#38bdf8')
y += CH
MK['E1'] = y - 30
# ---- Parcelas do cartão (compras parceladas antes, que caem na fatura do mês) ----
d.line((60, y-20, W-60, y-20), fill='#273449', width=1)
tit = f'Parcelas do cartão · {MES[ref.month-1]}/{str(ref.year)[2:]}'
d.text((X0, y), tit, font=F(34, True), fill='white')
d.text((X0 + d.textlength(tit, font=F(34, True)) + 24, y+8), 'compras parceladas antes, que caem na fatura do mês', font=F(24), fill='#94a3b8')
y += 70
P_ST = status_fixo(PPv, PPg)
ptiles = [('Total do mês', f'R$ {brl(PPv)}', f'{len(PARC)} parcelas' + (' (projeção)' if PARC_FONTE == 'projeção' else ' na fatura'), '#e2e8f0'),
          ('Já pago', f'R$ {brl(PPg)}', ('fatura ainda não chegou' if PPg < 0.5 else 'tudo pago' if P_FALTA_MES < 1 else f'falta R$ {brl(P_FALTA_MES)} neste mês'), P_ST[2] if PPg >= 0.5 else '#e2e8f0'),
          ('Ainda falta pagar no total', f'R$ {brl(P_FALTA_MES + P_FALTA_DEPOIS)}', (f'{brl(P_FALTA_MES)} neste mês + {brl(P_FALTA_DEPOIS)} depois' if P_FALTA_MES >= 1 else f'R$ {brl(P_FALTA_DEPOIS)} nas próximas faturas'), '#fbbf24')]
for x0, (lab, val, nota, c) in zip([X0, X0 + 560, X0 + 1180], ptiles):
    d.text((x0, y), lab, font=F(24), fill='#94a3b8'); d.text((x0, y+32), val, font=F(40, True), fill=c); d.text((x0, y+84), nota, font=F(22), fill='#94a3b8')
y += 150
CV, CN, CF, CU = 1010, 1190, 1520, 1570
if NPT:
    for x0, h in [(CV, 'Valor'), (CN, 'Parcela'), (CF, 'Faltam depois')]: d.text((x0-d.textlength(h, font=F(26)), y), h, font=F(26), fill='#94a3b8')
    d.text((X0, y), 'Maiores parcelas', font=F(26), fill='#94a3b8'); d.text((CU, y), 'Última', font=F(26), fill='#94a3b8')
    y += 46
    for i, p_ in enumerate(PARC[:NPT]):
        if i % 2 == 0: d.rounded_rectangle((60, y-8, W-60, y+44), 14, fill='#273449')
        d.text((X0, y+2), p_['nome'], font=F(28), fill='white')
        d.text((X0 + d.textlength(p_['nome'], font=F(28)) + 16, y+7), p_['cartao'], font=F(22), fill='#94a3b8')
        for x0, v in [(CV, f"R$ {brl(p_['valor'])}"), (CN, f"{p_['n']}/{p_['N']}")]: d.text((x0-d.textlength(v, font=F(28)), y+2), v, font=F(28), fill='#e2e8f0')
        t = 'última parcela' if p_['rest'] == 0 else f"{p_['rest']} · R$ {brl(p_['valor']*p_['rest'])}"
        d.text((CF-d.textlength(t, font=F(26)), y+3), t, font=F(26), fill=VERDE if p_['rest'] <= 1 else '#e2e8f0')
        d.text((CU, y+3), _mes_txt(p_['fim']), font=F(26, p_['rest'] <= 1), fill=VERDE if p_['rest'] <= 1 else '#e2e8f0')   # termina neste mês ou no próximo
        y += 52
y += 10
prox_ym = motor._addm(mref, 1)
t = ((f'{P_ACABAM} termina neste mês · ' if P_ACABAM == 1 else f'{P_ACABAM} terminam neste mês · ') if P_ACABAM else '') + f'em {_mes_txt(prox_ym)} caem R$ {brl(P_PROX)}' + (f' (−R$ {brl(PPv - P_PROX)})' if PPv - P_PROX >= 1 else '') + f' · a última termina em {_mes_txt(P_FIM)}'
if PARC_FONTE == 'projeção': t += ' · projeção pelos parcelamentos ativos'
_t_ok = ((f'{P_ACABAM} termina neste mês' if P_ACABAM == 1 else f'{P_ACABAM} terminam neste mês') if P_ACABAM else '')
if _t_ok and t.startswith(_t_ok):   # parcelas que acabam = conquista, em verde
    d.text((X0, y), _t_ok, font=F(22, True), fill=VERDE); d.text((X0 + d.textlength(_t_ok, font=F(22, True)), y), t[len(_t_ok):], font=F(22), fill='#94a3b8')
else: d.text((X0, y), t, font=F(22), fill='#94a3b8')
y += 50 + 40
# ---- gráfico: evolução das parcelas do cartão ----
EV_COR = {'Caixa': ('#38bdf8', '#1e4a63'), 'Mercado Pago': ('#facc15', '#5c4f12'), 'Inter': ('#fb923c', '#5e3a1c')}
def _evc(k): return EV_COR.get(k, ('#a78bfa', '#3f3563'))
tit = f'Evolução das parcelas · {_mes_txt(EV_MESES[0])} a {_mes_txt(EV_MESES[-1])}'
d.text((X0, y), tit, font=F(30, True), fill='white')
t = 'total por mês de fatura'
d.text((W-80-d.textlength(t, font=F(24)), y+4), t, font=F(24), fill='#94a3b8')
lg_y = y + 48; xx = X0
_cs = []
for e_ in EVOL:
    for k_ in e_['cartoes']:
        if k_ not in _cs: _cs.append(k_)
for k_ in _cs:
    d.rounded_rectangle((xx, lg_y+4, xx+22, lg_y+26), 5, fill=_evc(k_)[0]); xx += 32
    d.text((xx, lg_y), k_, font=F(22), fill='#94a3b8'); xx += d.textlength(k_, font=F(22)) + 30
xx += 10
d.rounded_rectangle((xx, lg_y+4, xx+22, lg_y+26), 5, fill='#334155', outline='#94a3b8', width=2)
for o_ in (6, 13, 20): d.line((xx + o_ - 6, lg_y + 25, xx + min(o_ + 6, 21), lg_y + 25 - (min(o_ + 6, 21) - o_ + 6)), fill='#94a3b8', width=2)
xx += 32; d.text((xx, lg_y), 'claro e listrado = previsto', font=F(22), fill='#94a3b8')
d.text((X0, lg_y + 32), 'o previsto só conta parcelas já contratadas (N/M que faltam); compras parceladas novas aumentam esses valores', font=F(22), fill='#fbbf24')
CB = y + 470; CT = y + 200; CHH = CB - CT
vmax = max([e_['total'] for e_ in EVOL] + [1]) * 1.08
nE = len(EVOL); slot = (W - 80 - X0) / nE; bw = min(110, slot * 0.6)
EV_CAI = next((i_ for i_ in range(1, nE) if EVOL[i_]['mes'] > mref and EVOL[i_]['total'] < EVOL[i_-1]['total'] - 0.5), None)   # primeiro mês futuro que cai
for i_, e_ in enumerate(EVOL):
    if e_['tipo'] == 'atual':
        cx = X0 + slot * (i_ + 0.5)
        d.rounded_rectangle((cx - slot/2 + 4, CT - 66, cx + slot/2 - 4, CB + 92), 18, fill='#273449', outline='#38bdf8', width=3)
d.line((X0, CB, W-80, CB), fill='#475569', width=2)
for i_, e_ in enumerate(EVOL):
    cx = X0 + slot * (i_ + 0.5); bx0, bx1 = cx - bw/2, cx + bw/2
    prev = e_['fonte'] == 'projeção'
    yb = CB
    for k_, v_ in sorted(e_['cartoes'].items(), key=lambda kv: _cs.index(kv[0])):
        hb = CHH * v_ / vmax
        if hb < 1: continue
        c_ = _evc(k_)
        d.rectangle((bx0, yb - hb, bx1, yb), fill=c_[1] if prev else c_[0])
        if prev:
            # listras diagonais na cor cheia por cima do tom escuro
            st = 14; o_ = -hb
            while o_ < bw:
                xa, ya = bx0 + max(o_, 0), yb - max(-o_, 0)
                xb_ = bx0 + min(o_ + hb, bw); yb_ = yb - hb + max(o_ + hb - bw, 0)
                d.line((xa, ya, xb_, yb_), fill=c_[0], width=2); o_ += st
        yb -= hb
    if e_['sem_dados']:
        d.text((cx - d.textlength('sem dados', font=F(20))/2, CB - 40), 'sem dados', font=F(20), fill='#f87171')
    else:
        vt = f'R$ {brl(e_["total"])}'; fv = F(22, True)
        d.text((cx - d.textlength(vt, font=fv)/2, yb - 34), vt, font=fv, fill=VERDE if i_ == EV_CAI else ('white' if e_['tipo'] == 'atual' else ('#94a3b8' if prev else '#e2e8f0')))
        if i_ == EV_CAI:
            tc_ = 'começa a cair'; fc_ = F(20, True); wc_ = d.textlength(tc_, font=fc_)
            d.rounded_rectangle((cx - wc_/2 - 12, yb - 74, cx + wc_/2 + 12, yb - 42), 14, fill='#14532d')
            d.text((cx - wc_/2, yb - 71), tc_, font=fc_, fill=VERDE_L)
    lab = _mes_txt(e_['mes'])
    d.text((cx - d.textlength(lab, font=F(24, e_['tipo'] == 'atual'))/2, CB + 14), lab, font=F(24, e_['tipo'] == 'atual'), fill='white' if e_['tipo'] == 'atual' else '#cbd5e1')
    sub_ = 'mês corrente' if e_['tipo'] == 'atual' else ('previsto' if prev else 'realizado')
    d.text((cx - d.textlength(sub_, font=F(20, e_['tipo'] == 'atual'))/2, CB + 48), sub_, font=F(20, e_['tipo'] == 'atual'), fill='#38bdf8' if e_['tipo'] == 'atual' else '#94a3b8')
    if e_['tipo'] == 'atual' and prev:
        d.text((cx - d.textlength('(previsto)', font=F(18))/2, CB + 72), '(previsto)', font=F(18), fill='#94a3b8')
y = CB + 100 + 60
MK['F1'] = y - 30
# ---- Fatura do próximo mês ----
d.line((60, y-20, W-60, y-20), fill='#273449', width=1)
tit = f'Fatura de {_mes_txt(FP_MES)} · já comprado'
d.text((X0, y), tit, font=F(34, True), fill='white')
d.text((X0 + d.textlength(tit, font=F(34, True)) + 24, y+8), 'o que já está no cartão e cai na fatura do mês seguinte', font=F(24), fill='#94a3b8')
y += 70
FC = [(860, 'Dia a dia'), (1100, 'Assinaturas'), (1340, 'Parcelas*'), (1560, 'Sem detalhe'), (1750, 'Total')]
d.text((X0, y), 'Cartão', font=F(26), fill='#94a3b8')
for x0, h in FC: d.text((x0-d.textlength(h, font=F(26)), y), h, font=F(26), fill='#94a3b8')
y += 46
for i, (c, e) in enumerate(FP.items()):
    if i % 2 == 0: d.rounded_rectangle((60, y-8, W-60, y+44), 14, fill='#273449')
    d.text((X0, y+2), c, font=F(28), fill='white')
    sub_ = ((f'vence {_dm(e["venc"])}' if e['venc'] else '') + (' · fechada' if e['fechada'] is not None else ' · em aberto')).strip(' ·')
    d.text((X0 + d.textlength(c, font=F(28)) + 16, y+7), sub_, font=F(22), fill='#94a3b8')
    dd_ = e['dia'] + e['novas']
    vals = [(f'{brl(dd_)}' if (dd_ >= 1 or not e['dados_incompletos']) else 'sem dados', '#e2e8f0' if dd_ >= 1 or not e['dados_incompletos'] else '#fbbf24'),
            (brl(e['outros']), '#e2e8f0'), (brl(e['parc']), '#e2e8f0'),
            (brl(e['sem_detalhe']) if e['sem_detalhe'] >= 1 else '-', '#fbbf24' if e['sem_detalhe'] >= 1 else '#64748b'),
            (brl(e['total']) + ('' if e['fechada'] is not None else '*'), 'white')]
    for (x0, _), (v, cc) in zip(FC, vals):
        fv = F(28, cc == 'white'); d.text((x0-d.textlength(v, font=fv), y+2), v, font=fv, fill=cc)
    y += 52
d.rounded_rectangle((60, y-8, W-60, y+44), 14, fill='#334155')
d.text((X0, y+2), 'Total', font=F(28, True), fill='white')
_tt = [sum(e['dia'] + e['novas'] for e in FP.values()), sum(e['outros'] for e in FP.values()), sum(e['parc'] for e in FP.values()), sum(e['sem_detalhe'] for e in FP.values()), FP_TOTAL]
for (x0, _), v in zip(FC, _tt):
    s_ = brl(v); d.text((x0-d.textlength(s_, font=F(28, True)), y+2), s_, font=F(28, True), fill='white')
y += 52 + 20
for t_, c_ in FP_LINHAS:
    d.text((X0, y), t_, font=F(22), fill=c_); y += 32
y += 40
MK['G1'] = y - 30
# ---- Fixos do mês ----
pass  # respiro: sem linha no início do bloco
d.text((X0, y), f'Fixos do mês · {MES[ref.month-1]}/{str(ref.year)[2:]}', font=F(34, True), fill='white')
d.text((X0 + d.textlength(f'Fixos do mês · {MES[ref.month-1]}/{str(ref.year)[2:]}', font=F(34, True)) + 24, y+8), 'casa, contas e assinaturas que já vêm todo mês', font=F(24), fill='#94a3b8')
y += 70
CP, CG, CS = 1150, 1400, 1560   # direita Previsto, direita Pago, esquerda status
for x0, h in [(CP, 'Previsto'), (CG, 'Pago')]: d.text((x0-d.textlength(h, font=F(26)), y), h, font=F(26), fill='#94a3b8')
d.text((CS, y), 'Status', font=F(26), fill='#94a3b8'); d.text((X0, y), 'Conta', font=F(26), fill='#94a3b8')
y += 50
SPv = SPg = 0; FALTA = 0
for i, (k, nome, prev, pago) in enumerate(FIX):
    if i % 2 == 0: d.rounded_rectangle((60, y-8, W-60, y+FRH-12), 14, fill='#273449')
    st, bg, fg = status_fixo(prev, pago, k)
    d.text((X0, y+2), nome, font=F(28), fill='white')
    if st == 'a pagar' and prev:
        xn = X0 + d.textlength(nome, font=F(28)) + 18; d.text((xn, y+7), 'ainda não caiu no mês', font=F(22), fill='#94a3b8')
    sub, faltando = sub_fixo(k); fs = F(22); sub_m = sub[0] if isinstance(sub, tuple) else sub
    extras = []
    if faltando: extras.append(('falta: ' + (' e '.join(faltando) if len(faltando) <= 2 else ', '.join(faltando[:-1]) + ' e ' + faltando[-1]), '#d6b26a'))
    if st == 'acima': extras.append((f'R$ {brl(pago - prev)} acima do previsto', '#c98a8a'))
    maxw = W - 80 - X0 - sum(d.textlength('  ·  ' + t, font=fs) for t, _ in extras)
    if isinstance(sub, tuple): sub = sub[0] if d.textlength(sub[0], font=fs) <= maxw else sub[1]   # sem as datas se não couber
    if d.textlength(sub, font=fs) > maxw:   # corta itens do fim e indica quantos ficaram de fora
        partes = sub.split(' · ')
        while len(partes) > 2 and d.textlength(' · '.join(partes) + f' · +{0}', font=fs) > maxw: partes.pop()
        sobra_n = len(sub.split(' · ')) - len(partes); sub = ' · '.join(partes) + (f' · +{sobra_n}' if sobra_n else '')
    xs = X0; d.text((xs, y+44), sub, font=fs, fill='#94a3b8'); xs += d.textlength(sub, font=fs)
    for t, c in extras:
        t = '  ·  ' + t; d.text((xs, y+44), t, font=fs, fill=c); xs += d.textlength(t, font=fs)
    for x0, v in [(CP, brl(prev)), (CG, brl(pago))]: d.text((x0-d.textlength(v, font=F(28)), y+2), v, font=F(28), fill='#e2e8f0')
    tw = d.textlength(st, font=F(22, True)); d.rounded_rectangle((CS, y+2, CS+tw+32, y+38), 18, fill=bg); d.text((CS+16, y+7), st, font=F(22, True), fill=fg)
    MFIX.append(dict(nome=nome, prev=prev, pago=pago, st=st, bg=bg, fg=fg, sub=sub_m, extras=extras))
    SPv += prev; SPg += pago; FALTA += falta_fixo(k, prev, pago)
    y += FRH
y += 6
d.rounded_rectangle((60, y-8, W-60, y+56), 16, fill='#334155')
d.text((X0, y+6), 'Subtotal fixos', font=F(30, True), fill='white')
for x0, v in [(CP, brl(SPv)), (CG, brl(SPg))]: d.text((x0-d.textlength(v, font=F(30, True)), y+6), v, font=F(30, True), fill='white')
t = f'falta R$ {brl(FALTA)}' if FALTA >= 1 else 'tudo pago'
d.text((CS, y+10), t, font=F(24), fill='#cbd5e1')
FALTA_FIX = FALTA
y += 56 + 50
MK['H1'] = y - 30
# ---- Mês completo ----
pass  # respiro: sem linha no início do bloco
renda = renda_real if renda_real > 0 else plano_m.get('renda_prevista', metas.get('renda_base', 0))
rlab = 'recebida na conta' if renda_real > 0 else 'previsto'
FALTA += P_FALTA_MES
saidas = SPg + PPg + TVm; sobra = renda - saidas; cs = '#7c9cc4' if sobra >= 0 else '#ef4444'
d.text((X0, y), f'Mês completo · {MES[ref.month-1]}/{str(ref.year)[2:]}', font=F(34, True), fill='white')
y += 62
cols = [('Renda do mês', f'R$ {brl(renda)}', rlab, '#e2e8f0'), ('Saídas (fixos + parcelas + dia a dia)', f'R$ {brl(saidas)}', f'{brl(SPg)} + {brl(PPg)} + {brl(TVm)}', '#e2e8f0'),
        ('Sobra' if sobra >= 0 else 'Falta', f'R$ {brl(abs(sobra))}', 'renda menos saídas', cs)]
cx = [X0, X0 + 560, X0 + 1180]
for x0, (lab, val, nota, c) in zip(cx, cols):
    d.text((x0, y), lab, font=F(24), fill='#94a3b8'); d.text((x0, y+32), val, font=F(40, True), fill=c); d.text((x0, y+84), nota, font=F(22), fill='#94a3b8')
y += 130
p = saidas / renda if renda else 0; cb = '#7c9cc4' if p <= 0.9 else ('#f59e0b' if p <= 1 else '#ef4444')
d.text((X0, y), 'Saídas vs renda', font=F(28, True), fill='white')
t = f'{p*100:.0f}% da renda'
if FALTA >= 1: t += f' · com o que falta pagar (previsto): {100*(saidas+FALTA)/renda:.0f}%, ' + ('sobra' if renda-saidas-FALTA >= 0 else 'falta') + f' R$ {brl(abs(renda-saidas-FALTA))}'
d.text((W-80-d.textlength(t, font=F(26)), y+2), t, font=F(26), fill=cb)
d.rounded_rectangle((X0, y+48, W-80, y+88), 20, fill='#0f172a')
fw = int((W-80-X0)*min(p, 1))
if fw > 40: d.rounded_rectangle((X0, y+48, X0+fw, y+88), 20, fill=cb)
if FALTA >= 1 and p < 1:
    fw2 = int((W-80-X0)*min((saidas+FALTA)/renda, 1))
    if fw2 > fw: d.rounded_rectangle((X0+fw-20, y+48, X0+fw2, y+88), 20, outline=cb, width=3)
y += 88 + 50
# divisão do gasto do mês por forma de pagamento
vc, vb = fonte['cartao'], fonte['conta']; tot = vc + vb
prox = MES[ref.month % 12]
t = f'{MES[ref.month-1].capitalize()}/{str(ref.year)[2:]}: '
d.text((X0, y), t, font=F(28, True), fill='white'); xx = X0 + d.textlength(t, font=F(28, True))
for txt, col in [(f'R$ {brl(vc)} no cartão (vai pra fatura de {prox})', '#a78bfa'), ('  ·  ', '#94a3b8'), (f'R$ {brl(vb)} na conta (já saiu)', '#60a5fa')]:
    d.text((xx, y+2), txt, font=F(28), fill=col); xx += d.textlength(txt, font=F(28))
by = y + 48; d.rounded_rectangle((X0, by, W-80, by+20), 10, fill='#0f172a')
wc = int((W-80-X0) * (vc/tot if tot else 0))
if wc > 0: d.rounded_rectangle((X0, by, X0+wc, by+20), 10, fill='#8b5cf6')
if wc < W-80-X0: d.rounded_rectangle((X0+wc, by, W-80, by+20), 10, fill='#3b82f6')
ly = by + 34; xx = X0
for txt, col in [(f'Cartão {100*vc/tot:.0f}%' if tot else 'Cartão', '#8b5cf6'), (f'Conta (Pix, débito, boleto) {100*vb/tot:.0f}%' if tot else 'Conta', '#3b82f6')]:
    d.rounded_rectangle((xx, ly+4, xx+18, ly+22), 4, fill=col); xx += 28
    d.text((xx, ly), txt, font=F(22), fill='#cbd5e1'); xx += d.textlength(txt, font=F(22)) + 40
y = ly + 60
# ---- Plano vs realizado ----
d.line((60, y-20, W-60, y-20), fill='#273449', width=1)
y += 10
tit = f'Plano vs realizado · {MES[ref.month-1]}/{str(ref.year)[2:]}'
d.text((X0, y), tit, font=F(34, True), fill='white')
sub_t = 'meta do plano vs o que aconteceu' + (' · mês de base (plano desde 15/10)' if plano_m.get('linha_de_base') else '')
d.text((X0 + d.textlength(tit, font=F(34, True)) + 24, y+8), sub_t, font=F(24), fill='#94a3b8')
y += 66
PC, RC, DC, NC = 900, 1150, 1400, 1450
for x0, h in [(PC, 'Plano'), (RC, 'Realizado'), (DC, 'Diferença')]: d.text((x0-d.textlength(h, font=F(26)), y), h, font=F(26), fill='#94a3b8')
d.text((X0, y), 'Linha', font=F(26), fill='#94a3b8')
y += 46
if plano_m:
    p_fix = plano_m.get('fixos', 0) + plano_m.get('fatura_comprometida', 0) + plano_m.get('assinaturas_digitais', 0); p_flex = plano_m.get('flexiveis', TLm)
    p_ren = plano_m.get('renda_prevista', 0); p_sai = plano_m.get('gasto_total_meta', p_fix + p_flex); p_sal = plano_m.get('saldo_previsto', p_ren - p_sai)
    LIN = [('Renda', p_ren, renda, +1, ''), ('Fixos e parcelas', p_fix, SPg + PPg, -1, (f'falta R$ {brl(FALTA)}' if FALTA >= 1 else 'tudo pago')),
           ('Dia a dia', p_flex, TVm, -1, ''), ('Saídas totais', p_sai, saidas, -1, ''), ('Saldo do mês', p_sal, sobra, +1, 'saldo')]
else:
    LIN = [('Dia a dia (teto)', TLm, TVm, -1, 'sem meta do plano para este mês: compara com os tetos'), ('Fixos e parcelas (previsto)', SPv + PPv, SPg + PPg, -1, '')]
for i, (nm, pv, rv, sinal, nota) in enumerate(LIN):
    if i % 2 == 0: d.rounded_rectangle((60, y-8, W-60, y+50), 14, fill='#273449')
    bold = nota == 'saldo'; fn = F(28, bold)
    d.text((X0, y+2), nm, font=fn, fill='white')
    for x0, v in [(PC, pv), (RC, rv)]:
        t = brl(v); c = ('#ef4444' if v < 0 else '#7c9cc4') if bold else '#e2e8f0'
        d.text((x0-d.textlength(t, font=fn), y+2), t, font=fn, fill=c)
    df = rv - pv; bom = df * sinal >= 0
    t = ('+' if df >= 0.5 else '') + brl(df)
    cd_ = ('#7c9cc4' if bom else '#ef4444') if bold else ('#a9bdd8' if bom else '#c98a8a')
    if abs(df) < 0.5: cd_ = '#94a3b8'
    d.text((DC-d.textlength(t, font=fn), y+2), t, font=fn, fill=cd_)
    if nota and nota != 'saldo': d.text((NC, y+7), nota, font=F(22), fill='#94a3b8')
    elif not nota and abs(df) >= 0.5:
        d.text((NC, y+7), ('acima' if df > 0 else 'abaixo') + (' do plano' if plano_m else ' do teto'), font=F(22), fill='#94a3b8')
    elif bold: d.text((NC, y+7), 'pior que o plano' if df < 0 else 'melhor que o plano', font=F(22), fill='#c98a8a' if df < 0 else '#a9bdd8')
    y += 58
y += 6
if plano_m:
    ex = TVm - p_flex
    l1 = f'O plano previa saldo de R$ {brl(p_sal)} e o mês fechou em R$ {brl(sobra)}.'
    pr = [f'a renda veio R$ {brl(abs(renda - p_ren))} ' + ('acima' if renda >= p_ren else 'abaixo')]
    if abs(SPg + PPg + FALTA - p_fix) < 0.02 * p_fix: pr.append('os fixos ficaram no previsto')
    l2 = ' e '.join(pr) + ('; a diferença veio do dia a dia, ' + f'R$ {brl(ex)} acima dos R$ {brl(p_flex)}.' if ex > 0 else '; o dia a dia ficou dentro do teto.')
    plano_txt = [l1, l2[0].upper() + l2[1:]]
    for tt in (l1, l2[0].upper() + l2[1:]):
        d.text((X0, y), tt, font=F(22), fill='#94a3b8'); y += 32
y += 40
MK['I1'] = y - 10 if CX is not None else y
if CX is not None: y = _cx_draw(d, y + 20)
MK['J1'] = y
y += 40
MK['K1'] = y + 80
msg = 'Verde: conquista (semana ou mês fechado dentro do teto, pago) · Azul acinzentado: dentro, em andamento · Amarelo: perto do limite · Vermelho: estourou'
for _i, _m in enumerate(['Verde: conquista (semana ou mês fechado dentro do teto, pago) · Azul acinzentado: dentro, em andamento',
                         'Amarelo: perto do limite · Vermelho: estourou   |   Fixos: pago, parcial, a pagar, acima']):
    d.text(((W-d.textlength(_m,font=F(24)))/2, y + 38*_i), _m, font=F(24), fill='#94a3b8')
# ---- nova ordem dos blocos (31/10/2026, 23h, aprovada pelo usuário) ----
# Os blocos continuam sendo desenhados e calculados na ordem antiga (os números dependem dessa ordem);
# aqui eles são recortados e colados na ordem nova: semana, mês, categorias, fixos, cartão, mês completo + plano, caixa real, legenda.
A_END = 195
# ---- protótipo "respiro" (31/10/2026): mesmos dados e mesma ordem; cada bloco abre com um número em destaque,
# o respiro entre blocos dobra (com uma linha fina no meio) e a cor só aparece para avisar.
GAP = 110; GAP_IN = 36; HERO_H = 205
def _cor_aviso(gasto, lim):
    p_ = gasto / lim if lim else 0
    return 'white' if p_ <= 0.85 else ('#f59e0b' if p_ <= 1 else '#ef4444')
_MESL = f'{MES[ref.month-1]}/{str(ref.year)[2:]}'
if SEM_A >= 0:
    H_SEM = ('Semana em andamento · ' + f'{ini_s.day:02d}/{ini_s.month:02d} a {fim_s.day:02d}/{fim_s.month:02d}', f'faltam R$ {brl(SEM_A)}',
             f'de R$ {brl(TLs)} da semana' + (f' ({ND_W} dias em {MES[ref.month-1]})' if ND_W < 7 else '') + f' · gasto até agora R$ {brl(TVs)} · {SEM_N} dia' + ('s' if SEM_N != 1 else '') + f' até domingo, uns R$ {brl(SEM_A / SEM_N)} por dia', _cor_aviso(TVs, TLs))
else:
    H_SEM = ('Semana em andamento · ' + f'{ini_s.day:02d}/{ini_s.month:02d} a {fim_s.day:02d}/{fim_s.month:02d}', f'passou R$ {brl(-SEM_A)}',
             f'do teto de R$ {brl(TLs)} da semana · gasto até agora R$ {brl(TVs)} · faltam {SEM_N} dia' + ('s' if SEM_N != 1 else ''), '#ef4444')
_rm = TLm - TVm
H_MES = (f'Mês · {_MESL}', (f'faltam R$ {brl(_rm)}' if _rm >= 0 else f'passou R$ {brl(-_rm)}'),
         f'gasto R$ {brl(TVm)} de R$ {brl(TLm)} no dia a dia · {100*TVm/TLm if TLm else 0:.0f}% usado', _cor_aviso(TVm, TLm))
H_CAT = ('Categorias', f'R$ {brl(TVm)}', f'gasto total nas {len(cats)} categorias · teto do mês R$ {brl(TLm)} · semana R$ {brl(TVs)} de R$ {brl(TLs)}', _cor_aviso(TVm, TLm))
H_FIX = (f'Fixos · {_MESL}', f'R$ {brl(SPv)}', f'previsto no mês · pago R$ {brl(SPg)} · ' + (f'falta R$ {brl(FALTA_FIX)}' if FALTA_FIX >= 1 else 'tudo pago'), 'white')
H_CAR = ('Cartão', f'R$ {brl(FP_TOTAL)}', f'próxima fatura ({_mes_txt(FP_MES)}), já comprado até agora · parcelas de {_MESL} R$ {brl(PPv)}', 'white')
if plano_m:
    H_MC = (f'Mês completo · {_MESL}', f'R$ {brl(p_sal)}', f'saldo do plano · renda R$ {brl(p_ren)} menos saídas previstas R$ {brl(p_sai)} · realizado até agora R$ {brl(sobra)}',
            (VERDE if MES_FECHADO and p_sal > 0 else 'white') if p_sal >= 0 else '#ef4444')
else:
    H_MC = (f'Mês completo · {_MESL}', f'R$ {brl(sobra)}', 'renda menos saídas', (VERDE if MES_FECHADO and sobra > 0 else 'white') if sobra >= 0 else '#ef4444')
H_CX = None
if CX is not None:
    H_CX = (f'Caixa real · {_MESL}', f'R$ {("−" if round(CX["uso_hoje"]) < 0 else "") + brl(abs(CX["uso_hoje"]))}',
            f'saldo de uso em {ref.day:02d}/{ref.month:02d}, sem o colchão', (VERDE if MES_FECHADO and CX['uso_hoje'] > 0 else 'white') if CX['uso_hoje'] >= 0 else '#ef4444')
_ord = [('esp', 40), ('hero', H_SEM), (MK['C1'], MK['D1']), ('esp', GAP_IN), (MK['D1'], MK['E1']),
        ('sep', GAP), ('hero', H_MES), (MK['B1'], MK['C1']),
        ('sep', GAP), ('hero', H_CAT), (A_END, MK['B1']),
        ('sep', GAP), ('hero', H_FIX), (MK['G1'] + 14, MK['H1']),
        ('sep', GAP), ('hero', H_CAR), (MK['E1'] + 20, MK['F1']), ('esp', GAP_IN), (MK['F1'] + 14, MK['G1']),
        ('sep', GAP), ('hero', H_MC), (MK['H1'] + 14, MK['I1'])]
if H_CX: _ord += [('sep', GAP), ('hero', H_CX), (MK['I1'] + 14, MK['J1'])]
_ord += [('sep', GAP), (MK['J1'], MK['K1'])]
def _alt(a_, b_):
    if a_ in ('esp', 'sep'): return b_
    if a_ == 'img': return b_.size[1] // K
    if a_ == 'hero': return HERO_H
    return b_ - a_
_IMG_BASE = img
def _montar(segs, cab=None):
    """Monta um card a partir de trechos (y0, y1) do desenho base, heróis e espaços.
    cab=None: usa o topo original (título 'Orçamento do mês'); cab=(título, subtítulo): cabeçalho curto de parte."""
    topo = A_END if cab is None else 175
    H2 = topo + sum(_alt(a_, b_) for a_, b_ in segs) + 80
    im2 = Image.new('RGB', (W*K, H2*K), '#0f172a')
    d2 = _SD(ImageDraw.Draw(im2)) if a.hd else ImageDraw.Draw(im2)
    d2.rounded_rectangle((30, 30, W-30, H2-30), 36, fill='#1e293b')
    if cab is None:
        im2.paste(_IMG_BASE.crop((0, 0, W*K, A_END*K)), (0, 0))
    else:
        d2.text((X0, 66), cab[0], font=F(44, True), fill='white')
        d2.text((X0, 124), cab[1], font=F(24), fill='#94a3b8')
    yy = topo
    for a_, b_ in segs:
        if a_ == 'esp': yy += b_; continue
        if a_ == 'sep':
            d2.line((60, yy + b_//2 - 10, W-60, yy + b_//2 - 10), fill='#2c3a50', width=1); yy += b_; continue
        if a_ == 'hero':
            rot, num, det, cn = b_
            d2.text((X0, yy), rot.upper(), font=F(24, True), fill='#94a3b8')
            d2.text((X0, yy + 36), num, font=F(68, True), fill=cn)
            d2.text((X0, yy + 122), det, font=F(24), fill='#94a3b8')
            yy += HERO_H; continue
        if a_ == 'img':   # bloco desenhado à parte (tema 03 sintético)
            im2.paste(b_, (0, yy*K)); yy += b_.size[1] // K; continue
        im2.paste(_IMG_BASE.crop((0, a_*K, W*K, b_*K)), (0, yy*K)); yy += b_ - a_
    return im2
img = _montar(_ord); H = img.size[1] // K
img.save(a.out)
# ---- tema 03 sintético (01/11/2026, pedido do usuário): fixos em poucos grupos, só pendências e estouros aparecem um a um.
# Só a imagem 03_fixos.png usa este bloco; o card longo, o mobile e os números (SPv, SPg, FALTA_FIX, MFIX) continuam iguais.
FIX_GRUPOS = [('Moradia', 'financiamento da casa', ['Financiamento da casa']),
              ('Contas da casa', 'mesada, água, luz e gás', ['Esposa (mesada da casa)', 'Água, luz e gás']),
              ('Serviços, carro e cartão', perfil.rotulo('rotulo_servicos_subtitulo', 'internet, telefone, proteção do carro, contador, anuidade'), [CHAVE_FIX, 'Assinaturas e serviços fixos (cartão)']),
              ('Assinaturas', 'apps e IA', ['Assinaturas'])]
FIX_CURTO = {'Financiamento da casa': 'prestação', 'Esposa (mesada da casa)': 'mesada', 'Água, luz e gás': 'água, luz e gás',
             CHAVE_FIX: perfil.rotulo('rotulo_contas_fixas_resumo', 'internet, telefone e carro'), 'Assinaturas e serviços fixos (cartão)': 'contador, TIM e anuidade',
             'Assinaturas': 'assinaturas de apps e IA', 'Juros, multas e IOF': 'juros, multas e IOF'}
def _vencimentos_mes():
    """Vencimentos conhecidos do mês (vencimentos_mes.json) + se já foi pago.
    12/12/2026: detecção corrigida.
    - débito na conta com o mesmo valor (±R$ 0,50), como antes;
    - item com 'descricao_rx' (ex.: prestação da casa, 'DEBITO PRESTACAO HAB'): débito cuja descrição casa com a regex
      e valor dentro da tolerância ('tolerancia', fração; padrão 5%), entre 10 dias antes e 10 dias depois do vencimento.
      Antes uma prestação paga um dia antes do vencimento aparecia como atrasada;
    - fatura ('fatura': true): pagamento visto do lado do cartão (PAGTO/PAGAMENTO RECEBIDO...) perto do vencimento;
    - pagamentos_confirmados.json (e-mail do emissor), combinando cartão + vencimento.
    Quando pago, 'valor_pago' guarda o valor real debitado. 'dados_ate' = último lançamento de conta no extrato."""
    try: J = json.load(open(caminhos.plano('vencimentos_mes.json')))
    except Exception: return [], [], None
    itens = J.get(mref, [])
    venc_ = (J.get('_vencidas') or {}).get(mref, [])
    deb = []; cpag = []; ate = None
    try:
        import csv as _c, glob as _g
        arq = sorted(_g.glob(os.path.join(caminhos.EXTRATOS_PLUGGY, '*', 'transactions_12m.csv')))[-1]
        for r_ in _c.DictReader(open(arq)):
            tipo_ = r_['account_type'].upper(); amt_ = float(r_['amount'])
            if tipo_.startswith('BANK') or 'CAIXA BANK' in r_['account_name'].upper():
                if amt_ < 0: deb.append((r_['date'][:10], -amt_, r_['description'] or ''))
                ate = max(ate or '', r_['date'][:10])
            elif tipo_ == 'CREDIT' and amt_ < 0 and re.search(r'PAGAMENTO RECEBIDO|PAGTO|PGTO|DEB EM C/C|DEB AUT', (r_['description'] or '').upper()):
                cpag.append((r_['account_name'].upper(), r_['date'][:10], -amt_))
    except Exception: pass
    try: pcf = json.load(open(caminhos.plano('pagamentos_confirmados.json')))['pagamentos']
    except Exception: pcf = []
    out = []
    for it in sorted(itens, key=lambda i_: i_['data']):
        dv_ = dt.date.fromisoformat(it['data'])
        v0 = (dv_ - dt.timedelta(days=10)).isoformat(); v1 = (dv_ + dt.timedelta(days=10)).isoformat()
        pago = False; vpago = None; dpag = None
        exato = [(d_, v_) for d_, v_, _ in deb if abs(v_ - it['valor']) <= 0.5 and d_ >= v0]
        if exato: pago = True; dpag, vpago = sorted(exato)[0]
        rx_ = it.get('descricao_rx') or (r'PRESTA[CÇ][AÃ]O' if re.search(r'PRESTA[CÇ]', it['nome'].upper()) else None)   # prestação da casa: vale também nos próximos meses
        if not pago and rx_:
            tol_ = float(it.get('tolerancia', 0.05))
            c_ = [(abs((dt.date.fromisoformat(d_) - dv_).days), d_, v_) for d_, v_, ds_ in deb
                  if v0 <= d_ <= v1 and re.search(rx_, ds_.upper()) and abs(v_ - it['valor']) <= tol_ * it['valor']]
            if c_: _, dpag, vpago = sorted(c_)[0]; pago = True
        if not pago and it.get('fatura') and it.get('cartao'):
            c_ = [(d_, v_) for a_, d_, v_ in cpag if it['cartao'].upper() in a_ and v0 <= d_ <= (dv_ + dt.timedelta(days=12)).isoformat()]
            if c_ and sum(v_ for _, v_ in c_) >= it['valor'] - 1: pago = True; dpag = sorted(c_)[0][0]; vpago = round(sum(v_ for _, v_ in c_), 2)
        if not pago:
            c_ = [p_ for p_ in pcf if p_['vencimento'] == it['data'] and (abs(p_['valor'] - it['valor']) <= 0.5 or (it.get('cartao') and p_.get('cartao') == it['cartao']))]
            if c_: pago = True; dpag = c_[0].get('data_pagamento'); vpago = float(c_[0]['valor'])
        out.append(dict(it, pago=pago, valor_pago=vpago, data_pagamento=dpag))
    return out, venc_, ate
VENC, VENCIDAS, VENC_ATE = _vencimentos_mes()
def _fixos_sintetico():
    ja = {k_ for _, _, ks in FIX_GRUPOS for k_ in ks}
    grupos = [(g, sub, [f_ for f_ in FIX if f_[0] in ks]) for g, sub, ks in FIX_GRUPOS]
    resto = [f_ for f_ in FIX if f_[0] not in ja]
    if resto: grupos.append(('Outros', ', '.join(FIX_CURTO.get(f_[0], f_[1].lower()) for f_ in resto), resto))
    grupos = [g_ for g_ in grupos if g_[2]]
    LG = []; PEND = []; FORA = []
    for g, sub, its in grupos:
        pv = sum(f_[2] for f_ in its); pg = sum(f_[3] for f_ in its); fl = sum(falta_fixo(f_[0], f_[2], f_[3]) for f_ in its)
        sts = [status_fixo(f_[2], f_[3], f_[0])[0] for f_ in its]
        st = 'acima' if 'acima' in sts else 'pago' if all(x_ == 'pago' for x_ in sts) else 'a pagar' if all(x_ == 'a pagar' for x_ in sts) else 'parcial'
        LG.append((g, sub, pv, pg, fl, st))
        for k_, nome_, pv_, pg_ in its:
            if status_fixo(pv_, pg_, k_)[0] == 'acima': FORA.append(f'{FIX_CURTO.get(k_, nome_.lower())} +R$ {brl(pg_ - pv_)}')
            if k_ in QUITADO: continue
            falt = sub_fixo(k_)[1]
            if k_ == 'Assinaturas' and falt: PEND.append(f'{len(falt)} assinatura' + ('s' if len(falt) > 1 else '') + f' ({", ".join(falt)})')
            elif falt: PEND += falt
            elif pv_ - pg_ >= 1 and not CONTAS_FIXAS.get(k_): PEND.append(nome_.lower())
    # O total do card é fixos + parcelas do cartão (mesmo número de "Fixos e parcelas" do 05_mes_completo)
    LG.append(('Parcelas do cartão', 'compras parceladas antigas, já dentro das faturas', PPv, PPg, P_FALTA_MES, status_fixo(PPv, PPg)[0]))
    if P_FALTA_MES >= 1: PEND.append('parcelas do cartão')
    TPv, TPg, TFl = SPv + PPv, SPg + PPg, FALTA
    STC = {'a pagar': ('#475569', '#e2e8f0'), 'pago': ('#14532d', '#bbf7d0'), 'parcial': ('#78350f', '#fde68a'), 'acima': ('#7f1d1d', '#fecaca')}
    HF = 2000
    imf = Image.new('RGB', (W*K, HF*K), '#0f172a')
    df = _SD(ImageDraw.Draw(imf)) if a.hd else ImageDraw.Draw(imf)
    df.rectangle((30, 0, W - 30, HF), fill='#1e293b')   # mesmo fundo do card, sem invadir a margem
    y = 0; tudo = TFl < 1
    # destaque: dois números grandes
    d2c = 980
    df.text((X0, y), f'FIXOS E PARCELAS · {_MESL.upper()}', font=F(24, True), fill='#94a3b8')
    df.text((d2c, y), 'FALTA PAGAR', font=F(24, True), fill='#94a3b8')
    df.text((X0, y + 36), f'R$ {brl(TPv)}', font=F(68, True), fill='white')
    if tudo:
        df.text((d2c, y + 36), 'R$ 0', font=F(68, True), fill='white')
        tw = df.textlength('R$ 0', font=F(68, True)); df.rounded_rectangle((d2c + tw + 24, y + 62, d2c + tw + 24 + df.textlength('pago', font=F(24, True)) + 36, y + 104), 20, fill=STC['pago'][0])
        df.text((d2c + tw + 42, y + 68), 'pago', font=F(24, True), fill=STC['pago'][1])
    else:
        df.text((d2c, y + 36), f'R$ {brl(TFl)}', font=F(68, True), fill='white')
    y += 136
    pc_r = TPg / TPv if TPv else 0; pc = min(pc_r, 1)
    df.text((X0, y), f'só faltam R$ {brl(TFl)} · pago R$ {brl(TPg)} de R$ {brl(TPv)} ({pc_r*100:.0f}%) · previsto do plano' + (f' · pagamentos conferidos no extrato até {VENC_ATE[8:10]}/{VENC_ATE[5:7]}' if VENC_ATE else ''), font=F(24), fill='#94a3b8')
    y += 44
    df.rounded_rectangle((X0, y, W - 80, y + 22), 11, fill='#0f172a')
    if pc > 0: df.rounded_rectangle((X0, y, X0 + max((W - 80 - X0) * pc, 22), y + 22), 11, fill='#22c55e' if tudo else '#7c9cc4')
    y += 22 + 64
    # tabela por grupo, uma linha cada
    CPv, CPg, CFl, CSt = 1060, 1260, 1460, 1540
    df.text((X0, y), 'Grupo', font=F(26), fill='#94a3b8')
    for x0, h in [(CPv, 'Previsto'), (CPg, 'Pago'), (CFl, 'Falta')]: df.text((x0 - df.textlength(h, font=F(26)), y), h, font=F(26), fill='#94a3b8')
    y += 48
    for i, (g, sub, pv, pg, fl, st) in enumerate(LG):
        if i % 2 == 0: df.rounded_rectangle((60, y - 10, W - 60, y + 48), 14, fill='#273449')
        df.text((X0, y), g, font=F(28), fill='white')
        df.text((X0 + df.textlength(g, font=F(28)) + 16, y + 6), sub, font=F(22), fill='#94a3b8')
        for x0, v in [(CPv, brl(pv)), (CPg, brl(pg)), (CFl, brl(fl))]: df.text((x0 - df.textlength(v, font=F(28)), y), v, font=F(28), fill='#e2e8f0')
        bg, fg = STC[st]; tw = df.textlength(st, font=F(22, True))
        df.rounded_rectangle((CSt, y, CSt + tw + 32, y + 36), 18, fill=bg); df.text((CSt + 16, y + 5), st, font=F(22, True), fill=fg)
        y += 64
    y += 4
    df.rounded_rectangle((60, y - 8, W - 60, y + 52), 16, fill='#334155')
    df.text((X0, y + 4), 'Total', font=F(30, True), fill='white')
    for x0, v in [(CPv, brl(TPv)), (CPg, brl(TPg)), (CFl, brl(TFl))]: df.text((x0 - df.textlength(v, font=F(30, True)), y + 4), v, font=F(30, True), fill='white')
    y += 52 + 40
    # só o que falta e o que passou do previsto aparece item a item
    def _para(lab, itens, cor):
        nonlocal y
        if not itens: return
        txt = (' e '.join(itens) if len(itens) <= 2 else ', '.join(itens[:-1]) + ' e ' + itens[-1]) + '.'
        fl_ = F(24); larg = W - 80 - X0; pal = (lab + ' ' + txt).split(' '); lin = ['']
        for w_ in pal:
            t_ = (lin[-1] + ' ' + w_).strip()
            if df.textlength(t_, font=fl_) <= larg: lin[-1] = t_
            else: lin.append(w_)
        for j_, l_ in enumerate(lin[:3]):
            if j_ == 0:
                df.text((X0, y), lab, font=F(24, True), fill='white'); df.text((X0 + df.textlength(lab + ' ', font=F(24, True)), y), l_[len(lab):].strip(), font=fl_, fill=cor)
            else: df.text((X0, y), l_, font=fl_, fill=cor)
            y += 36
        y += 10
    _para('Ainda a pagar:', PEND, '#cbd5e1')
    _para('Acima do previsto:', FORA, '#c98a8a')
    if VENC:
        y += 6
        df.line((60, y, W - 60, y), fill='#273449', width=1); y += 34
        df.text((X0, y), 'Vencimentos de ' + _MESL, font=F(30, True), fill='white')
        df.text((X0 + df.textlength('Vencimentos de ' + _MESL, font=F(30, True)) + 20, y + 7), 'contas já com data e valor (cartão estimado = fatura ainda aberta)', font=F(22), fill='#94a3b8')
        y += 58
        CVV = 1320
        for i, it in enumerate(VENC):
            if i % 2 == 0: df.rounded_rectangle((60, y - 8, W - 60, y + 52), 14, fill='#273449')
            dd_ = it['data']; hoje = dd_ == ref.isoformat(); atras = dd_ < ref.isoformat() and not it['pago']
            df.text((X0, y + 4), f'{dd_[8:10]}/{dd_[5:7]}', font=F(26, True), fill='white')
            df.text((X0 + 110, y + 4), it['nome'], font=F(28), fill='white')
            xs_ = X0 + 110 + df.textlength(it['nome'], font=F(28)) + 16
            df.text((xs_, y + 9), it['forma'], font=F(21), fill='#94a3b8')
            _vp = it['valor_pago'] if (it['pago'] and it.get('valor_pago') is not None) else it['valor']   # 12/12: pago mostra o valor real
            v_ = ('~' if (it['estimado'] and not it['pago']) else '') + 'R$ ' + (f"{_vp:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.'))
            df.text((CVV - df.textlength(v_, font=F(28)), y + 4), v_, font=F(28), fill='#e2e8f0')
            # 12/12/2026: vencido mas o extrato ainda não cobre o dia do vencimento -> 'sem baixa nos dados' (neutro), não 'atrasado'
            sem_baixa = atras and bool(VENC_ATE) and dd_ > VENC_ATE
            if it['pago']: tag, tbg, tfg = 'pago', STC['pago'][0], STC['pago'][1]
            elif sem_baixa: tag, tbg, tfg = 'sem baixa nos dados', '#475569', '#e2e8f0'
            elif atras: tag, tbg, tfg = 'atrasado', STC['acima'][0], STC['acima'][1]
            elif hoje: tag, tbg, tfg = 'vence hoje', '#78350f', '#fde68a'
            elif it['estimado']: tag, tbg, tfg = 'estimado', '#475569', '#e2e8f0'
            else: tag, tbg, tfg = 'a pagar', '#475569', '#e2e8f0'
            tw = df.textlength(tag, font=F(22, True)); df.rounded_rectangle((CVV + 40, y + 2, CVV + 40 + tw + 32, y + 38), 18, fill=tbg); df.text((CVV + 56, y + 7), tag, font=F(22, True), fill=tfg)
            y += 62
        y += 6
        for t_, c_ in [(f'Sem pagamento encontrado no extrato até {VENC_ATE[8:10]}/{VENC_ATE[5:7]}; o que vence hoje ou foi pago hoje só aparece amanhã.' if VENC_ATE and not any(i_['pago'] for i_ in VENC) else 'Pagamentos conferidos no extrato Pluggy.', '#94a3b8'),
                       ('As faturas já incluem as parcelas do cartão e compras de novembro, por isso esta lista não soma com o total acima.', '#94a3b8')] + \
                      [(f"Vencida: {v_['nome']} R$ {brl(v_['valor'])} ({v_['data'][8:10]}/{v_['data'][5:7]}), {v_['obs']}.", '#c98a8a') for v_ in VENCIDAS]:
            df.text((X0, y), t_, font=F(22), fill=c_); y += 34
    y += 10
    return imf.crop((0, 0, W*K, y*K)), LG, PEND, FORA
IM_FIX03, FIX03_GRUPOS, FIX03_PEND, FIX03_FORA = _fixos_sintetico()
def _rodape_impostos_empresa(im_):
    """12/12/2026 (usuário): impostos da empresa pagos pela Nu Empresas são exceção, fora do dia a dia.
    Linha discreta no rodapé do 02_categorias (abaixo da legenda de cores), fora das barras e dos totais."""
    try: imp_ = motor.impostos_empresa(ini_m.isoformat(), ref.isoformat())
    except Exception: imp_ = []
    if not imp_: return im_
    tot_ = sum(x_['valor'] for x_ in imp_)
    tipos_ = []
    for x_ in imp_:
        t_ = x_['recebedor'].split(' (')[0]
        if t_ not in tipos_: tipos_.append(t_)
    datas_ = sorted({x_['data'] for x_ in imp_})
    quando_ = ', '.join(f"{d_[8:10]}/{d_[5:7]}" for d_ in datas_)
    txt_ = f"Fora do dia a dia (exceção): impostos da empresa pagos pela Nu Empresas R$ {brl(tot_)} ({' e '.join(tipos_)}, {quando_})"
    extra_ = 44 * K
    Wd_, Hd_ = im_.size
    im2_ = Image.new('RGB', (Wd_, Hd_ + extra_), '#0f172a')
    # tudo menos a faixa de baixo (borda inferior do painel + margem) fica igual; a faixa de baixo desce
    faixa_ = 40 * K   # dentro do painel, abaixo da legenda (painel termina 30 px acima do fim da imagem)
    im2_.paste(im_.crop((0, 0, Wd_, Hd_ - faixa_)), (0, 0))
    im2_.paste(im_.crop((0, Hd_ - faixa_, Wd_, Hd_)), (0, Hd_ - faixa_ + extra_))
    ImageDraw.Draw(im2_).rectangle((31 * K, Hd_ - faixa_ - 2, Wd_ - 31 * K, Hd_ - faixa_ + extra_ + 2), fill='#1e293b')
    dd_ = _SD(ImageDraw.Draw(im2_)) if a.hd else ImageDraw.Draw(im2_)
    yy_ = (Hd_ - faixa_) // K + 6
    dd_.text(((W - dd_.textlength(txt_, font=F(22))) / 2, yy_), txt_, font=F(22), fill='#94a3b8')
    return im2_
PARTES = []
if a.partes:
    # Uma imagem por tema, usando as mesmas coordenadas de desenho (MK) do card longo; nenhum corte por pixel.
    os.makedirs(a.partes, exist_ok=True)
    _MESES_EXT = ['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro']
    _LEG = [('sep', GAP), (MK['J1'], MK['K1'])]
    # 09/11/2026: usuário pediu os gráficos de consumo total semanal e mensal (do 01_semana_e_mes)
    # no topo do primeiro card diário (02_categorias). O 01 continua igual; o 03_fixos não muda.
    _temas = [('01_semana_e_mes', 'Semana e mês', [('hero', H_SEM), (MK['C1'], MK['D1']), ('esp', GAP_IN), (MK['D1'], MK['E1']),
                                                  ('sep', GAP), ('hero', H_MES), (MK['B1'], MK['C1'])]),
              ('02_categorias', 'Semana, mês e categorias',
               [('hero', H_SEM), (MK['C1'], MK['D1']), ('esp', GAP_IN), (MK['D1'], MK['E1']),
                ('sep', GAP), ('hero', H_MES), (MK['B1'], MK['C1']),
                ('sep', GAP), ('hero', H_CAT), (A_END, MK['B1'])]),
              ('03_fixos', 'Fixos', [('img', IM_FIX03)]),   # versão sintética (01/11/2026)
              ('04_cartao', 'Cartão', [('hero', H_CAR), (MK['E1'] + 20, MK['F1']), ('esp', GAP_IN), (MK['F1'] + 14, MK['G1'])]),
              ('05_mes_completo', 'Mês completo e plano', [('hero', H_MC), (MK['H1'] + 14, MK['I1'])])]
    if H_CX: _temas.append(('06_caixa_real', 'Caixa real', [('hero', H_CX), (MK['I1'] + 14, MK['J1'])]))
    for i_, (arq, tit, segs) in enumerate(_temas, 1):
        cab = (f'Orçamento de {_MESES_EXT[ref.month-1]} · {tit}',
               f'parte {i_} de {len(_temas)} · valores em R$ · atualizado em {ref.day:02d}/{ref.month:02d}')
        im_ = _montar([('esp', 30)] + segs + _LEG, cab)
        if arq == '02_categorias': im_ = _rodape_impostos_empresa(im_)   # 12/12/2026: exceção, mostrada à parte
        cam = os.path.join(a.partes, arq + '.png'); im_.save(cam)
        PARTES.append(dict(arquivo=cam, tema=tit, largura=im_.size[0], altura=im_.size[1]))
mob = None
if a.mobile:
    import mobile
    tsaid = f'{p*100:.0f}% da renda' + (f'; com o que falta pagar (previsto): {100*(saidas+FALTA)/renda:.0f}%, ' + ('sobra' if renda-saidas-FALTA >= 0 else 'falta') + f' R$ {brl(abs(renda-saidas-FALTA))}' if FALTA >= 1 else '')
    R = dict(regime_sem=REGIME_SEM, plano_oficial=(metas.get('plano_oficial') or {}).get('nome'), ref=ref, semana_txt=f'{ini_s.day:02d}/{ini_s.month:02d} a {fim_s.day:02d}/{fim_s.month:02d}', cats=MCATS, TLm=TLm, TVm=TVm, TLs=TLs, TVs=TVs,
             fixos=MFIX + [dict(nome='Parcelas do cartão', prev=PPv, pago=PPg, st=P_ST[0], bg=P_ST[1], fg=P_ST[2],
                               sub=f'{len(PARC)} parcelas · faltam R$ {brl(P_FALTA_MES + P_FALTA_DEPOIS)} no total, a última em {_mes_txt(P_FIM)}', extras=[])],
             SPv=SPv + PPv, SPg=SPg + PPg, falta_txt=(f'falta R$ {brl(FALTA)}' if FALTA >= 1 else 'tudo pago'), cols=cols,
             p_saidas=p, p_saidas_prev=((saidas+FALTA)/renda if FALTA >= 1 and renda else None), saidas_txt=tsaid,
             forma_tit=f'{MES[ref.month-1].capitalize()}/{str(ref.year)[2:]} no dia a dia', vc=vc, vb=vb,
             forma_cartao=f'R$ {brl(vc)} no cartão (vai pra fatura de {prox})', forma_conta=f'R$ {brl(vb)} na conta (já saiu)',
             forma_leg=(f'Cartão {100*vc/tot:.0f}% · Conta (Pix, débito, boleto) {100*vb/tot:.0f}%' if tot else ''),
             plano_sub=sub_t, LIN=LIN, tem_plano=bool(plano_m), plano_txt=(plano_txt if plano_m else []))
    mob = mobile.orcamento(R, a.mobile_dir)
print(json.dumps(dict(ref=str(ref), partes=PARTES, semanas_mes=[dict(ini=str(s_['ini']), fim=str(s_['fim']), dias=s_['dias'], gasto=s_['gasto'], teto=s_['teto'], atual=s_['atual'], futura=s_['futura']) for s_ in SEMS], mobile=mob, mes=round(TVm,2), semana=round(TVs,2), cartao=round(vc,2), conta=round(vb,2), fixos=[dict(conta=n, previsto=round(pv,2), pago=pg, status=status_fixo(pv,pg,k)[0]) for k,n,pv,pg in FIX], quitados=sorted(QUITADO),
 parcelas_evolucao=EVOL,
 ritmo_mes=dict(dia=RIT_DIA, dias_mes=dim, no_ritmo_ate=round(RIT_Z, 2), gasto=round(TVm, 2), diferenca=round(RIT_W, 2), situacao='abaixo' if RIT_W >= 0 else 'acima'),
 semana_por_dia=dict(ini=str(ini_s), fim=str(fim_s), conta_desde=str(ini_w), dias_no_mes=ND_W, teto=round(TLs, 2), gasto=round(TVs, 2), dias_restantes=SEM_N, falta=round(SEM_A, 2), por_dia=round(SEM_A / SEM_N, 2) if SEM_A >= 0 else None, passou=round(-SEM_A, 2) if SEM_A < 0 else 0),
 caixa_real=(dict(CX, abertura=dict(CX_ABRE), comprometido_det=CX_COMP, a_pagar_det=CX_APAGAR) if CX is not None else None),
 fatura_proximo_mes=dict(mes=FP_MES, total=FP_TOTAL, cartoes=FP, notas=[t_ for t_, _ in FP_NOTAS]),
 parcelas=dict(previsto=round(PPv,2), pago=PPg, falta_mes=round(P_FALTA_MES,2), falta_depois=P_FALTA_DEPOIS, falta_total=round(P_FALTA_MES+P_FALTA_DEPOIS,2), proximo_mes=P_PROX, fim=P_FIM, fonte=PARC_FONTE, n=len(PARC),
               maiores=[dict(nome=p_['nome'], cartao=p_['cartao'], valor=p_['valor'], parcela=f"{p_['n']}/{p_['N']}", faltam=p_['rest'], ultima=p_['fim']) for p_ in PARC[:NPT]]),
 dia_a_dia=[dict(categoria=k, teto=tetos[k], gasto=round(gm[k],2)) for k in cats],
 fixos_previsto=round(SPv+PPv,2), fixos_pago=round(SPg+PPg,2), fixos_sem_parcelas_pago=round(SPg,2), falta_pagar=round(FALTA,2), renda=round(renda,2), renda_fonte=rlab, saidas=round(saidas,2), sobra=round(sobra,2)), ensure_ascii=False, indent=1))
