#!/usr/bin/env python3
"""Acompanhamento do plano de recuperação (mês corrente).
Uso:  python3 acompanhar.py [--mes AAAA-MM] [--ref AAAA-MM-DD] [--quiet]
Lê o finance.db SOMENTE LEITURA (sqlite mode=ro). Não movimenta nada.
Saída: resumo em markdown (pt-BR) no stdout + plano/status_atual.json."""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
import argparse, calendar, collections, datetime as dt, json, os, re, sqlite3, sys, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DB = caminhos.DB
METAS = os.path.join(caminhos.PLANO, 'metas.json')
STATUS = os.path.join(caminhos.PLANO, 'status_atual.json')
CONFIRMADOS_PATH = os.path.join(caminhos.PLANO, 'pagamentos_confirmados.json')  # pagamentos de fatura confirmados por e-mail do emissor
try: CONFIRMADOS = json.load(open(CONFIRMADOS_PATH)).get('pagamentos', [])
except Exception: CONFIRMADOS = []

FERIADOS = {'2026-01-01','2026-02-16','2026-02-17','2026-04-03','2026-04-21','2026-05-01','2026-06-04','2026-09-07','2026-10-12',
            '2026-11-02','2026-11-15','2026-11-20','2026-12-25','2027-01-01','2027-02-08','2027-02-09','2027-03-26','2027-04-21',
            '2027-05-01','2027-05-27','2027-09-07','2027-10-12','2027-11-02','2027-11-15','2027-11-20','2027-12-25'}

def brl(x):
    s = f"{abs(x):,.0f}".replace(',', '.'); return ('-' if x < -0.5 else '') + 'R$ ' + s
def brl2(x):
    s = f"{abs(x):,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.'); return ('-' if x < 0 else '') + 'R$ ' + s
def dia_util(d):
    while d.weekday() >= 5 or d.isoformat() in FERIADOS: d += dt.timedelta(days=1)
    return d
def ro():
    return sqlite3.connect(f'file:{DB}?mode=ro', uri=True)

def ultima_data_dados(c):
    try:
        r = c.execute("select max(finished_at) from sync_runs where status='SUCCESS'").fetchone()[0]
        return dt.date.fromisoformat(r[:10]) if r else None
    except Exception: return None

def contas_bancarias(c):
    """Saldos e cheque especial do último extrato (raw accounts)."""
    out = []
    try:
        run = c.execute("select max(run_id) from raw_documents where document_type='accounts'").fetchone()[0]
        seen = set()
        for (js,) in c.execute("select json_text from raw_documents where run_id=? and document_type='accounts'", (run,)):
            d = json.loads(js); rs = d.get('results', [d]) if isinstance(d, dict) else d
            for a in rs:
                if not isinstance(a, dict) or a.get('type') != 'BANK' or a.get('id') in seen: continue
                seen.add(a['id']); bd = a.get('bankData') or {}
                out.append(dict(conta=f"{a.get('name')} {a.get('subtype','')[:4]} {a.get('number','')}", saldo=a.get('balance') or 0,
                                limite=bd.get('overdraftContractedLimit'), usado=bd.get('overdraftUsedLimit') or 0,
                                nao_contratado=bd.get('unarrangedOverdraftAmount') or 0))
    except Exception: pass
    return out

def faturas_do_mes(c, mes, ref, pag_banco=()):
    """Faturas com vencimento no mês: pago? em dia? (pagamento visto do lado do cartão)."""
    res = []
    try:
        bills = c.execute("select account_name,substr(due_date,1,10),total_amount_cents/100.0,coalesce(minimum_payment_cents,0)/100.0 from credit_card_bills where substr(due_date,1,7)=?", (mes,)).fetchall()
        PAY = re.compile(r'PAGAMENTO RECEBIDO|PAGTO|PGTO|DEB EM C/C|DEB AUT')
        _apc = perfil.cartoes(c)
        CURTO = {nm: _apc[aid].get('apelido', nm) for aid, nm in c.execute("select account_id, account_name from accounts where type='CREDIT'") if aid in _apc}
        rows = c.execute("select account_name,date,description,-amount_cents/100.0 from transactions where account_type='CREDIT' and amount_cents<0").fetchall()
        for card, due, tot, mn in bills:
            if not tot or tot <= 0.5: continue
            dd = dt.date.fromisoformat(due); lim = dia_util(dd)
            ps = [(dt.date.fromisoformat(d[:10]), v) for a, d, desc, v in rows if a == card and PAY.search((desc or '').upper())
                  and -15 <= (dt.date.fromisoformat(d[:10]) - dd).days <= 12]
            if not ps:  # pagamento ainda não refletido no cartão: procura do lado do banco
                ps = [(dt.date.fromisoformat(d[:10]), v) for nome, d, v in pag_banco if CURTO.get(card, card) in nome
                      and -15 <= (dt.date.fromisoformat(d[:10]) - dd).days <= 12]
            if not ps:  # confirmado por fora (ex.: e-mail do emissor) e ainda não refletido no Pluggy
                ps = [(dt.date.fromisoformat(x['data_pagamento']), float(x['valor'])) for x in CONFIRMADOS
                      if x.get('cartao') == card and x.get('vencimento') == due]
            pago = round(sum(v for _, v in ps), 2)
            primeiro = min((d for d, _ in ps), default=None)
            st = 'pago' if pago >= max(mn, tot - 1) else ('pago parcial' if pago > 0 else 'sem pagamento identificado')
            atraso = bool(primeiro and primeiro > lim) or (not ps and ref > lim + dt.timedelta(days=1))
            res.append(dict(cartao=card, vencimento=due, limite_dia_util=lim.isoformat(), valor=tot, minimo=mn, pago=pago,
                            data_pagamento=primeiro.isoformat() if primeiro else None, situacao=st, atraso=atraso,
                            ainda_no_prazo=(not ps and ref <= lim + dt.timedelta(days=1))))
    except Exception: pass
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mes'); ap.add_argument('--ref', help='data de referência (padrão: data dos dados mais recentes)')
    ap.add_argument('--quiet', action='store_true', help='só imprime se houver alertas')
    ap.add_argument('--so-novos', action='store_true', help='só imprime se surgiu alerta novo desde a última execução (p/ o monitor de hora em hora)')
    a = ap.parse_args()
    hoje = dt.date.today()
    c = ro()
    dados_ate = ultima_data_dados(c) or hoje
    mes = a.mes or min(hoje, dados_ate).strftime('%Y-%m')
    y, m = map(int, mes.split('-')); ndias = calendar.monthrange(y, m)[1]
    ini, fim = dt.date(y, m, 1), dt.date(y, m, ndias)
    ref = dt.date.fromisoformat(a.ref) if a.ref else min(max(dados_ate, ini), fim)
    ref = min(max(ref, ini), fim)
    dia = ref.day; frac = dia / ndias
    completo = ref >= fim  # mês fechado: projeção = realizado
    metas = json.load(open(METAS))
    mm = metas['meses'].get(mes)
    import motor
    tetos_flex = motor.tetos_flex_mes(metas, mes); tetos_fix = motor.tetos_fix_mes(metas, mes)   # 31/10: Agressivo de novembro em diante
    if mm is None:  # fora do horizonte do plano: usa tetos padrão e o primeiro mês do plano
        primeiro = sorted(k for k in metas['meses'] if not metas['meses'][k].get('linha_de_base'))[0]
        mm = dict(metas['meses'][primeiro]); mm['mes'] = mes; mm['fora_do_plano'] = True
    import motor
    erros = []
    try: gastos, renda, extras = motor.gastos(ini.isoformat(), ref.isoformat(), extras=True)
    except Exception as e:
        erros.append(f'falha ao classificar transações: {e}'); gastos, renda, extras = [], [], {}
        traceback.print_exc(file=sys.stderr)
    try: _imp_emp = motor.impostos_empresa(ini.isoformat(), ref.isoformat())
    except Exception: _imp_emp = []
    por = collections.defaultdict(float)
    for x in gastos: por[x['cat_plano']] += x['valor']
    total = round(sum(por.values()), 2)
    renda_mtd = round(sum(x['valor'] for x in renda), 2)
    alertas = []; cats = []
    metas_comp = {'Parcelas antigas (cartão)': mm.get('parcelas_antigas', 0), 'Assinaturas e serviços fixos (cartão)': mm.get('assinaturas_cartao', 0),
                  'Assinaturas': mm.get('assinaturas_digitais', 0)}   # 31/10/2026: assinaturas de apps e IA viraram fixo (previsto do assinaturas.json)
    proj_total = 0.0
    for k in motor.TODAS:
        v = round(por.get(k, 0.0), 2)
        if k in tetos_flex:
            teto = tetos_flex[k]; tipo = 'flexível'; prorata = round(teto * frac, 2)
            proj = v if completo else (max(v, v / frac) if dia >= 7 else max(v, teto))
            if v > teto: alertas.append(dict(tipo='teto_estourado', categoria=k, gasto=v, teto=teto, msg=f'{k}: {brl(v)} já passou do teto do mês ({brl(teto)})'))
            elif dia >= 5 and v > prorata * 1.2 and v - prorata > 150:
                alertas.append(dict(tipo='acima_do_ritmo', categoria=k, gasto=v, teto_pro_rata=prorata, teto=teto,
                                    msg=f'{k}: {brl(v)} até dia {dia}, acima do ritmo ({brl(prorata)} pro-rata de {brl(teto)})'))
        elif k in tetos_fix or k in metas_comp:
            teto = tetos_fix.get(k, metas_comp.get(k)); tipo = 'fixo/comprometido'; prorata = None
            proj = v if completo else max(v, teto)
            if v > teto * 1.1 and v - teto > 100:
                alertas.append(dict(tipo='fixo_acima', categoria=k, gasto=v, teto=teto, msg=f'{k}: {brl(v)} acima do previsto ({brl(teto)})'))
        else:
            teto = 0.0; tipo = 'indesejado' if k in motor.RUINS else 'pontual'; prorata = None; proj = v
        proj_total += proj
        if v or teto: cats.append(dict(categoria=k, tipo=tipo, gasto_mtd=v, teto_mes=teto, teto_pro_rata=prorata, projecao_fim_mes=round(proj, 2),
                                       pct_teto=round(100 * v / teto, 1) if teto else None))
    # teto da semana (segunda a domingo): a partir de 02/11 R$ 1.000 (plano Agressivo); semana de 26/10 a 01/11 no teto antigo
    semana = None
    try:
        seg = ref - dt.timedelta(days=ref.weekday())
        ts = motor.tetos_flex_semana(metas, seg, ndias); teto_s = round(sum(ts.values()), 2)
        gs, _ = motor.gastos(seg.isoformat(), ref.isoformat())
        vs = round(sum(x['valor'] for x in gs if x['cat_plano'] in ts), 2)
        semana = dict(inicio=seg.isoformat(), ate=ref.isoformat(), gasto_flexivel=vs, teto=teto_s, regime=motor.regime_semana(metas, seg))
        if vs > teto_s:
            alertas.append(dict(tipo='teto_semanal_estourado', gasto=vs, teto=teto_s, inicio=seg.isoformat(), data=seg.isoformat(),
                                msg=f'Semana de {seg:%d/%m}: {brl(vs)} no dia a dia, passou do teto da semana ({brl(teto_s)})'))
    except Exception as e:
        erros.append(f'falha no teto semanal: {e}'); traceback.print_exc(file=sys.stderr)
    proj_total = round(proj_total, 2)
    meta_total = mm['gasto_total_meta']
    if total > meta_total:
        alertas.append(dict(tipo='gasto_total_estourado', gasto=total, meta=meta_total, msg=f'Gasto total {brl(total)} já passou da meta do mês ({brl(meta_total)})'))
    elif dia >= 7 and proj_total > meta_total * 1.03:
        alertas.append(dict(tipo='projecao_acima_da_meta', projecao=proj_total, meta=meta_total, msg=f'Projeção de fim de mês {brl(proj_total)} acima da meta ({brl(meta_total)})'))
    # parcelas novas
    novas = [x for x in gastos if x['parcela_nova']]
    for x in novas:
        alertas.append(dict(tipo='parcelamento_novo', data=x['data'], descricao=x['descricao'], valor_parcela=x['valor'], parcela=x['parcela'],
                            msg=f"Parcelamento novo: {x['descricao'].strip()[:40]} em {x['data'][8:10]}/{x['data'][5:7]}, {x['parcela']} de {brl2(x['valor'])}"))
    # juros/multas
    jur = [x for x in gastos if x['juros_alerta']]
    if jur:
        alertas.append(dict(tipo='juros_multas', total=round(sum(x['valor'] for x in jur), 2),
                            itens=[dict(data=x['data'], origem=x['origem'], descricao=x['descricao'], valor=x['valor']) for x in jur],
                            msg='Juros/multas/encargos no mês: ' + ', '.join(f"{x['descricao'].strip()[:30]} {brl2(x['valor'])} ({x['data'][8:10]}/{x['data'][5:7]}, {x['origem']})" for x in jur)
                                + ('. Juros na conta = cheque especial usado no mês anterior' if any(x['origem'].startswith('Banco') for x in jur) else '')))
    # assinaturas (plano/assinaturas.json): cobrança acima do esperado ou cancelada que voltou a cobrar; ausência não gera alerta
    try:
        ASSJ = json.load(open(caminhos.plano('assinaturas.json')))
        _t = lambda x: (str(x.get('recebedor') or '') + ' ' + str(x.get('descricao') or '')).upper()
        for s_ in (ASSJ.get('ativas', []) if mes >= ASSJ.get('vigente_desde', '0000-00') else []):
            its = [x for x in gastos if x['cat_plano'] in ('Assinaturas', 'Assinaturas e serviços fixos (cartão)') and re.search(s_['rx'], _t(x)) and x['data'][:7] == mes]
            v_ = round(sum(x['valor'] for x in its), 2)
            if its and v_ > s_['esperado'] * 1.15 and v_ - s_['esperado'] > 10:
                alertas.append(dict(tipo='assinatura_acima_do_esperado', assinatura=s_['nome'], gasto=v_, esperado=s_['esperado'],
                                    msg=f"{s_['nome']}: cobrou {brl2(v_)} no mês, acima do esperado ({brl2(s_['esperado'])})"))
        for s_ in ASSJ.get('canceladas', []):
            its = [x for x in gastos if x['data'] > s_['cancelada_em'] and re.search(s_['rx'], _t(x)) and x['valor'] > 0]
            if its:
                alertas.append(dict(tipo='assinatura_cancelada_cobrou', assinatura=s_['nome'], gasto=round(sum(x['valor'] for x in its), 2),
                                    msg=f"{s_['nome']} foi cancelada em {s_['cancelada_em'][8:10]}/{s_['cancelada_em'][5:7]} mas cobrou {brl2(sum(x['valor'] for x in its))}"))
    except Exception as e:
        erros.append(f'falha ao checar assinaturas: {e}')
    iof = round(por.get('Juros, multas e IOF', 0) - sum(x['valor'] for x in jur), 2)
    # cheque especial / saldo negativo
    contas = contas_bancarias(c)
    for ct in contas:
        if (ct['usado'] or 0) > 0 or (ct['nao_contratado'] or 0) > 0 or (ct['saldo'] or 0) < 0:
            alertas.append(dict(tipo='cheque_especial', conta=ct['conta'], saldo=ct['saldo'], usado=ct['usado'],
                                msg=f"Cheque especial em uso em {ct['conta']}: saldo {brl2(ct['saldo'])}, limite usado {brl2(ct['usado'] or 0)}"))
    caixa = round(sum(max(ct['saldo'] or 0, 0) for ct in contas), 2)
    # faturas
    fat = faturas_do_mes(c, mes, ref, extras.get('pagamentos_fatura', []))
    for f in fat:
        if f['atraso'] and f['situacao'] != 'sem pagamento identificado':
            alertas.append(dict(tipo='fatura_paga_com_atraso', **f, msg=f"Fatura {f['cartao']} ({brl2(f['valor'])}) venceu {f['vencimento'][8:]}/{f['vencimento'][5:7]} e foi paga em {f['data_pagamento'][8:]}/{f['data_pagamento'][5:7]}: risco de multa/juros"))
        elif f['atraso']:
            alertas.append(dict(tipo='fatura_sem_pagamento', **f, msg=f"Fatura {f['cartao']} ({brl2(f['valor'])}) venceu {f['vencimento'][8:]}/{f['vencimento'][5:7]} e o pagamento não aparece nos dados"))
        elif f['situacao'] == 'pago parcial':
            alertas.append(dict(tipo='fatura_paga_parcial', **f, msg=f"Fatura {f['cartao']}: pago {brl2(f['pago'])} de {brl2(f['valor'])} (o resto vira rotativo)"))
    renda_prev = mm.get('renda_prevista', metas.get('renda_base', 0))
    status = dict(gerado_em=dt.datetime.now().isoformat(timespec='seconds'), mes=mes, data_referencia=ref.isoformat(), dados_ate=dados_ate.isoformat(),
                  dia=dia, dias_no_mes=ndias, fracao_mes=round(frac, 3), linha_de_base=bool(mm.get('linha_de_base')), fora_do_plano=bool(mm.get('fora_do_plano')),
                  gasto_total_mtd=total, meta_gasto_total=meta_total, meta_pro_rata_simples=round(meta_total * frac, 2), projecao_fim_mes=proj_total,
                  renda_mtd=renda_mtd, renda_prevista=renda_prev, saldo_projetado=round(max(renda_mtd, renda_prev) - proj_total, 2),
                  saldo_em_conta=caixa, contas=contas, faturas_do_mes=fat, parcelamentos_novos=len(novas), iof_sem_alerta=iof,
                  semana=semana, plano_oficial=(metas.get('plano_oficial') or {}).get('nome'),
                  # 12/12/2026: impostos da empresa (Nu Empresas, DAS/DARF) = exceção, fora do dia a dia e do gasto_total; só informativo
                  excecoes_fora_do_dia_a_dia=dict(impostos_empresa=round(sum(x['valor'] for x in _imp_emp), 2),
                                                 itens=[dict(data=x['data'], tipo=x['recebedor'], valor=x['valor']) for x in _imp_emp]),
                  categorias=cats, alertas=alertas, erros=erros)
    def chave(al): return '|'.join(str(al.get(k, '')) for k in ('tipo', 'categoria', 'descricao', 'data', 'cartao', 'conta'))
    try:
        ant = json.load(open(STATUS)); ant_keys = set(ant.get('chaves_alertas', [])) if ant.get('mes') == mes else set()
    except Exception: ant_keys = set()
    keys = [chave(al) for al in alertas]
    novos = [al for al, k in zip(alertas, keys) if k not in ant_keys]
    status['chaves_alertas'] = keys; status['alertas_novos'] = novos
    tmp = STATUS + '.tmp'; json.dump(status, open(tmp, 'w'), ensure_ascii=False, indent=1); os.replace(tmp, STATUS)
    if a.quiet and not alertas and not erros: return
    if a.so_novos and not novos and not erros: return
    # ---- markdown
    MES = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez'][m - 1] + f'/{y % 100:02d}'
    L = [f"## Plano de recuperação: {MES} (até {ref:%d/%m}, dia {dia} de {ndias})" + (' (linha de base)' if mm.get('linha_de_base') else '')]
    L.append(f"- **Gasto do mês:** {brl(total)} de {brl(meta_total)} da meta ({100*total/meta_total:.0f}%; pro-rata do dia seria {brl(meta_total*frac)}). Projeção p/ fim do mês: **{brl(proj_total)}**.")
    L.append(f"- **Renda no mês:** {brl(renda_mtd)} (prevista {brl(renda_prev)}). Saldo projetado: **{brl(status['saldo_projetado'])}**. Saldo nas contas: {brl2(caixa)}.")
    L.append(f"- **Parcelamentos novos:** {len(novas)}." + (' Regra é zero.' if novas else ' ✔'))
    L.append('')
    L.append('| Categoria | No mês | Teto | Pro-rata | Projeção |'); L.append('|---|---:|---:|---:|---:|')
    for x in cats:
        flag = ' ⚠️' if any(al.get('categoria') == x['categoria'] for al in alertas) else ''
        L.append(f"| {x['categoria']}{flag} | {brl(x['gasto_mtd'])} | {brl(x['teto_mes']) if x['teto_mes'] else '-'} | {brl(x['teto_pro_rata']) if x['teto_pro_rata'] is not None else '-'} | {brl(x['projecao_fim_mes'])} |")
    L.append('')
    if alertas:
        L.append(f'**Alertas ({len(alertas)}):**'); L += [f"- {'🆕 ' if al in novos and ant_keys else ''}{al['msg']}" for al in alertas]
    else: L.append('**Sem alertas.** ✔')
    pend = [f for f in fat if f['ainda_no_prazo']]
    for f in pend: L.append(f"- (info) Fatura {f['cartao']} de {brl2(f['valor'])} vence/venceu {f['vencimento'][8:]}/{f['vencimento'][5:7]}; pagamento ainda não aparece nos dados (até {dados_ate:%d/%m}).")
    if erros: L += [f'- (erro) {e}' for e in erros]
    print('\n'.join(L))

if __name__ == '__main__':
    try: main()
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        json.dump(dict(gerado_em=dt.datetime.now().isoformat(timespec='seconds'), erros=[repr(e)], alertas=[]), open(STATUS, 'w'), ensure_ascii=False, indent=1)
        print(f'Plano de recuperação: não consegui calcular o acompanhamento ({e}).'); sys.exit(1)
