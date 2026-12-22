"""Prévia da 1a tela reorganizada do Painel financeiro (PNG 1080 px). Só leitura; dados de painel_dados.py."""
import os, sys, re, json, datetime as dt, calendar
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
_sys.path.insert(0, _os.path.join(caminhos.SCRIPTS, 'plano'))
import painel_dados, mobile as m
from mobile import F, brl, Cv, X0, XR, CW, WHITE, TXT, GREY, LIGHT, GREEN, AMBER, RED, SOFTRED, PURPLE, ROW, ROW2

REF = sys.argv[1] if len(sys.argv) > 1 else '2026-10-31'
J = painel_dados.dados(REF); R = J['orcamento']; ME = J['metas']
ref = dt.date.fromisoformat(REF); ndias = calendar.monthrange(ref.year, ref.month)[1]
mm = f'{m.MES[ref.month-1]}/{str(ref.year)[2:]}'; ml = m.MESL[ref.month-1]
plano_m = ME['meses'][ref.strftime('%Y-%m')]
renda_prev = plano_m['renda_prevista']; fixos_plan = R['SPv']; dia = R['TVm']; lim_dia = R['TLm']
sobra_plan = renda_prev - fixos_plan - dia
sobra_real = R['LIN'][4][2]; renda_real = R['LIN'][0][2]; fixos_pagos = R['SPg']
dias_rest = ndias - ref.day
ini_s = ref - dt.timedelta(days=ref.weekday()); dia_sem = ref.weekday() + 1
lim_s, gasto_s = R['TLs'], R['TVs']
pct = lambda a, b: round(a / b * 100) if b else 0
out = {}


# 0) Caixa do mês (o que sai e entra nas contas no mês do calendário)
import motor
mref = ref.strftime('%Y-%m'); mprox = motor._addm(mref, 1)
ini_m = ref.replace(day=1).isoformat()
L, renda_l = motor.gastos(ini_m, ref.isoformat())
banco_l = [x for x in L if x['mes'] == mref and not x['origem'].startswith('Cartão')]
cart_l = [x for x in L if x['mes'] == mref and x['origem'].startswith('Cartão')]
FIXC = set(motor.FIXAS)
fix_conta = sum(x['valor'] for x in banco_l if x['cat_plano'] in FIXC)
jur_conta = sum(x['valor'] for x in banco_l if x['cat_plano'] == 'Juros, multas e IOF')
dia_conta = sum(x['valor'] for x in banco_l) - fix_conta - jur_conta
cart_mes = sum(x['valor'] for x in cart_l)
entr = sum(r['valor'] for r in renda_l if r['mes'] == mref)
ST_ = json.load(open(caminhos.plano('status_atual.json')))
NOME = {}
fpag = [(NOME.get(f['cartao'], f['cartao']), f['valor'], f['data_pagamento']) for f in ST_['faturas_do_mes']
        if f.get('situacao') == 'pago' and str(f.get('data_pagamento', ''))[:7] == mref]
fat_out = sum(v for _, v, _ in fpag)
liq_out = entr - fat_out - fix_conta - dia_conta - jur_conta
# novembro (previsão)
SD = J['saude']['C']; COL = J['saude']['D']['colchao']
# Regra única (usuário, 01/11/2026): dia a dia = Bradesco conta, Caixa poupança <final A>, Caixa conta corrente;
# colchão = Caixinhas PJ (Guardado no Nubank), Nu Empresas, Caixa poupança <final B>. O saldo de uso é só o dia a dia.
# (Antes o Guardado no Nubank entrava no uso por engano, porque o filtro era nome começando com "Nu".)
COL_USO = [c for c in COL if c.get('grupo', 'dia') == 'dia']
COL_RES = [c for c in COL if c.get('grupo') == 'colchao']
uso = sum(c['valor'] for c in COL_USO)
colchao_res = sum(c['valor'] for c in COL_RES)
nu_atual = sum(c['valor'] for c in COL if c['nome'].startswith('Nu'))
# "colchao" aqui = todas as contas que têm saldo de abertura em ABRE (sem as Caixinhas), para conferir o caixa do mês
colchao = sum(c['valor'] for c in COL if c['nome'] != 'Guardado no Nubank')
renda_n = SD['renda']; fat_n = SD['total_faturas']; fix_n = SD['total_fixos']
quota = dia_conta / dia if dia else 0            # parte do dia a dia que saiu pela conta em outubro
# 31/10: plano oficial = Agressivo; em novembro o limite do dia a dia é o do plano novo (R$ 4.290), não o de outubro
lim_nov = sum(motor.tetos_flex_mes(ME, mprox).values())
dia_n = lim_nov * quota
PO = ME.get('plano_oficial') or {}; TETO_SEM_NOVO = PO.get('teto_semanal', 1000)
VIG_SEM = dt.date.fromisoformat(PO.get('semana_vigente_desde', '2026-11-02'))
TF_ = ME['tetos_fixos']
def _tf(rx): return next((v for k, v in TF_.items() if re.search(rx, k)), 0)
liq_n = renda_n - fat_n - fix_n - dia_n
NOME2 = {}   # apelidos do perfil já são os nomes curtos
fnov = sorted([(NOME2.get(f['cartao'], f['cartao']), f['valor'], f['venc'], f['tipo']) for f in SD['faturas']], key=lambda t: t[2])
# saldos de abertura em 01/10 (só leitura): saldo atual menos os lançamentos de outubro; Nu pelo "Saldo inicial" do 1º extrato
import sqlite3, subprocess, glob, collections
DB = sqlite3.connect(f'file:{caminhos.DB}?mode=ro', uri=True)
def _acc(aid):
    bal = DB.execute('select balance_cents from accounts where account_id=?', (aid,)).fetchone()[0] / 100
    mov = DB.execute("select coalesce(sum(amount_cents),0) from transactions where account_id=? and status!='PENDING' and date between ? and ?",
                     (aid, ini_m, ref.isoformat())).fetchone()[0] / 100
    return bal, mov
# Contas pelo perfil: cada conta bancária recebe apelido e grupo (dia_a_dia ou colchao).
_CONTAS_P = perfil.contas_banco(DB)
_ABERTURAS = []
for _cb in _CONTAS_P:
    try: _b, _m = _acc(_cb['id'])
    except Exception: continue
    _ABERTURAS.append((_cb['apelido'], _b - _m, _cb['grupo']))
NUD = os.path.join(caminhos.NUBANK, 'extratos') + '/'
_pdfs = sorted(glob.glob(NUD + '*.pdf'))
nu_ini, nu_ini_d = 0.0, ''
if _pdfs:
    nu_pdf = _pdfs[0]
    _t = subprocess.run(['pdftotext', '-layout', nu_pdf, '-'], capture_output=True, text=True).stdout
    _mi = re.search(r'Saldo inicial\s+([\d.]+,\d\d)', _t)
    if _mi: nu_ini = float(_mi.group(1).replace('.', '').replace(',', '.'))
    _md = re.search(r'(\d{4})-(\d{2})-(\d{2})-\d{4}-\d{2}-\d{2}\.pdf$', nu_pdf)
    if _md: nu_ini_d = f'{_md.group(3)}/{_md.group(2)}'
import csv as _csv
nu_saidas = []
for f_ in sorted(glob.glob(NUD + '*.csv')):
    for r_ in _csv.DictReader(open(f_, encoding='utf-8')):
        d_ = r_['Data']; iso = f'{d_[6:10]}-{d_[3:5]}-{d_[0:2]}'
        if iso[:7] == mref and float(r_['Valor']) < 0: nu_saidas.append((iso, -float(r_['Valor']), r_['Descrição']))
nu_sai_t = sum(v for _, v, _ in nu_saidas)
nu_rend = nu_atual - nu_ini + nu_sai_t
_nuL = [x for x in L if x['origem'] == 'Banco Nu Empresas Pix' and x['mes'] == mref]
nu_fix = sum(x['valor'] for x in _nuL if x['cat_plano'] in set(motor.FIXAS)); nu_dia = sum(x['valor'] for x in _nuL if x['cat_plano'] not in set(motor.FIXAS))
nu_fat = nu_sai_t - nu_fix - nu_dia
ABRE = [(n, v) for n, v, g in _ABERTURAS]
ABRE_COLCHAO = {n for n, v, g in _ABERTURAS if g == 'colchao'}
if perfil.get('conta_pj.ativa', False):
    _npj = perfil.nome('conta_pj', 'Conta PJ') + (f' (em {nu_ini_d})' if nu_ini_d else '')
    ABRE.append((_npj, nu_ini))
    if perfil.get('conta_pj.grupo', 'colchao') == 'colchao': ABRE_COLCHAO.add(_npj)
ABRE_USO = [(n, v) for n, v in ABRE if n not in ABRE_COLCHAO]   # abertura só das contas do dia a dia (usado pelo respiro)
saldo_ini = sum(v for _, v in ABRE)
fim_calc = saldo_ini + liq_out
dif_fim = colchao - fim_calc
J_ = lambda xs: '\u00a0· '.join(t.replace(' ', '\u00a0') for t in xs)
ddm = lambda iso: f'{iso[8:10]}/{iso[5:7]}'
sg = lambda v: ('−' if v < 0 else '') + brl(abs(v))
nu_ate = next((c['nota'] for c in COL if c['nome'].startswith('Nu')), '')
c0 = Cv()
c0.h2('Caixa do mês', 'saldo das contas no começo e no fim do mês; cartão conta só pela fatura paga')
def linha(lab, v, det=None, fl=34, fr=36, cl=TXT, cr=TXT, b=False):
    c0.lr(lab, sg(v), F(fl, b), F(fr, True), cl, cr, gap=2)
    if det: c0.para(det, 27, GREY, gap=10)
    else: c0.gapy(8)
def div():
    if not c0.dry: c0.d.line((X0, c0.y, XR, c0.y), fill='#475569', width=2)
    c0.gapy(14)
def out_f():
    c0.para('Outubro', 36, LIGHT, True, gap=12)
    linha('Saldo inicial em 01/10', saldo_ini, J_(f'{n} {sg(v)}' for n, v in ABRE if abs(v) >= 1), 36, 38, WHITE, WHITE, True)
    div()
    linha('+ Entradas', entr, 'salário ' + ' · '.join(ddm(r['data']) for r in renda_l if r['mes'] == mref))
    linha('− Faturas pagas', fat_out, J_(f'{n} R$ {brl(v)} ({ddm(d)})' for n, v, d in sorted(fpag, key=lambda t: -t[1])))
    linha('− Fixos pela conta', fix_conta, 'financiamento, água, luz e gás, mesada, contas')
    linha('− Dia a dia pela conta', dia_conta, 'Pix e débito; o dia a dia no cartão está no bloco abaixo')
    linha('− Juros e tarifas', jur_conta)
    div()
    linha('= Líquido do mês', liq_out, None, 36, 40, WHITE, RED if liq_out < 0 else GREEN, True)
    c0.gapy(6)
    linha('= Saldo final em 31/10', fim_calc, 'é o que passa para novembro', 38, 42, WHITE, RED if fim_calc < 0 else WHITE, True)
    linha('Saldo nas contas hoje', colchao, J_(f'{c["nome"].replace(" conta corrente", "").replace(" conta", "")} {sg(c["valor"])}' + (f' ({nu_ate.replace("extrato até", "em")})' if c['nome'].startswith('Nu') else '') for c in COL if abs(c['valor']) >= 1 and c['nome'] != 'Guardado no Nubank'))
    linha('Diferença por dados faltando', dif_fim, 'rendimentos da poupança e da Nu, que não entram como renda')
    div()
    linha('Saiu do colchão Nubank', nu_sai_t, f'fatura Mercado Pago R$ {brl(nu_fat)} · fixos R$ {brl(nu_fix)} ({perfil.rotulo("rotulo_fixos_pj", "água, luz e internet")}) · dia a dia R$ {brl(nu_dia)}. Já está somado nas linhas acima.', 34, 36, AMBER, AMBER, True)
c0.box(out_f, ROW2)
# dia a dia de outubro: o que saiu da conta e o que ficou no cartão para as faturas de novembro
import prep, csv
BM = {r['id']: r['bill_month'] for r in prep.build()}
NC = {}
import sqlite3 as _sqp
_cp_ = _sqp.connect(f'file:{caminhos.DB}?mode=ro', uri=True)
_regs_ = perfil.cartoes(_cp_); _cp_.close()
CART_ORD = [r_['apelido'] for r_ in _regs_.values() if not r_['parado']] or ['Cartão']
_PRINC = next((r_['apelido'] for r_ in _regs_.values() if r_['ciclo'] == 'principal'), CART_ORD[0])
_MP = {r_['apelido'] for r_ in _regs_.values() if r_['ciclo'] == 'mercado_pago'}
_BD = {r_['apelido'] for r_ in _regs_.values() if r_['ciclo'] == 'bradesco'}
DIAC = set(motor.FLEXIVEIS)
def _soma(f): return sum(x['valor'] for x in cart_l if f(x))
_nc = lambda x: NC.get(x['origem'], x['origem'][7:])
dia_cart = _soma(lambda x: x['cat_plano'] in DIAC)
dia_cart_prox = {n: _soma(lambda x, n=n: x['cat_plano'] in DIAC and _nc(x) == n and BM.get(x['id'], '') > mref) for n in CART_ORD}
dia_cart_prox_t = sum(dia_cart_prox.values())
dia_cart_ja = dia_cart - dia_cart_prox_t                   # comprado em outubro que já caiu na fatura de outubro (pago)
fix_cart = _soma(lambda x: x['cat_plano'] == 'Assinaturas e serviços fixos (cartão)')
fix_cart_prox = _soma(lambda x: x['cat_plano'] == 'Assinaturas e serviços fixos (cartão)' and BM.get(x['id'], '') > mref)
jur_cart_prox = _soma(lambda x: x['cat_plano'] == 'Juros, multas e IOF' and BM.get(x['id'], '') > mref)
ant_out = {n: _soma(lambda x, n=n: x['cat_plano'] == 'Parcelas antigas (cartão)' and _nc(x) == n) for n in CART_ORD}
ant_out_t = sum(ant_out.values())
comp_prox = {n: _soma(lambda x, n=n: _nc(x) == n and x['cat_plano'] != 'Parcelas antigas (cartão)' and BM.get(x['id'], '') > mref) for n in CART_ORD}
dia_total = dia_conta + dia_cart
PROJ = {}
for r_ in csv.DictReader(open(os.path.join(caminhos.REPORTS, 'cartoes_projecao_faturas.csv'))):
    if r_['fatura_vencimento_mes'] == mprox: PROJ[NOME2.get(r_['cartao'], r_['cartao'])] = r_
ult = {n: max([r_['date'] for r_ in prep.build() if not r_['future_pending'] and r_['card'] == n] or ['']) for n in CART_ORD}
def dia_f():
    c0.para('Dia a dia de outubro', 36, LIGHT, True, gap=4)
    c0.para('pela data da compra; conta e cartão juntos', 27, GREY, gap=12)
    linha('Total do dia a dia', dia_total, None, 36, 38, WHITE, WHITE, True)
    c0.split_bar(dia_conta, dia_cart_prox_t, '#38bdf8', AMBER, h=28, gap=14)
    div()
    linha('Pago pela conta em outubro', dia_conta, 'Pix e débito; já saiu e está no líquido acima', 34, 36, '#7dd3fc', '#7dd3fc', True)
    linha('No cartão, ficou para novembro', dia_cart_prox_t, 'não entra no líquido de outubro; sai do caixa nas faturas de 10 a 14/11', 34, 36, '#fcd34d', '#fcd34d', True)
    for n in CART_ORD:
        if n == _PRINC or abs(dia_cart_prox[n]) >= 1:
            c0.lr(n, sg(dia_cart_prox[n]), F(32), F(34, True), TXT, TXT, x=X0 + 34, gap=10)
    falt = [n for n in CART_ORD if n != _PRINC and abs(dia_cart_prox[n]) < 1]
    if falt:
        c0.para(' e '.join(falt) + ': nenhuma compra de dia a dia em outubro nos dados' + (f' ({falt[0]} só até {ddm(ult[falt[0]])})' if falt and ult.get(falt[0]) else '') + '.', 27, GREY, gap=10)
    if abs(dia_cart_ja) >= 1:
        linha('No cartão, já pago na fatura de outubro', dia_cart_ja, 'compra de 01/10, entrou na fatura da Caixa que venceu em 11/10', 32, 34, TXT, TXT)
c0.box(dia_f, ROW2)
def cartfix_f():
    c0.para('Fixos e parcelas no cartão', 36, LIGHT, True, gap=12)
    linha('Fixos no cartão, para novembro', fix_cart_prox, 'contador na Caixa; na conta foram R$ ' + brl(fix_conta) + ' de fixos', 32, 34, TXT, TXT)
    if abs(jur_cart_prox) >= 1: linha('Juros e IOF no cartão, para novembro', jur_cart_prox, None, 32, 34, TXT, TXT)
    linha('Parcelas antigas de outubro', ant_out_t, J_(f'{n} R$ {brl(v)}' for n, v in ant_out.items() if abs(v) >= 1) + '. Já vieram nas faturas pagas em outubro.', 32, 34, TXT, TXT)
    pn = {n: float(PROJ[n]['parcelas']) for n in CART_ORD if n in PROJ}
    linha('Parcelas antigas de novembro', sum(pn.values()), J_(f'{n} R$ {brl(v)}' for n, v in pn.items() if abs(v) >= 1) + '. Projeção das parcelas; entram nas faturas de novembro.', 32, 34, TXT, TXT)
c0.box(cartfix_f, ROW2)
# previsão de novembro só com as contas de uso (sem o colchão), dia a dia
ny, nm_ = map(int, mprox.split('-')); ndn = calendar.monthrange(ny, nm_)[1]
sal_d = dt.date(ny, nm_, 1)
while sal_d.weekday() >= 5: sal_d += dt.timedelta(days=1)
_fx_out = [x for x in L if x['mes'] == mref and not x['origem'].startswith('Cartão') and x['cat_plano'] in set(motor.FIXAS)]
_k = lambda nome: nome.split()[0].replace('Esposa', 'Mesada')[:5]
EV = {}
def _ev(dia_, v):
    EV[dia_] = EV.get(dia_, 0) + v
for nome_, valor_, _ in SD['fixos']:
    its = [x for x in _fx_out if _k(x['cat_plano']) == _k(nome_)]
    tot_ = sum(x['valor'] for x in its)
    if its and tot_ > 0:
        for x in its: _ev(min(int(x['data'][8:10]), ndn), -valor_ * x['valor'] / tot_)
    else: _ev(5, -valor_)
for n, v, d, t in fnov: _ev(int(d[8:10]), -v)
_ev(sal_d.day, renda_n)
saldo_d = uso; serie = []
for dd in range(1, ndn + 1):
    saldo_d += EV.get(dd, 0) - dia_n / ndn
    serie.append((dd, saldo_d))
min_d, min_v = min(serie, key=lambda t: t[1])
neg = [dd for dd, v in serie if v < 0]
pre_sal = [v for dd, v in serie if dd < sal_d.day]
fim_n = uso + liq_n
def comp():
    c0.para('Já comprometido para novembro', 36, LIGHT, True, gap=12)
    linha('Saldo das contas de uso', uso, J_(f'{c["nome"].replace(" conta corrente", "").replace(" conta", "")} {sg(c["valor"])}' for c in COL_USO if abs(c['valor']) >= 1) + '. Sem o colchão.')
    linha('− Faturas a vencer de 10 a 14/11', fat_n, None)
    for n, v, d, t in sorted(fnov, key=lambda t: -t[1]):
        pr = PROJ.get(n, {}); parc = float(pr.get('parcelas', 0) or 0); cp = comp_prox.get(n, 0)
        if n in _MP and t == 'previsao':
            det = f'estimada: parcelas R$ {brl(parc)} + média de compras R$ {brl(v - parc)}'
        elif n in _BD:
            det = 'só a tarifa fixa; sem compras em outubro'
        else:
            det = f'compras de outubro R$ {brl(cp)} + parcelas antigas R$ {brl(parc)}' + (f' + R$ {brl(v - cp - parc)} sem detalhe nos dados (compras depois de {ddm(ult.get(n) or ref.isoformat())} ou parcelas a mais)' if v - cp - parc >= 1 else '')
        c0.lr(f'{n} ({ddm(d)})', sg(v), F(32), F(34, True), TXT, TXT, x=X0 + 34, gap=2)
        c0.para(det, 27, GREY, x=X0 + 34, gap=10)
    div()
    lv = uso - fat_n
    linha('= Livre depois das faturas', lv, None, 36, 40, WHITE, SOFTRED if lv < 0 else GREEN, True)
    if lv < 0: c0.para(f'O saldo de uso não cobre as faturas. Elas vão precisar do salário de {sal_d.strftime("%d/%m")}.', 28, LIGHT, gap=2)
    else: c0.para(f'{round(fat_n / uso * 100)}% do saldo de uso já tem destino.', 27, GREY, gap=2)
c0.box(comp, ROW2)
def colch_f():
    c0.lr('Colchão', sg(colchao_res), F(34, True), F(36, True), LIGHT, LIGHT, gap=2)
    c0.para(J_(f'{c["nome"]} {sg(c["valor"])}' for c in COL_RES if abs(c['valor']) >= 1) + f'. Reserva de emergência, fora das contas de uso ({nu_ate.replace("extrato até", "Nu Empresas em")})', 27, GREY, gap=8)
    if nu_sai_t >= 1:
        c0.para(f'Atenção: em {ml} saíram R$ {brl(nu_sai_t)} do colchão (fatura Mercado Pago, água, luz, internet e Pix). Rendeu R$ {brl(nu_rend)}.', 28, AMBER, gap=2)
    else: c0.para('Intocado neste mês.', 28, GREEN, gap=2)
c0.box(colch_f, ROW2)
def nov_f():
    c0.para('Novembro (previsão, sem o colchão)', 36, LIGHT, True, gap=12)
    linha('Começa com', uso, 'saldo das contas de uso hoje', 36, 38, WHITE, WHITE, True)
    div()
    linha('+ Renda prevista', renda_n, f'salário em {sal_d.strftime("%d/%m")}')
    linha('− Faturas de 10 a 14/11', fat_n)
    linha('− Fixos pela conta', fix_n, f'financiamento R$ {brl(_tf("Financiamento"))} (05/11), água, luz e gás R$ {brl(_tf("Água"))}, mesada R$ {brl(_tf("Esposa"))}, contas R$ {brl(_tf("Contas fixas"))}')
    linha('− Dia a dia pela conta (estimado)', dia_n, f'plano Agressivo: dia a dia R$ {brl(lim_nov)} × {round(quota*100)}%, a parte que saiu pela conta em outubro')
    div()
    linha('= Líquido previsto', liq_n, None, 36, 40, WHITE, SOFTRED if liq_n < 0 else GREEN, True)
    c0.gapy(6)
    linha('= Termina com (previsão)', fim_n, None, 38, 42, WHITE, SOFTRED if fim_n < 0 else WHITE, True)
    linha('Menor saldo previsto', min_v, f'em {min_d:02d}/{mprox[5:]}. ' + (f'A conta fica negativa a partir de {neg[0]:02d}/{mprox[5:]}, depois das faturas de 11 e 14/11 e da mesada; sem salário extra, isso vira cheque especial.' if neg else 'A conta não fica negativa no mês.'), 34, 36, WHITE, SOFTRED if min_v < 0 else GREEN, True)
    c0.para('Compras no cartão em novembro só pesam no caixa de dezembro.', 27, GREY, gap=2)
c0.box(nov_f, ROW2)
dif = liq_out - sobra_real
def concil():
    c0.para('Por que o caixa de outubro é pior que o orçamento?', 34, WHITE, True, gap=12)
    c0.lr('Orçamento de outubro', brl(sobra_real), F(32), F(34, True), TXT, TXT, gap=6)
    c0.lr('− Faturas pagas em outubro', brl(fat_out), F(32), F(34, True), TXT, TXT, gap=0)
    c0.para('compras de setembro e parcelas que venceram em outubro', 26, GREY, gap=8)
    c0.lr('+ Cartão de outubro', brl(cart_mes), F(32), F(34, True), TXT, TXT, gap=0)
    c0.para(f'compras de outubro R$ {brl(cart_mes - ant_out_t)} (quase tudo vence em novembro) e parcelas antigas R$ {brl(ant_out_t)} das faturas de outubro', 26, GREY, gap=10)
    if not c0.dry: c0.d.line((X0, c0.y, XR, c0.y), fill='#475569', width=2)
    c0.gapy(12)
    c0.lr('= Caixa de outubro', brl(liq_out), F(34, True), F(36, True), WHITE, RED if liq_out < 0 else GREEN, gap=8)
    c0.para(f'Em outubro você pagou R$ {brl(-dif)} a mais de fatura do que usou de cartão no mês.', 28, LIGHT, gap=2)
c0.box(concil)
c0.para(f'Como calculei o saldo inicial: saldo de hoje de cada conta menos os lançamentos de outubro; a Nu pelo saldo inicial do extrato de {nu_ini_d}. Lacunas: a Nu não tem extrato de 01/10 a 10/10 nem depois de 24/10, e a Caixa não mostra lançamentos depois de 20/10. Se houve saída da Nu de 01/10 a 10/10, o saldo inicial era maior e o líquido pior; saídas depois de 24/10 deixariam o saldo de hoje menor. A fatura do Mercado Pago de novembro é estimada.', 27, GREY, gap=4)
out['caixa'] = dict(outubro=dict(entradas=entr, faturas=round(fat_out, 2), faturas_det=fpag, fixos_conta=round(fix_conta, 2), dia_conta=round(dia_conta, 2), juros_conta=round(jur_conta, 2), liquido=round(liq_out, 2)),
                    novembro=dict(renda=renda_n, faturas=fat_n, fixos=fix_n, dia_conta=round(dia_n, 2), quota=round(quota, 4), liquido=round(liq_n, 2)),
                    colchao=round(colchao, 2), colchao_reserva=round(colchao_res, 2), uso=round(uso, 2), nu_atual=round(nu_atual, 2), nu_saidas_mes=round(nu_sai_t, 2), nu_saidas_det=dict(fatura=round(nu_fat, 2), fixos=round(nu_fix, 2), dia=round(nu_dia, 2)), nu_rend=round(nu_rend, 2), livre_uso=round(uso - fat_n, 2), nov_fim_uso=round(fim_n, 2), nov_min=(min_d, round(min_v, 2)), nov_neg_desde=neg[0] if neg else None, pre_sal_min=round(min(pre_sal), 2) if pre_sal else None, serie_nov=[(dd, round(v, 2)) for dd, v in serie], abertura={n: round(v, 2) for n, v in ABRE}, saldo_ini=round(saldo_ini, 2), fim_calc=round(fim_calc, 2), dif_fim=round(dif_fim, 2), livre_pos_faturas=round(uso - fat_n, 2),
                    dia_a_dia=dict(total=round(dia_total, 2), pago_conta=round(dia_conta, 2), cartao_para_prox=round(dia_cart_prox_t, 2), cartao_para_prox_por_cartao={k: round(v, 2) for k, v in dia_cart_prox.items()}, cartao_ja_pago=round(dia_cart_ja, 2)),
                    cartao_out=dict(fixos_cartao_prox=round(fix_cart_prox, 2), juros_cartao_prox=round(jur_cart_prox, 2), parcelas_antigas_out={k: round(v, 2) for k, v in ant_out.items()}, compras_para_prox_por_cartao={k: round(v, 2) for k, v in comp_prox.items()}, parcelas_prox_proj={k: float(v['parcelas']) for k, v in PROJ.items()}),
                    conciliacao=dict(competencia=sobra_real, menos_faturas=round(fat_out, 2), mais_cartao_out=round(cart_mes, 2), caixa=round(liq_out, 2), dif=round(dif, 2)))

# 1) Orçamento do mês (competência)
c1 = Cv()
c1.h2(f'Orçamento do mês · {mm}', 'competência: renda prevista menos fixos planejados menos dia a dia, pela data da compra')
cs = RED if sobra_plan < 0 else GREEN
c1.para(('Falta ' if sobra_plan < 0 else 'Sobra ') + 'R$ ' + brl(abs(sobra_plan)) + ' no mês', 60, cs, True, gap=24)
def conta():
    c1.lr('Renda prevista', brl(renda_prev), F(36), F(38, True), TXT, TXT)
    c1.lr('− Fixos planejados', brl(fixos_plan), F(36), F(38, True), TXT, TXT)
    c1.lr('− Dia a dia gasto', brl(dia), F(36), F(38, True), TXT, TXT, gap=14)
    if not c1.dry: c1.d.line((X0, c1.y, XR, c1.y), fill='#475569', width=2)
    c1.gapy(16)
    c1.lr('= ' + ('Falta' if sobra_plan < 0 else 'Sobra'), brl(sobra_plan), F(40, True), F(44, True), WHITE, cs, gap=4)
c1.box(conta, ROW2)
c1.para(f'Com o que entrou de fato (R$ {brl(renda_real)}) e os fixos já pagos (R$ {brl(fixos_pagos)}), o orçamento fecha em R$ {brl(sobra_real)}. É diferente do caixa porque o cartão de outubro só é pago em novembro.', 30, GREY, gap=26)
def ritmo():
    c1.lr('Mês passado', f'{ref.day} de {ndias} dias', F(36, True), F(34), WHITE, TXT, gap=12)
    c1.bar(ref.day / ndias, '#64748b', h=30, gap=26)
    c1.lr('Dia a dia usado', f'{brl(dia)} de {brl(lim_dia)} ({pct(dia, lim_dia)}%)', F(36, True), F(34), WHITE, TXT, gap=12)
    c1.bar(dia / lim_dia, m.cor(dia, lim_dia), h=30, gap=18)
    c1.para('Hoje é o último dia de ' + ml + '; amanhã começa novembro.' if dias_rest == 0 else f'Faltam {dias_rest} dias para o fim do mês.', 32, LIGHT, gap=6)
    if dia > lim_dia: c1.para(f'O dia a dia passou R$ {brl(dia - lim_dia)} do limite de R$ {brl(lim_dia)}.', 30, SOFTRED, gap=4)
c1.box(ritmo)
out['mes'] = dict(renda_prevista=renda_prev, fixos_planejados=fixos_plan, dia_a_dia=dia, resultado=round(sobra_plan, 2), resultado_real=sobra_real, dias_restantes=dias_rest)

# 2) Situação da semana
c2 = Cv()
c2.h2('Situação da semana', f'{R["semana_txt"]} · dia {dia_sem} de 7')
cw = GREEN if gasto_s <= lim_s else RED
def sem():
    c2.lr('Limite da semana', 'R$ ' + brl(lim_s), F(36), F(40, True), TXT, TXT)
    c2.lr('Gasto até agora', 'R$ ' + brl(gasto_s), F(36), F(40, True), TXT, TXT)
    c2.lr('Sobra na semana' if gasto_s <= lim_s else 'Passou na semana', 'R$ ' + brl(abs(lim_s - gasto_s)), F(38, True), F(46, True), WHITE, cw, gap=18)
    c2.bar(gasto_s / lim_s, cw, h=34, ticks=[dia_sem / 7], gap=12)
    c2.para(f'{pct(gasto_s, lim_s)}% usado · a marca é o dia {dia_sem} de 7', 28, GREY, gap=4)
c2.box(sem, ROW2)
ativos = sorted([x for x in R['cats'] if x['vs'] >= 0.5], key=lambda x: -x['vs'])
if ativos:
    c2.para('Nesta semana: ' + '\u00a0· '.join((x["nome"] + ' ' + brl(x["vs"])).replace(' ', '\u00a0') for x in ativos), 30, LIGHT, gap=18)
if ini_s < VIG_SEM:
    c2.para(f'Esta semana ainda usa o teto antigo: limite do dia a dia de {ml} (R$ {brl(lim_dia)}) × 7/{ndias} dias. O plano Agressivo vale a partir de {VIG_SEM:%d/%m}: R$ {brl(TETO_SEM_NOVO)} por semana.', 28, AMBER, gap=6)
else:
    c2.para(f'Plano Agressivo: R$ {brl(TETO_SEM_NOVO)} por semana, divididos entre as categorias na proporção dos tetos do mês (R$ {brl(lim_dia)}).', 28, GREY, gap=6)
if ref + dt.timedelta(days=7 - dia_sem) > ref.replace(day=ndias):
    c2.para('Domingo ' + (ref + dt.timedelta(days=7 - dia_sem)).strftime('%d/%m') + ' já é novembro e entra nesta semana.', 28, GREY, gap=4)
out['semana'] = dict(limite=lim_s, gasto=gasto_s, sobra=round(lim_s - gasto_s, 2), regra=(f'teto antigo: limite do mês × 7/{ndias}; R$ {TETO_SEM_NOVO} por semana a partir de {VIG_SEM:%d/%m}' if ini_s < VIG_SEM else f'plano Agressivo: R$ {TETO_SEM_NOVO} por semana'))

# 3) Fixos
c3 = Cv()
c3.h2(f'Fixos · {mm}', 'o que já foi pago e o que falta')
ST = {'pago': ('Pago', '#14532d', '#bbf7d0'), 'acima': ('Pago', '#14532d', '#bbf7d0'), 'parcial': ('Parte paga', '#78350f', '#fde68a'), 'a pagar': ('A pagar', '#475569', '#e2e8f0')}
falta_tot = 0
for x in R['fixos']:
    def row(x=x):
        lab, bg, fg = ST.get(x['st'], ST['pago'])
        f = F(36, True); wb = c3.tw(lab, F(28, True)) + 36
        y0 = c3.y; xb = XR - wb; c3.badge(xb, y0, lab, bg, fg)
        for l in c3.wrap(x['nome'], f, xb - X0 - 24): c3.text(X0, c3.y, l, f, WHITE); c3.y += 47
        c3.gapy(6)
        if x['st'] == 'parcial':
            c3.para(f'Pago R$ {brl(x["pago"])} · a pagar R$ {brl(x["prev"] - x["pago"])} · planejado {brl(x["prev"])}', 34, TXT, gap=4)
        elif x['prev'] < 0.5:
            c3.para(f'Pago R$ {brl(x["pago"])} · fora do plano', 34, TXT, gap=4)
        else:
            c3.para(f'Pago R$ {brl(x["pago"])} · planejado {brl(x["prev"])}', 34, TXT, gap=4)
        c3.para(x['sub'], 28, GREY, gap=2)
        for t, col in x['extras']:
            if x['st'] == 'parcial': t = t + ' (vem na fatura do cartão; sem data de vencimento nos dados)'
            c3.para(t, 28, SOFTRED if col == SOFTRED else '#d6b26a', gap=2)
    c3.box(row)
    if x['st'] == 'parcial': falta_tot += x['prev'] - x['pago']
def tot():
    c3.lr('Pago', f'R$ {brl(R["SPg"])}', F(40, True), F(42, True), WHITE, WHITE, gap=6)
    c3.para(f'de R$ {brl(R["SPv"])} planejado ({pct(R["SPg"], R["SPv"])}%) · a pagar R$ {brl(falta_tot)}', 32, LIGHT, gap=14)
    c3.bar(R['SPg'] / R['SPv'], GREEN, h=28, gap=6)
c3.box(tot, ROW2)
out['fixos'] = dict(pago=R['SPg'], planejado=R['SPv'], a_pagar=round(falta_tot, 2))

# 4) Dia a dia por categoria
c4 = Cv()
c4.h2(f'Dia a dia por categoria · {mm}', 'só o que está perto (85% ou mais) ou acima do limite')
alerta = sorted([x for x in R['cats'] if x['lm'] and pct(x['vm'], x['lm']) >= 85], key=lambda x: -(x['vm'] - x['lm']))
resto = [x for x in R['cats'] if x not in alerta]
for x in alerta:
    def row(x=x):
        s = x['lm'] - x['vm']; col = RED if s < 0 else AMBER
        c4.lr(x['nome'], brl(s), F(36, True), F(42, True), WHITE, RED if s < 0 else GREEN, gap=8)
        c4.bar(x['vm'] / x['lm'], col, h=26, gap=12)
        c4.para(f'{brl(x["vm"])} de {brl(x["lm"])} ({pct(x["vm"], x["lm"])}%)', 32, TXT, gap=2)
        c4.para(c4.corta(x['sub'], F(28)), 28, GREY, gap=2)
        c4.para(f'estourou R$ {brl(-s)}' if s < 0 else f'perto do limite, sobra R$ {brl(s)}', 28, SOFTRED, gap=2)
    c4.box(row)
c4.gapy(6)
c4.para('Dentro do limite: ' + '\u00a0· '.join((x["nome"] + ' ' + str(pct(x["vm"], x["lm"])) + '%').replace(' ', '\u00a0') for x in resto), 30, LIGHT, gap=26)
if not c4.dry: c4.d.line((X0, c4.y, XR, c4.y), fill=ROW2, width=2)
c4.gapy(22)
c4.para('Mais detalhes: Saúde, Novembro, Plano, Placar', 32, WHITE, True, gap=14)
c4.para('Lacunas: conta Caixa só até 20/10, Nu Empresas só de 11/10 a 24/10, compras do Mercado Pago até 14/10 e Inter parado desde 16/06; gastos depois dessas datas ainda podem entrar.', 28, GREY, gap=4)
out['alerta'] = [(x['nome'], round(x['vm']), x['lm'], pct(x['vm'], x['lm'])) for x in alerta]
out['dentro'] = [(x['nome'], pct(x['vm'], x['lm'])) for x in resto]

caminhos = m.paginar([('caixa_mes', 'Caixa do mês', c0), ('orcamento_mes', 'Orçamento do mês', c1), ('situacao_semana', 'Situação da semana', c2),
                      ('fixos', 'Fixos', c3), ('dia_a_dia', 'Dia a dia por categoria', c4)],
                     'Painel financeiro', f'prévia da primeira tela · atualizado em {ref.strftime("%d/%m")}', caminhos.saida(), 'preview')
out['imagens'] = caminhos
print(json.dumps(out, ensure_ascii=False, indent=1))
