"""Seções extras do card (prévia): Próximas faturas, Colchão, Dívida do cartão.
Só leitura: finance.db (mode=ro), extratos OFX do Nubank, projeção de parcelas (cards/prep.py)."""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
import os, re, glob, sqlite3, collections, datetime as dt, csv, sys
DB = caminhos.DB
NU = os.path.join(caminhos.NUBANK, 'extratos')
PROJ = os.path.join(caminhos.REPORTS, 'cartoes_projecao_faturas.csv')
CARDS_DIR = caminhos.CARDS_CODE
# fatura já fechada que ainda não está no banco: lida do PDF da fatura em <FINANCEIRO_DIR>/financas-analysis/faturas/.
# Opcionalmente, config/perfil.json pode trazer "faturas_informadas": [{"cartao": "<apelido>", "vencimento": "AAAA-MM-DD", "valor": 0}].
FATURA_INFORMADA = {}
PDF_GLOBS = [os.path.join(caminhos.FATURAS, '*.pdf')]
def _num(t): return float(t.replace('.', '').replace(',', '.'))
def fatura_caixa_pdf():
    """(vencimento ISO, valor, arquivo) lido do PDF da fatura Caixa com pdftotext, ou None."""
    import subprocess
    fs = sorted({f for g in PDF_GLOBS for f in glob.glob(g)}, key=os.path.getmtime, reverse=True)
    for f in fs:
        try: t = subprocess.run(['pdftotext', '-layout', f, '-'], capture_output=True, text=True, timeout=60).stdout
        except Exception: continue
        if 'CAIXA' not in t.upper(): continue
        mv = re.search(r'VENCIMENTO[^\d]{0,40}(\d{2})/(\d{2})/(\d{4})', t, re.I)
        mt = (re.search(r'(?:TOTAL DA FATURA|VALOR TOTAL|TOTAL A PAGAR|SALDO TOTAL)[^\d]{0,40}([\d.]+,\d{2})', t, re.I))
        if mv and mt:
            return f'{mv.group(3)}-{mv.group(2)}-{mv.group(1)}', _num(mt.group(1)), os.path.basename(f)
    return None
def _id_por_apelido(apelido):
    c = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    try: regs = perfil.cartoes(c)
    finally: c.close()
    return next((a for a, r in regs.items() if r['apelido'] == apelido), None)

def fatura_informada():
    r = fatura_caixa_pdf()
    if r:
        aid = _id_por_apelido(perfil.get('fatura_pdf_cartao', ''))
        if aid: return {aid: (r[0], r[1], 'fatura fechada (PDF)')}, f'PDF {r[2][:12]}... lido agora'
    out = {}
    for f in perfil.get('faturas_informadas', []) or []:
        aid = _id_por_apelido(f.get('cartao'))
        if aid: out[aid] = (f['vencimento'], float(f['valor']), 'fatura fechada (informada)')
    return out, ('fatura informada no perfil' if out else 'sem fatura informada')
FIN_RX = 'PRESTACAO HAB'
MES = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
def addm(ym, k):
    y, m = map(int, ym.split('-')); m += k; y += (m-1)//12; m = (m-1) % 12 + 1; return f'{y:04d}-{m:02d}'

def grupo(D, g): return [x for x in D['colchao'] if x.get('grupo', 'dia') == g]
def soma_grupo(D, g): return sum(x['valor'] for x in grupo(D, g))

def dados(ref):
    FI, fi_fonte = fatura_informada()
    c = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    acc = {r[0]: dict(nome=r[1], tipo=r[2], sub=r[3], num=r[4], saldo=r[5]/100, item=r[6]) for r in
           c.execute('select account_id,account_name,type,subtype,number,balance_cents,item_id from accounts')}
    upd = {r[0]: r[1] for r in c.execute('select item_id,last_updated_at from items')}
    def upd_local(item):
        s = upd.get(item)
        if not s: return None
        t = dt.datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(dt.timezone(dt.timedelta(hours=-3)))
        return t.date()
    ult_tx = {r[0]: r[1] for r in c.execute('select account_id,max(date) from transactions group by account_id')}
    bills = collections.defaultdict(list)
    for r in c.execute('select account_id,due_date,total_amount_cents from credit_card_bills'):
        bills[r[0]].append((r[1][:10], r[2]/100))
    fin = [r for r in c.execute("select date,amount_cents from transactions where description like ? order by date desc limit 1", (f'%{FIN_RX}%',))]
    fin_v = abs(fin[0][1])/100 if fin else 0
    fin_dia = int(fin[0][0][8:10]) if fin else 5
    nm = ref.month % 12 + 1; ny = ref.year + (ref.month == 12)
    fin_data = dt.date(ny, nm, fin_dia)
    proj = {}
    for r in csv.DictReader(open(PROJ)): proj[(r['cartao'], r['fatura_vencimento_mes'])] = r
    # ---------- próximas faturas
    _regs = perfil.cartoes(c)
    NOME = {aid: (r_['apelido'], r_['apelido']) for aid, r_ in _regs.items() if aid in acc}
    PARADOS = {aid for aid, r_ in _regs.items() if r_['parado']}
    CICLOS = {aid: r_['ciclo'] for aid, r_ in _regs.items()}
    fat = []
    for aid, (rot, pnome) in NOME.items():
        a = acc[aid]; bs = sorted(bills[aid])
        fut = [b for b in bs if b[0] > ref.isoformat()]
        if aid in FI:
            v, valor, fonte = FI[aid]; fat.append(dict(cartao=rot, venc=v, valor=valor, fonte=fonte, tipo='fechada', conta=True)); continue
        if fut:
            v, valor = fut[0]; fat.append(dict(cartao=rot, venc=v, valor=valor, fonte='fatura fechada (banco)', tipo='fechada', conta=True)); continue
        ud = upd_local(a['item']); stale = ud and (ref - ud).days > 20
        if aid in PARADOS or stale or not bs:
            fat.append(dict(cartao=rot, venc=None, valor=a['saldo'], fonte=f'desde {ud.day:02d}/{ud.month:02d}' if ud else 'sem dados', tipo='parado', conta=False)); continue
        last = bs[-1][0]; v = addm(last[:7], 1) + last[7:]
        while v <= ref.isoformat(): v = addm(v[:7], 1) + v[7:]
        p = proj.get((pnome, v[:7]))
        if p:
            fat.append(dict(cartao=rot, venc=v, valor=float(p['estimativa_realista']), fonte=f"previsão (parcelas {float(p['parcelas']):,.0f} + média de compras)".replace(',', '.'), tipo='previsao', conta=True))
    fat.sort(key=lambda f: (f['venc'] is None, f['venc'] or ''))
    # ---------- colchão
    def nu_saldo():
        best = None
        for f in glob.glob(os.path.join(NU, '*.ofx')):
            t = open(f, encoding='latin-1').read()
            m = re.search(r'<LEDGERBAL>\s*<BALAMT>([-\d.]+).*?<DTASOF>(\d{8})', t, re.S)
            if m:
                dd = dt.date(int(m.group(2)[:4]), int(m.group(2)[4:6]), int(m.group(2)[6:8]))
                if not best or dd > best[1]: best = (float(m.group(1)), dd)
        return best
    # Contas vêm do perfil (config/perfil.json): cada conta bancária da Pluggy é casada com uma regra
    # (nome, subtipo, final do número) e recebe apelido e grupo ('dia_a_dia' ou 'colchao').
    nu = nu_saldo()
    col = []
    for cb in perfil.contas_banco(c):
        a_ = acc[cb['id']]; u_ = upd_local(a_['item'])
        nota = f'sinc. {u_.day:02d}/{u_.month:02d}' if u_ else 'sem sincronização'
        lt_ = ult_tx.get(cb['id'], '')
        if cb['subtipo'] == 'CHECKING_ACCOUNT' and lt_: nota += f' · último lançamento {lt_[8:10]}/{lt_[5:7]}'
        col.append(dict(nome=cb['apelido'], valor=a_['saldo'], nota=nota, grupo='colchao' if cb['grupo'] == 'colchao' else 'dia'))
    col.sort(key=lambda x: (x['grupo'] == 'colchao', -x['valor']))
    if perfil.get('conta_pj.ativa', False):
        col.append(dict(nome=perfil.nome('conta_pj', 'Conta PJ'), valor=nu[0] if nu else 0,
                        nota=f'extrato até {nu[1].day:02d}/{nu[1].month:02d}' if nu else 'sem extrato',
                        grupo='colchao' if perfil.get('conta_pj.grupo', 'colchao') == 'colchao' else 'dia'))
    try:
        import json as _js
        _g = sorted(_js.load(open(os.path.join(caminhos.NUBANK, 'guardado.json')))['historico'], key=lambda h: h['data'])[-1]
        _gd = _g['data']
        col.append(dict(nome=perfil.nome('reserva_aplicada', 'Reserva aplicada'), valor=_g['saldo'], nota=f'extrato até {_gd[8:10]}/{_gd[5:7]}', grupo='colchao'))
    except Exception:
        pass
    inv = [(r[0], r[1]/100, upd_local(r[2]).isoformat()) for r in c.execute("select name,balance_cents,item_id from investments where balance_cents>0")]
    # ---------- dívida do cartão (parcelas já existentes, sem compras novas)
    sys.path.insert(0, CARDS_DIR); cwd = os.getcwd(); os.chdir(CARDS_DIR)
    try:
        import prep
        rows = prep.build()
    finally:
        os.chdir(cwd)
    hist = [r for r in rows if not r['future_pending']]
    g = collections.defaultdict(list)
    for r in hist:
        if r['inst_N'] and r['inst_n']:
            pdk = r['purchase_date'] or prep.addm(r['date'][:7], -(r['inst_n']-1))
            g[(r['card'], prep.norm(r['desc']), r['inst_N'], pdk[:10], round(r['amount']))].append(r)
    S = collections.defaultdict(lambda: collections.defaultdict(float))
    for k, v in g.items():
        last = max(v, key=lambda r: (r['inst_n'], r['bill_month'])); n, N = last['inst_n'], k[2]
        for i in range(1, N-n+1): S[k[0]][prep.addm(last['bill_month'], i)] += last['amount']
        if last['bill_month'] > f'{ref.year}-{ref.month:02d}': S[k[0]][last['bill_month']] += last['amount']
    cartoes = {aid: acc[aid]['saldo'] for aid in NOME}
    total = sum(cartoes.values())
    m0 = addm(f'{ref.year}-{ref.month:02d}', 1)
    meses = [addm(m0, i) for i in range(14)]   # nov/26 .. dez/27
    serie = []
    for M in meses:
        tot = 0
        for aid, (rot, pnome) in NOME.items():
            sld = cartoes[aid]
            if aid in PARADOS: tot += sld; continue   # sem dado novo: fica parado
            fut = sum(v for m, v in S[pnome].items() if m > M)
            if aid in FI and M == m0: tot += sld - FI[aid][1]
            elif CICLOS.get(aid) == 'bradesco': tot += 0
            else: tot += min(fut, sld) if M >= m0 else sld
        serie.append((M, round(tot, 2)))
    return dict(fi_fonte=fi_fonte, faturas=fat, colchao=col, investimentos=inv, financiamento=(fin_data, fin_v),
                divida=dict(total=round(total, 2), por_cartao={NOME[a][0]: round(v, 2) for a, v in cartoes.items()}, serie=serie,
                            sinc=max([upd_local(acc[a]['item']) for a in NOME if a not in PARADOS and upd_local(acc[a]['item'])] or [None])))

PARADOS_NOMES = {r_['apelido'] for r_ in perfil.carregar().get('cartoes', []) if r_.get('parado')}

def altura(D): return 1540

def desenhar(d, y, D, W, X0, F, brl):
    def head(y, tit, sub):
        d.line((60, y-20, W-60, y-20), fill='#334155', width=2)
        d.text((X0, y), tit, font=F(34, True), fill='white')
        d.text((X0 + d.textlength(tit, font=F(34, True)) + 24, y+8), sub, font=F(24), fill='#94a3b8')
        return y + 66
    def badge(x, y, t, bg, fg):
        tw = d.textlength(t, font=F(22, True)); d.rounded_rectangle((x, y, x+tw+32, y+36), 18, fill=bg); d.text((x+16, y+5), t, font=F(22, True), fill=fg); return x+tw+32
    def ddmm(s): return f'{s[8:10]}/{s[5:7]}'
    # ---- 1) Próximas faturas
    y = head(y, 'Próximas faturas', 'o que vence nos cartões no próximo mês')
    CV, CVAL, CB = 760, 1150, 1200
    d.text((X0, y), 'Cartão', font=F(26), fill='#94a3b8'); d.text((CV, y), 'Vence', font=F(26), fill='#94a3b8')
    d.text((CVAL-d.textlength('Valor', font=F(26)), y), 'Valor', font=F(26), fill='#94a3b8'); d.text((CB, y), 'Origem do valor', font=F(26), fill='#94a3b8')
    y += 46; TF = 0
    BG = {'fechada': ('#14532d', '#bbf7d0'), 'previsao': ('#78350f', '#fde68a'), 'parado': ('#475569', '#e2e8f0')}
    for i, f in enumerate(D['faturas']):
        if i % 2 == 0: d.rounded_rectangle((60, y-8, W-60, y+50), 14, fill='#273449')
        d.text((X0, y+2), f['cartao'], font=F(28), fill='white')
        d.text((CV, y+2), ddmm(f['venc']) if f['venc'] else 'sem data', font=F(28), fill='#e2e8f0')
        v = f'R$ {brl(f["valor"])}'; d.text((CVAL-d.textlength(v, font=F(28)), y+2), v, font=F(28), fill='#e2e8f0' if f['conta'] else '#94a3b8')
        lab = {'fechada': 'fatura fechada', 'previsao': 'previsão', 'parado': 'dado parado'}[f['tipo']]
        xe = badge(CB, y+1, lab, *BG[f['tipo']])
        nota = f['fonte'].replace('fatura fechada ', '').strip('()') if f['tipo'] == 'fechada' else f['fonte'].replace('previsão ', '').strip('()')
        if f['tipo'] == 'parado': nota += ', fora do total'
        d.text((xe+16, y+7), nota, font=F(22), fill='#94a3b8')
        if f['conta']: TF += f['valor']
        y += 58
    y += 4
    caixa = sum(x['valor'] for x in D['colchao']); colc = soma_grupo(D, 'colchao'); diac = soma_grupo(D, 'dia')
    d.rounded_rectangle((60, y-8, W-60, y+56), 16, fill='#334155')
    d.text((X0, y+6), 'Total das próximas faturas', font=F(30, True), fill='white')
    v = f'R$ {brl(TF)}'; d.text((CVAL-d.textlength(v, font=F(30, True)), y+6), v, font=F(30, True), fill='white')
    fol = caixa - TF; t = f'dinheiro em conta R$ {brl(caixa)} · ' + ('sobra' if fol >= 0 else 'falta') + f' R$ {brl(abs(fol))}'
    d.text((CB, y+10), t, font=F(24), fill='#22c55e' if fol >= 0 else '#ef4444')
    y += 56 + 60
    # ---- 2) Colchão
    y = head(y, 'Colchão', 'reserva separada das contas do dia a dia, com a data de cada saldo')
    CVc = 760
    _dia = grupo(D, 'dia')
    _linhas = grupo(D, 'colchao') + [dict(nome='Contas do dia a dia', valor=diac, nota=' · '.join(f"{x['nome'].replace(' conta corrente', '').replace(' conta', '')} {brl(x['valor'])}" for x in _dia) + ', fora do colchão')]
    for i, x in enumerate(_linhas):
        if i % 2 == 0: d.rounded_rectangle((60, y-8, W-60, y+50), 14, fill='#273449')
        d.text((X0, y+2), x['nome'], font=F(28), fill='white')
        neg = x['valor'] < 0
        v = f'R$ {brl(x["valor"])}'; d.text((CVc-d.textlength(v, font=F(28, neg)), y+2), v, font=F(28, neg), fill='#ef4444' if neg else '#e2e8f0')
        xn = CVc + 40
        if neg: xn = badge(xn, y+1, 'cheque especial', '#7f1d1d', '#fecaca') + 16
        d.text((xn, y+7), x['nota'], font=F(22), fill='#94a3b8')
        y += 58
    y += 4
    d.rounded_rectangle((60, y-8, W-60, y+56), 16, fill='#334155')
    d.text((X0, y+6), 'Total do colchão', font=F(30, True), fill='white')
    v = f'R$ {brl(colc)}'; d.text((CVc-d.textlength(v, font=F(30, True)), y+6), v, font=F(30, True), fill='white')
    fd, fv = D['financiamento']
    y += 56 + 34
    need = TF + fv; p = caixa/need if need else 0; cb = '#22c55e' if p >= 1.2 else ('#f59e0b' if p >= 1 else '#ef4444')
    d.text((X0, y), 'Cobertura', font=F(28, True), fill='white')
    t = f'cobre {p*100:.0f}% da próxima fatura + financiamento de {fd.day:02d}/{fd.month:02d} (R$ {brl(TF)} + R$ {brl(fv)} = R$ {brl(need)})'
    d.text((W-80-d.textlength(t, font=F(26)), y+2), t, font=F(26), fill=cb)
    d.rounded_rectangle((X0, y+48, W-80, y+88), 20, fill='#0f172a')
    fw = int((W-80-X0)*min(p, 1))
    if fw > 40: d.rounded_rectangle((X0, y+48, X0+fw, y+88), 20, fill=cb)
    y += 88 + 16
    notas = []
    if D['investimentos']:
        for n, v, dd in D['investimentos']: notas.append(f'fora do colchão: fundo {n.replace("FMP ","FMP ").title().replace("Fmp","FMP")[:30]} R$ {brl(v)} (sinc. {dd[8:10]}/{dd[5:7]}), é investimento')
    if any(x['valor'] < 0 for x in D['colchao']): notas.append('conta Caixa no negativo: cobre antes do débito do financiamento')
    if notas: d.text((X0, y), ' · '.join(notas), font=F(22), fill='#94a3b8')
    y += 34 + 60
    # ---- 3) Dívida do cartão
    dv = D['divida']
    y = head(y, 'Dívida do cartão', 'saldo devedor somando parcelas futuras, sem compras novas')
    pc = ' · '.join(f'{k.split(" (")[0]} {brl(v)}' for k, v in sorted(dv['por_cartao'].items(), key=lambda kv: -kv[1]))
    ok = abs(dv['total'] - 39067.79) < 1
    t = f'Hoje R$ {brl(dv["total"])}'
    d.text((X0, y), t, font=F(30, True), fill='white'); xx = X0 + d.textlength(t, font=F(30, True))
    t2 = f'  ·  {pc}  ·  ' + ('confere com R$ 39.068' if ok else f'diferente de R$ 39.068 ({brl(dv["total"]-39067.79)})')
    d.text((xx, y+5), t2, font=F(24), fill='#94a3b8')
    y += 60
    pts = [('agora', dv['total'])] + [(m, v) for m, v in dv['serie']]
    n = len(pts); CH = 230; x0b, x1b = X0, W-80; slot = (x1b-x0b)/n; bw = slot*0.62; vmax = max(v for _, v in pts) or 1
    base = y + CH + 34
    LAB = {0, 6, n-1}   # agora, abr/27, dez/27
    for i, (m, v) in enumerate(pts):
        cx = x0b + slot*i + slot/2; h = max(int(CH*v/vmax), 3)
        col = '#a78bfa' if i == 0 else ('#8b5cf6' if v > dv['total']*0.25 else '#22c55e')
        d.rounded_rectangle((cx-bw/2, base-h, cx+bw/2, base), 8, fill=col)
        lab = 'hoje' if m == 'agora' else f'{MES[int(m[5:])-1]}/{m[2:4]}'
        d.text((cx-d.textlength(lab, font=F(20))/2, base+8), lab, font=F(20), fill='#e2e8f0' if i in LAB else '#94a3b8')
        if i in LAB:
            s = f'R$ {brl(v)}'; d.text((cx-d.textlength(s, font=F(22, True))/2, base-h-30), s, font=F(22, True), fill='white')
    y = base + 44
    fim = next((m for m, v in dv['serie'] if v < 200), None)
    nota = 'Só parcelas já feitas, sem compras novas parceladas'
    inter = sum(v for k, v in dv['por_cartao'].items() if k in PARADOS_NOMES)
    if inter: nota += f' · cartão parado R$ {brl(inter)} sem dado novo, mantido'
    d.text((X0, y), nota, font=F(22), fill='#94a3b8')
    return y + 34 + 60
