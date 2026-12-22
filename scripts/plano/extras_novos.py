"""Seções novas do card Saúde financeira (31/10/2026): Compromissos do próximo mês e Placar do casal. Só leitura."""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
import csv, json, os, datetime as dt
AQUI = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(caminhos.REPORTS, 'cartoes_projecao_faturas.csv')
MES = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
MESL = ['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro']
NOMES_FIX = {'Esposa (mesada da casa)': 'Mesada da casa', perfil.chave_contas_fixas(): perfil.rotulo('rotulo_contas_fixas_longo', 'Contas fixas (internet, telefone, proteção do carro, tarifas)')}

def compromissos_dados(ref, D):
    metas = json.load(open(os.path.join(caminhos.PLANO, 'metas.json')))
    nm = ref.month % 12 + 1; ny = ref.year + (ref.month == 12); mk = f'{ny}-{nm:02d}'
    plano = metas['meses'].get(mk, {})
    fat = [f for f in D['faturas'] if f['conta']]; parado = [f for f in D['faturas'] if not f['conta']]
    parc = {}
    for r in csv.DictReader(open(PROJ)):
        if r['fatura_vencimento_mes'] == mk and float(r['parcelas']) > 0: parc[r['cartao']] = float(r['parcelas'])
    fd, fv = D['financiamento']
    fixos = [(NOMES_FIX.get(k, k), v, f'{fd.day:02d}/{fd.month:02d}' if k.startswith('Financiamento') else 'no mês') for k, v in metas['tetos_fixos'].items()]
    renda = plano.get('renda_prevista', metas.get('renda_base', 0))
    tf = sum(f['valor'] for f in fat); tx = sum(v for _, v, _ in fixos)
    return dict(mes=mk, nm=nm, faturas=fat, parado=parado, parcelas=parc, fixos=fixos, renda=renda, total_faturas=tf, total_fixos=tx,
                comprometido=tf + tx, livre=renda - tf - tx, saldo_plano=plano.get('saldo_previsto'))

def desenhar_compromissos(d, y, C, D, W, X0, F, brl):
    def ddmm(s): return f'{s[8:10]}/{s[5:7]}'
    d.text((X0, y), f'Compromissos de {MESL[C["nm"]-1]}', font=F(34, True), fill='white')
    d.text((X0 + d.textlength(f'Compromissos de {MESL[C["nm"]-1]}', font=F(34, True)) + 24, y+8), 'o que já está contratado para o mês, antes de qualquer gasto novo', font=F(24), fill='#94a3b8')
    y += 66
    CV, CVAL, CN = 760, 1150, 1200
    d.text((X0, y), 'Compromisso', font=F(26), fill='#94a3b8'); d.text((CV, y), 'Vence', font=F(26), fill='#94a3b8')
    d.text((CVAL-d.textlength('Valor', font=F(26)), y), 'Valor', font=F(26), fill='#94a3b8'); d.text((CN, y), 'Detalhe', font=F(26), fill='#94a3b8')
    y += 46
    vs = sorted(f['venc'] for f in C['faturas'])
    curto = {'Caixa Visa Infinite': 'Caixa', 'Mercado Pago': 'MP', 'Bradesco Visa Fácil': 'Bradesco'}
    det = ' · '.join(f"{curto.get(f['cartao'], f['cartao'])} {brl(f['valor'])}" + (' previsto' if f['tipo'] == 'previsao' else '') for f in sorted(C['faturas'], key=lambda f: -f['valor']))
    pt = sum(C['parcelas'].values())
    pdet = ' · '.join(f"{curto.get(k, k.split(' ')[0])} {brl(v)}" for k, v in sorted(C['parcelas'].items(), key=lambda kv: -kv[1]))
    linhas = [('Faturas dos cartões', f'{ddmm(vs[0])} a {ddmm(vs[-1])}', C['total_faturas'], det, None)]
    linhas.append(('  dentro delas: parcelas já agendadas', '', pt, pdet + ', já nas faturas', 'sub'))
    for n, v, dv in C['fixos']:
        nota = 'fixo do plano'
        if n.startswith('Contas fixas'): n, nota = 'Contas fixas', perfil.rotulo('rotulo_contas_fixas_curto', 'internet, telefone, proteção do carro, tarifas')
        linhas.append((n, dv, v, nota, None))
    for i, (n, dv, v, nota, tipo) in enumerate(linhas):
        if i % 2 == 0: d.rounded_rectangle((60, y-8, W-60, y+50), 14, fill='#273449')
        sub = tipo == 'sub'; fn = F(26) if sub else F(28); cor = '#94a3b8' if sub else 'white'
        d.text((X0, y+3 if sub else y+2), n, font=fn, fill=cor)
        d.text((CV, y+2), dv, font=F(28), fill='#e2e8f0')
        s = f'({brl(v)})' if sub else f'R$ {brl(v)}'
        d.text((CVAL-d.textlength(s, font=fn), y+3 if sub else y+2), s, font=fn, fill='#94a3b8' if sub else '#e2e8f0')
        maxw = W - 80 - CN
        while d.textlength(nota, font=F(22)) > maxw and ' · ' in nota: nota = ' · '.join(nota.split(' · ')[:-1])
        d.text((CN, y+7), nota, font=F(22), fill='#94a3b8')
        y += 58
    if C['parado']:
        p = C['parado'][0]
        d.text((X0, y+2), f"Fora do total: {p['cartao']} R$ {brl(p['valor'])}, dado parado {p['fonte']} (sem fatura nova no Open Finance)", font=F(22), fill='#94a3b8'); y += 40
    y += 6
    d.rounded_rectangle((60, y-8, W-60, y+56), 16, fill='#334155')
    d.text((X0, y+6), 'Total comprometido', font=F(30, True), fill='white')
    s = f'R$ {brl(C["comprometido"])}'; d.text((CVAL-d.textlength(s, font=F(30, True)), y+6), s, font=F(30, True), fill='white')
    d.text((CN, y+10), f'faturas {brl(C["total_faturas"])} + fixos {brl(C["total_fixos"])}', font=F(24), fill='#cbd5e1')
    y += 56 + 30
    # renda x comprometido x livre
    lv = C['livre']; cl = '#22c55e' if lv >= 0 else '#ef4444'
    cols = [('Renda prevista', f'R$ {brl(C["renda"])}', 'salário na Caixa, por volta de 02/11'),
            ('Comprometido', f'R$ {brl(C["comprometido"])}', f'{100*C["comprometido"]/C["renda"]:.0f}% da renda' if C['renda'] else ''),
            ('Livre para o dia a dia' if lv >= 0 else 'Livre para o dia a dia: falta', f'R$ {brl(abs(lv))}', 'renda menos comprometido', cl)]
    cx = [X0, X0 + 560, X0 + 1120]
    for x0, it in zip(cx, cols):
        lab, val, nota = it[:3]; c = it[3] if len(it) > 3 else '#e2e8f0'
        d.text((x0, y), lab, font=F(24), fill='#94a3b8'); d.text((x0, y+32), val, font=F(40, True), fill=c); d.text((x0, y+84), nota, font=F(22), fill='#94a3b8')
    y += 128
    p = C['comprometido'] / C['renda'] if C['renda'] else 0
    d.rounded_rectangle((X0, y, W-80, y+40), 20, fill='#0f172a')
    fw = int((W-80-X0) * min(p, 1))
    if fw > 40: d.rounded_rectangle((X0, y, X0+fw, y+40), 20, fill='#ef4444' if p > 1 else ('#f59e0b' if p > 0.9 else '#22c55e'))
    y += 56
    import extras_card as _ec; caixa = _ec.soma_grupo(D, 'colchao')   # regra única: só o colchão (reserva)
    notas = ['As faturas de novembro já trazem as compras de outubro no cartão; o que for no cartão em novembro só vence em dezembro.',
             (f'Gasto do dia a dia que sair da conta em novembro vai sair do colchão (R$ {brl(caixa)}).' if lv < 0 else 'O livre é o teto para Pix, débito e boleto do dia a dia no mês.')
             + (f' No plano (por competência) novembro fecha em R$ {brl(C["saldo_plano"])}.' if C.get('saldo_plano') is not None else '')]
    for t in notas: d.text((X0, y), t, font=F(22), fill='#94a3b8'); y += 34
    return y + 60

def placar_dados():
    f = os.path.join(caminhos.PLANO, 'gamificacao.json')
    return json.load(open(f)) if os.path.exists(f) else None

def desenhar_placar(d, y, G, W, X0, F, brl):
    d.line((60, y-20, W-60, y-20), fill='#334155', width=2)
    d.text((X0, y), 'Placar do casal', font=F(34, True), fill='white')
    ini = G['inicio_plano']
    d.text((X0 + d.textlength('Placar do casal', font=F(34, True)) + 24, y+8), f'{perfil.nome("placar", "Placar da família")} rumo ao prêmio · desde {ini[8:10]}/{ini[5:7]}', font=F(24), fill='#94a3b8')
    y += 70
    meta = G['regras']['meta_premio']; tot = G['pontos_total']
    conf = sum(c['pontos'] for c in G['conquistas'] if c.get('confirmado')); prov = tot - conf
    t = f'{tot} pts'; d.text((X0, y), t, font=F(56, True), fill='#c4b5fd'); xx = X0 + d.textlength(t, font=F(56, True)) + 24
    d.text((xx, y+24), f'de {meta} para o prêmio do casal · faltam {max(meta-tot, 0)}', font=F(28), fill='#e2e8f0')
    if prov:
        s = (f'{conf} confirmados + ' if conf else 'todos ') + f'{prov} a confirmar no fechamento do mês'
        d.text((W-80-d.textlength(s, font=F(24)), y+28), s, font=F(24), fill='#94a3b8')
    y += 86
    L = W-80-X0
    d.rounded_rectangle((X0, y, W-80, y+40), 20, fill='#0f172a')
    w1 = int(L*min(conf/meta, 1)); w2 = int(L*min(tot/meta, 1))
    if w2 > w1: d.rounded_rectangle((X0, y, X0+max(w2, 40), y+40), 20, outline='#8b5cf6', width=3, fill='#2e2a4f')
    if w1 > 0: d.rounded_rectangle((X0, y, X0+max(w1, 40), y+40), 20, fill='#8b5cf6')
    for m in (25, 50, 75):
        xm = X0 + L*m/100; d.line((xm, y+8, xm, y+32), fill='#475569', width=2)
    y += 64
    # 3 blocos
    ab = G.get('semana_aberta'); seq = G['sequencia_semanas']; uc = G.get('ultima_conquista')
    blocos = [('Sequência', f'{seq} semana' + ('' if seq == 1 else 's'),
               (f"semana atual no caminho: {brl(ab['mercado_restaurantes'])} de {brl(ab['teto_sequencia'])}" if ab and ab['dentro_sequencia'] else 'mercado + restaurantes no teto semanal')),
              ('Última conquista', (uc['texto'][0].upper() + uc['texto'][1:]) if uc else 'ainda nenhuma',
               (f"+{uc['pontos']} pts" + ('' if uc.get('confirmado') else ' · confirma em 01/11')) if uc else ''),
              ('Próxima chance', 'Novembro sem cheque especial', f"+{G['regras']['pontos']['mes_sem_cheque_especial']} pts se a conta não ficar no negativo")]
    bw = (W-160-2*30)/3
    for i, (lab, val, nota) in enumerate(blocos):
        x0 = X0 + i*(bw+30)
        d.rounded_rectangle((x0, y, x0+bw, y+130), 18, fill='#273449')
        d.text((x0+24, y+16), lab, font=F(22), fill='#94a3b8')
        fv = F(30, True)
        while d.textlength(val, font=fv) > bw-48 and fv.size > 22: fv = F(fv.size-2, True)
        d.text((x0+24, y+46), val, font=fv, fill='white')
        fn = F(21)
        while d.textlength(nota, font=fn) > bw-48 and fn.size > 16: fn = F(fn.size-1)
        d.text((x0+24, y+92), nota, font=fn, fill='#a5b4fc' if i == 1 else '#94a3b8')
    y += 130 + 30
    # regras com o que já rendeu
    P = G['regras']['pontos']
    sem = [s for s in G['semanas'] if s['fechada']]
    pr = sum(s['pontos'] for s in sem)
    pa = sum(c['pontos'] for c in G['conquistas'] if c['tipo'] == 'assinatura_cancelada')
    pp = sum(c['pontos'] for c in G['conquistas'] if c['tipo'] == 'mes_sem_parcelamento')
    mesn = MESL[int(G['mes']['mes'][5:])-1]
    na = len(G['assinaturas_canceladas'])
    linhas = [(f'Semana no teto de restaurantes (+{P["semana_restaurante"]} cada)', pr,
               f"ainda não pontuou · semana atual {brl(ab['restaurantes'])} de {brl(ab['teto_restaurantes'])}, no caminho" if (ab and not pr and ab['dentro_restaurantes'])
               else f"{sum(1 for s in sem if s['pontos'])} de {len(sem)} semanas fechadas"),
              (f'Assinatura cancelada (+{P["assinatura_cancelada"]} cada)', pa,
               f'{na} cobrança recorrente saiu da fatura' if na == 1 else (f'{na} cobranças recorrentes saíram da fatura' if na else 'nenhuma cobrança recorrente sumiu ainda')),
              (f'Mês sem compra parcelada nova (+{P["mes_sem_parcelamento"]})', pp,
               (f'{mesn}' + ('' if G['mes']['fechado'] else ', a confirmar no fechamento de 01/11')) if pp else f'{mesn} teve parcelado novo'),
              (f'Mês sem cheque especial (+{P["mes_sem_cheque_especial"]})', G['mes']['pontos_cheque_especial'],
               f'Caixa ficou em R$ {brl(G["mes"]["cheque_especial"][0]["saldo"])} em {mesn} · novembro vale' if G['mes']['cheque_especial'] else f'{mesn} sem cheque especial')]
    for i, (n, pts, nota) in enumerate(linhas):
        if i % 2 == 0: d.rounded_rectangle((60, y-8, W-60, y+50), 14, fill='#273449')
        d.text((X0, y+2), n, font=F(28), fill='white')
        s = f'+{pts}' if pts else '0'
        d.text((1000-d.textlength(s, font=F(28, True)), y+2), s, font=F(28, True), fill='#c4b5fd' if pts else '#94a3b8')
        d.text((1040, y+7), nota, font=F(22), fill='#94a3b8')
        y += 58
    y += 10
    av = [a for a in G.get('avisos', []) if a.startswith('conta corrente')]
    t = '100 pts liberam o prêmio do casal' + (' · ' + av[0].replace('conta corrente Caixa com lançamentos só até', 'Pix da conta Caixa só até').replace(': Pix dessa conta depois disso ainda não entram nas semanas', ', o resto ainda não entra nas semanas') if av else '')
    d.text((X0, y), t, font=F(22), fill='#94a3b8')
    return y + 34 + 60
