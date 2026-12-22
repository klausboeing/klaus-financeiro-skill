"""Versão celular dos cards (1080 px de largura, uma coluna, fonte grande, uma imagem por seção).
Usado por card_orcamento.py --mobile e card_saude.py --mobile. Só desenha: os números vêm dos renderers."""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil, fontes  # noqa: E402
import os, glob, datetime as dt
from PIL import Image, ImageDraw, ImageFont
W = 1080; M = 24; X0 = 76; XR = W - 76; CW = XR - X0; MAXH = 2000
BG, PANEL, ROW, ROW2, TRACK = '#0f172a', '#1e293b', '#273449', '#334155', '#0f172a'
WHITE, TXT, GREY, LIGHT = 'white', '#e2e8f0', '#94a3b8', '#cbd5e1'
GREEN, AMBER, RED, SOFTRED, PURPLE = '#22c55e', '#f59e0b', '#ef4444', '#c98a8a', '#8b5cf6'
MES = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
MESL = ['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro']
_FC = {}
def F(s, b=False):
    k = (s, b)
    if k not in _FC: _FC[k] = ImageFont.truetype(fontes.caminho(b), s)
    return _FC[k]
def brl(v): s = f"{abs(round(v)):,.0f}".replace(',', '.'); return ("−" if round(v) < 0 else "") + s
def cor(g, l):
    p = g/l if l else 0
    return GREEN if p <= 0.85 else (AMBER if p <= 1 else RED)

class Cv:
    """Tela alta de conteúdo; y avança; breaks marcam onde a página pode ser cortada."""
    def __init__(s):
        s.img = Image.new('RGB', (W, 9000), PANEL); s.d = ImageDraw.Draw(s.img); s.y = 0; s.breaks = [0]; s.hbreaks = set(); s.dry = False
    def brk(s): s.breaks.append(s.y)
    def tw(s, t, f): return s.d.textlength(t, font=f)
    def text(s, x, y, t, f, c):
        if not s.dry: s.d.text((x, y), t, font=f, fill=c)
    def wrap(s, t, f, maxw, strip=True):
        out = []; t = str(t).replace('R$ ', 'R$\u00a0')
        for par in t.split('\n'):
            ws = par.split(' '); cur = ''
            for w in ws:
                c = (cur + ' ' + w) if cur else w
                if s.tw(c, f) <= maxw or not cur: cur = c
                else: out.append(cur); cur = w
            out.append(cur)
        return [l.rstrip(' ·') for l in out] if strip else out
    def para(s, t, size=30, c=GREY, b=False, x=None, maxw=None, gap=10):
        f = F(size, b); x = X0 if x is None else x; maxw = maxw or (XR - x)
        for l in s.wrap(t, f, maxw): s.text(x, s.y, l, f, c); s.y += int(size*1.32)
        s.y += gap
    def rich(s, parts, x=None, maxw=None, gap=10):
        """linha com trechos de cores diferentes; quebra por trecho se não couber"""
        x0 = X0 if x is None else x; maxw = maxw or (XR - x0); xx = x0; lh = max(int(f.size*1.32) for _, f, _ in parts)
        for t, f, c in parts:
            if xx + s.tw(t, f) <= x0 + maxw:
                s.text(xx, s.y, t, f, c); xx += s.tw(t, f); continue
            for i, w in enumerate(s.wrap(t, f, maxw, strip=False)):
                if i or (xx > x0 and xx + s.tw(w, f) > x0 + maxw): s.y += lh; xx = x0; w = w.lstrip(' ·')
                s.text(xx, s.y, w, f, c); xx += s.tw(w, f)
        s.y += lh + gap
    def lr(s, left, right, fl=None, fr=None, cl=WHITE, cr=TXT, x=None, xr=None, gap=10, rparts=None):
        """texto à esquerda (quebra se precisar) e valor alinhado à direita na 1a linha"""
        fl = fl or F(38, True); fr = fr or F(40, True); x = X0 if x is None else x; xr = XR if xr is None else xr
        rparts = rparts or [(right, fr, cr)]
        wr = sum(s.tw(t, f) for t, f, _ in rparts)
        xx = xr - wr; top = s.y
        hmax = max([f.size for _, f, _ in rparts] + [fl.size])
        for t, f, c in rparts: s.text(xx, top + int((hmax - f.size)*0.75), t, f, c); xx += s.tw(t, f)
        s.y = top + int((hmax - fl.size)*0.75)
        for l in s.wrap(left, fl, xr - x - wr - 28): s.text(x, s.y, l, fl, cl); s.y += int(fl.size*1.3)
        s.y = max(s.y, top + int(hmax*1.3)) + gap
    def bar(s, p, c, h=30, p2=None, ticks=(), outline=False, gap=22):
        y = s.y
        if not s.dry:
            s.d.rounded_rectangle((X0, y, XR, y+h), h//2, fill=TRACK)
            if p2 is not None and p2 > p:
                w2 = int(CW*min(p2, 1)); s.d.rounded_rectangle((X0, y, X0+max(w2, h), y+h), h//2, fill='#2e2a4f', outline=c, width=3)
            fw = int(CW*min(p, 1))
            if fw > 0: s.d.rounded_rectangle((X0, y, X0+max(fw, h), y+h), h//2, fill=c)
            for m in ticks: xm = X0 + CW*m; s.d.line((xm, y+6, xm, y+h-6), fill='#475569', width=2)
        s.y += h + gap
    def split_bar(s, a, b, ca, cb, h=26, gap=16):
        y = s.y; tot = a + b
        if not s.dry:
            s.d.rounded_rectangle((X0, y, XR, y+h), h//2, fill=TRACK)
            wa = int(CW*(a/tot if tot else 0))
            if wa > 0: s.d.rounded_rectangle((X0, y, X0+wa, y+h), h//2, fill=ca)
            if wa < CW: s.d.rounded_rectangle((X0+wa, y, XR, y+h), h//2, fill=cb)
        s.y += h + gap
    def badge(s, x, y, t, bg, fg, size=28):
        f = F(size, True); w = s.tw(t, f)
        if not s.dry: s.d.rounded_rectangle((x, y, x+w+36, y+size+18), (size+18)//2, fill=bg); s.d.text((x+18, y+7), t, font=f, fill=fg)
        return x + w + 36
    def corta(s, t, f, maxw=CW):
        """uma linha só: tira itens do fim (separados por ' · ') e indica quantos ficaram de fora"""
        if s.tw(t, f) <= maxw: return t
        ps = t.split(' · '); n = len(ps)
        while len(ps) > 1 and s.tw(' · '.join(ps) + f' · +{n-len(ps)+1}', f) > maxw: ps.pop()
        return ' · '.join(ps) + f' · +{n-len(ps)}' if len(ps) < n else t
    def h2(s, t, sub=None):
        s.brk(); s.hbreaks.add(s.y); s.para(t, 46, WHITE, True, gap=4)
        if sub: s.para(sub, 30, GREY, gap=6)
        s.y += 22
    def box(s, fn, fill=ROW, pad=26, gap=18, quebra=True):
        """desenha fn dentro de um cartão arredondado (mede antes, desenha depois)"""
        y0 = s.y; s.dry = True; s.y = y0 + pad; fn(); h = s.y - y0 - 10 + pad; s.dry = False
        s.d.rounded_rectangle((X0-28, y0, XR+28, y0+h), 22, fill=fill)
        s.y = y0 + pad; fn(); s.y = y0 + h + gap
        if quebra: s.brk()
    def gapy(s, n): s.y += n

def _header(d, titulo, sub, pag, npag, cont):
    d.text((X0, 64), titulo, font=F(48, True), fill=WHITE)
    t = f'{pag} de {npag}'; f = F(30)
    d.text((XR - d.textlength(t, font=f), 78), t, font=f, fill=GREY)
    d.text((X0, 128), sub, font=F(30), fill=GREY)
    y = 186
    d.line((X0-28, y, XR+28, y), fill=ROW2, width=2); y += 34
    if cont: d.text((X0, y), cont + ', continuação', font=F(34, True), fill=LIGHT); y += 64
    return y

def paginar(secoes, titulo, sub, outdir, prefixo):
    """secoes = [(slug, titulo_secao, Cv)]; corta cada uma em páginas de até MAXH e salva. Devolve os caminhos em ordem."""
    os.makedirs(outdir, exist_ok=True)
    for f in glob.glob(os.path.join(outdir, prefixo + '_*.png')): os.remove(f)   # só as imagens deste card, geradas por aqui
    plano = []
    for n, (slug, tsec, cv) in enumerate(secoes, 1):
        fim = cv.y; bks = sorted(set(b for b in cv.breaks if 0 < b < fim)) + [fim]
        partes = []; ini = 0
        while ini < fim:
            orc = MAXH - (220 + (64 if partes else 0)) - 70
            ok = [b for b in bks if ini < b <= ini + orc]
            corte = ok[-1] if ok else min(ini + orc, fim)
            if corte < fim:   # prefere cortar num título de seção, se ele estiver na segunda metade da página
                hs = [b for b in ok if b in cv.hbreaks and b - ini >= 0.45*orc]
                if hs: corte = hs[-1]
            partes.append((ini, corte)); ini = corte
        for i, pr in enumerate(partes): plano.append((n, slug, tsec, i, len(partes), pr, cv, i > 0 and pr[0] not in cv.hbreaks))
    caminhos = []
    for k, (n, slug, tsec, i, np_, (a, b), cv, cont) in enumerate(plano, 1):
        top = 220 + (64 if cont else 0); H = top + (b - a) + 70
        img = Image.new('RGB', (W, H), BG); d = ImageDraw.Draw(img)
        d.rounded_rectangle((M, M, W-M, H-M), 34, fill=PANEL)
        y = _header(d, titulo, sub, k, len(plano), tsec if cont else None)
        img.paste(cv.img.crop((M+6, a, W-M-6, b)), (M+6, y))
        nome = f'{prefixo}_{n}' + ('abcdefgh'[i] if np_ > 1 else '') + f'_{slug}.png'
        p = os.path.join(outdir, nome); img.save(p); caminhos.append(p)
    return caminhos

# ------------------------------------------------------------------ Orçamento
def orcamento(R, outdir):
    ref = R['ref']; ml = f"{MES[ref.month-1]}/{str(ref.year)[2:]}"; sem = R['semana_txt']
    secs = []
    # 1) dia a dia
    c = Cv(); c.h2(f'Dia a dia · {ml}', f'limite, gasto e saldo por categoria · semana {sem}')
    def resumo():
        for tit, lim, g in [(f'Mês · {ml}', R['TLm'], R['TVm']), (f'Semana · {sem}', R['TLs'], R['TVs'])]:
            p = g/lim if lim else 0; c0 = cor(g, lim)
            c.lr(tit, brl(lim-g), rparts=[('saldo ', F(30), GREY), (brl(lim-g), F(44, True), c0)])
            c.bar(p, c0, gap=12)
            c.para(f'{brl(g)} de {brl(lim)} · {p*100:.0f}% usado', 32, LIGHT, gap=22)
    c.box(resumo, fill='#0f766e' if False else ROW2)
    for x in R['cats']:
        def row(x=x):
            p = x['vm']/x['lm'] if x['lm'] else 0; c0 = cor(x['vm'], x['lm']); cs = cor(x['vs'], x['ls'])
            c.lr(x['nome'], '', rparts=[('saldo ', F(30), GREY), (brl(x['lm']-x['vm']), F(42, True), c0)])
            c.bar(p, c0, h=22, gap=14)
            c.rich([(f'{brl(x["vm"])} de {brl(x["lm"])} ', F(32), LIGHT), (f'({p*100:.0f}%)', F(32, True), c0),
                    (f'  ·  semana {brl(x["vs"])} de {brl(x["ls"])}', F(32), LIGHT)], gap=6)
            if x['sub']: c.para(c.corta(x['sub'], F(30)), 30, GREY, gap=2)
            if x['dica']: c.para(x['dica'], 30, SOFTRED if 'estourou' in x['dica'] else c0, gap=4)
        c.box(row)
    def total():
        c.lr('Total', '', rparts=[('saldo ', F(30), '#ccfbf1'), (brl(R['TLm']-R['TVm']), F(44, True), WHITE)])
        c.para(f'Mês: {brl(R["TVm"])} de {brl(R["TLm"])} · Semana: {brl(R["TVs"])} de {brl(R["TLs"])}, sobra {brl(R["TLs"]-R["TVs"])}', 32, WHITE, gap=4)
    c.box(total, fill='#0f766e')
    c.para('Verde: dentro · Amarelo: perto do limite · Vermelho: estourou', 30, GREY)
    secs.append(('dia_a_dia', 'Dia a dia', c))
    # 2) fixos
    c = Cv(); c.h2(f'Fixos do mês · {ml}', 'casa, contas e parcelas que já vêm todo mês')
    for x in R['fixos']:
        def row(x=x):
            top = c.y; f = F(28, True); bw = c.tw(x['st'], f) + 36
            c.badge(XR - bw, top + 2, x['st'], x['bg'], x['fg'])
            c.lr(x['nome'], '', fl=F(36, True), xr=XR - bw, gap=6)
            c.para(f'Previsto {brl(x["prev"])} · Pago {brl(x["pago"])}', 34, TXT, gap=6)
            if x['st'] == 'a pagar' and x['prev']: c.para('ainda não caiu no mês', 30, GREY, gap=4)
            if x['sub']: c.para(x['sub'], 30, GREY, gap=4)
            for t, cc in x['extras']: c.para(t, 30, cc, gap=4)
        c.box(row)
    def sub():
        c.lr('Subtotal fixos', '', rparts=[(R['falta_txt'], F(32), LIGHT)])
        c.para(f'Previsto {brl(R["SPv"])} · Pago {brl(R["SPg"])}', 36, WHITE, True, gap=4)
    c.box(sub, fill=ROW2)
    c.para('Status: pago, parcial, a pagar, acima do previsto', 30, GREY)
    secs.append(('fixos', 'Fixos do mês', c))
    # 3) mês completo + plano
    c = Cv(); c.h2(f'Mês completo · {ml}')
    def tiles():
        for lab, val, nota, cc in R['cols']:
            c.para(lab, 30, GREY, gap=0); c.para(val, 56, cc, True, gap=0); c.para(nota, 30, GREY, gap=18)
    c.box(tiles)
    p = R['p_saidas']; cb = GREEN if p <= 0.9 else (AMBER if p <= 1 else RED)
    c.brk(); c.para('Saídas vs renda', 36, WHITE, True, gap=8)
    c.bar(p, cb, h=34, p2=R['p_saidas_prev'], gap=12)
    c.para(R['saidas_txt'], 32, (SOFTRED if cb == RED else cb), gap=26)
    c.brk(); c.para(R['forma_tit'], 36, WHITE, True, gap=8)
    c.para(R['forma_cartao'], 32, '#a78bfa', gap=2); c.para(R['forma_conta'], 32, '#60a5fa', gap=12)
    c.split_bar(R['vc'], R['vb'], PURPLE, '#3b82f6')
    c.para(R['forma_leg'], 30, LIGHT, gap=30)
    c.h2(f'Plano vs realizado · {ml}', R['plano_sub'])
    for nm, pv, rv, sinal, nota in R['LIN']:
        def row(nm=nm, pv=pv, rv=rv, sinal=sinal, nota=nota):
            df = rv - pv; bom = df * sinal >= 0; saldo = nota == 'saldo'
            cd_ = (GREEN if bom else RED) if saldo else ('#86efac' if bom else SOFTRED)
            if abs(df) < 0.5: cd_ = GREY
            c.lr(nm, ('+' if df >= 0.5 else '') + brl(df), fr=F(42, True), cr=cd_)
            cv_ = lambda v: ((RED if v < 0 else GREEN) if saldo else TXT)
            c.rich([('Plano ', F(32), GREY), (brl(pv), F(34, True), cv_(pv)), ('  ·  Realizado ', F(32), GREY), (brl(rv), F(34, True), cv_(rv))], gap=4)
            if saldo: c.para('pior que o plano' if df < 0 else 'melhor que o plano', 30, SOFTRED if df < 0 else '#86efac', gap=2)
            elif nota: c.para(nota, 30, GREY, gap=2)
            elif abs(df) >= 0.5: c.para(('acima' if df > 0 else 'abaixo') + (' do plano' if R['tem_plano'] else ' do teto'), 30, GREY, gap=2)
        c.box(row, fill=ROW2 if nota == 'saldo' else ROW)
    for t in R['plano_txt']: c.para(t, 30, LIGHT, gap=6)
    secs.append(('mes_plano', 'Mês completo e plano', c))
    return paginar(secs, 'Orçamento do mês', f'valores em R$ · atualizado em {ref.day:02d}/{ref.month:02d}', outdir, 'orcamento')

# ------------------------------------------------------------------ Saúde financeira
def saude(ref, D, C, G, rodape, outdir):
    ddmm = lambda s: f'{s[8:10]}/{s[5:7]}'
    secs = []
    # 1) compromissos
    c = Cv(); c.h2(f'Compromissos de {MESL[C["nm"]-1]}', 'o que já está contratado para o mês, antes de qualquer gasto novo')
    vs = sorted(f['venc'] for f in C['faturas'])
    curto = {'Caixa Visa Infinite': 'Caixa', 'Mercado Pago': 'Mercado Pago', 'Bradesco Visa Fácil': 'Bradesco'}
    def fat():
        c.lr('Faturas dos cartões', f'R$ {brl(C["total_faturas"])}')
        c.para(f'vencem de {ddmm(vs[0])} a {ddmm(vs[-1])}', 32, LIGHT, gap=6)
        c.para(' · '.join(f"{curto.get(f['cartao'], f['cartao'])} {brl(f['valor'])}" + (' (previsão)' if f['tipo'] == 'previsao' else '') for f in sorted(C['faturas'], key=lambda f: -f['valor'])), 30, GREY, gap=8)
        pt = sum(C['parcelas'].values())
        c.para(f'Dentro delas, parcelas já agendadas: R$ {brl(pt)} (' + ' · '.join(f"{curto.get(k, k.split(' ')[0])} {brl(v)}" for k, v in sorted(C['parcelas'].items(), key=lambda kv: -kv[1])) + ')', 30, GREY, gap=2)
    c.box(fat)
    def fix():
        c.para('Fixos do plano', 30, GREY, gap=10)
        for n, v, dv in C['fixos']:
            if n.startswith('Contas fixas'): n = 'Contas fixas'
            c.lr(n, '', fl=F(36), rparts=[(f'R$ {brl(v)}', F(38, True), TXT)], gap=0)
            c.para(('vence ' + dv) if dv != 'no mês' else 'no mês', 28, GREY, gap=12)
        c.para('Contas fixas: ' + perfil.rotulo('rotulo_contas_fixas_curto', 'internet, telefone, proteção do carro e tarifas'), 28, GREY, gap=0)
    c.box(fix)
    if C['parado']:
        p = C['parado'][0]; c.para(f"Fora do total: {p['cartao']} R$ {brl(p['valor'])}, dado parado {p['fonte']} (sem fatura nova no Open Finance)", 30, GREY, gap=16); c.brk()
    def tot():
        c.lr('Total comprometido', f'R$ {brl(C["comprometido"])}', fr=F(42, True), cr=WHITE)
        c.para(f'faturas {brl(C["total_faturas"])} + fixos {brl(C["total_fixos"])}', 30, LIGHT, gap=0)
    c.box(tot, fill=ROW2)
    lv = C['livre']; cl = GREEN if lv >= 0 else RED; p = C['comprometido']/C['renda'] if C['renda'] else 0
    def tiles():
        for lab, val, nota, cc in [('Renda prevista', f'R$ {brl(C["renda"])}', 'salário na Caixa, por volta de 02/11', TXT),
                                   ('Comprometido', f'R$ {brl(C["comprometido"])}', f'{100*p:.0f}% da renda', TXT),
                                   ('Livre para o dia a dia' + ('' if lv >= 0 else ': falta'), f'R$ {brl(abs(lv))}', 'renda menos comprometido', cl)]:
            c.para(lab, 30, GREY, gap=0); c.para(val, 54, cc, True, gap=0); c.para(nota, 30, GREY, gap=16)
        c.bar(p, RED if p > 1 else (AMBER if p > 0.9 else GREEN), h=34, gap=4)
    c.box(tiles)
    caixa = sum(x['valor'] for x in D['colchao']); import extras_card as _ec; colc_ = _ec.soma_grupo(D, 'colchao')
    c.para('As faturas de novembro já trazem as compras de outubro no cartão; o que for no cartão em novembro só vence em dezembro.', 30, GREY, gap=8)
    c.para((f'Gasto do dia a dia que sair da conta em novembro vai sair do colchão (R$ {brl(colc_)}).' if lv < 0 else 'O livre é o teto para Pix, débito e boleto do dia a dia no mês.')
           + (f' No plano (por competência) novembro fecha em R$ {brl(C["saldo_plano"])}.' if C.get('saldo_plano') is not None else ''), 30, GREY)
    secs.append(('compromissos', f'Compromissos de {MESL[C["nm"]-1]}', c))
    # 2) faturas, colchão, dívida
    c = Cv(); c.h2('Próximas faturas', 'o que vence nos cartões no próximo mês')
    BGc = {'fechada': ('#14532d', '#bbf7d0'), 'previsao': ('#78350f', '#fde68a'), 'parado': ('#475569', '#e2e8f0')}
    TF = 0
    for f in D['faturas']:
        def row(f=f):
            c.lr(f['cartao'], f'R$ {brl(f["valor"])}', cr=TXT if f['conta'] else GREY)
            lab = {'fechada': 'fatura fechada', 'previsao': 'previsão', 'parado': 'dado parado'}[f['tipo']]
            top = c.y; xe = c.badge(X0, top, lab, *BGc[f['tipo']], size=26)
            v = ('vence ' + ddmm(f['venc'])) if f['venc'] else 'sem data'
            c.text(xe + 18, top + 6, v, F(32), LIGHT); c.y = top + 60
            nota = f['fonte'].replace('fatura fechada ', '').strip('()') if f['tipo'] == 'fechada' else f['fonte'].replace('previsão ', '').strip('()')
            if f['tipo'] == 'parado': nota += ', fora do total'
            c.para(nota, 30, GREY, gap=2)
        c.box(row)
        if f['conta']: TF += f['valor']
    fol = caixa - TF
    def tf():
        c.lr('Total das próximas faturas', f'R$ {brl(TF)}', fr=F(42, True), cr=WHITE)
        c.para(f'dinheiro em conta R$ {brl(caixa)} · ' + ('sobra' if fol >= 0 else 'falta') + f' R$ {brl(abs(fol))}', 32, GREEN if fol >= 0 else RED, gap=0)
    c.box(tf, fill=ROW2); c.gapy(24)
    import extras_card as _ec
    colc = _ec.soma_grupo(D, 'colchao'); _dia = _ec.grupo(D, 'dia')
    c.h2('Colchão', 'reserva separada das contas do dia a dia, com a data de cada saldo')
    for x in _ec.grupo(D, 'colchao') + [dict(nome='Contas do dia a dia', valor=sum(z['valor'] for z in _dia), nota=' · '.join(f"{z['nome'].replace(' conta corrente', '').replace(' conta', '')} {brl(z['valor'])}" for z in _dia) + ', fora do colchão')]:
        def row(x=x):
            neg = x['valor'] < 0
            c.lr(x['nome'], f'R$ {brl(x["valor"])}', cr=RED if neg else TXT)
            if neg: top = c.y; c.badge(X0, top, 'cheque especial', '#7f1d1d', '#fecaca', size=26); c.y = top + 60
            c.para(x['nota'], 30, GREY, gap=0)
        c.box(row)
    fd, fv = D['financiamento']; need = TF + fv; pc = caixa/need if need else 0; cb = GREEN if pc >= 1.2 else (AMBER if pc >= 1 else RED)
    def tc():
        c.lr('Total do colchão', f'R$ {brl(colc)}', fr=F(42, True), cr=WHITE)
    c.box(tc, fill=ROW2)
    c.brk(); c.lr('Cobertura', f'{pc*100:.0f}%', fl=F(36, True), fr=F(40, True), cr=cb, gap=6)
    c.bar(pc, cb, h=34, gap=10)
    c.para(f'cobre a próxima fatura + financiamento de {fd.day:02d}/{fd.month:02d} (R$ {brl(TF)} + R$ {brl(fv)} = R$ {brl(need)})', 30, cb, gap=10)
    for n, v, dd in D['investimentos']:
        c.para(f'Fora do colchão: fundo {n.title().replace("Fmp", "FMP")[:30]} R$ {brl(v)} (sinc. {dd[8:10]}/{dd[5:7]}), é investimento.', 30, GREY, gap=4)
    if any(x['valor'] < 0 for x in D['colchao']): c.para('Conta Caixa no negativo: cobre antes do débito do financiamento.', 30, GREY, gap=4)
    c.gapy(30)
    dv = D['divida']
    c.h2('Dívida do cartão', 'saldo devedor somando parcelas futuras, sem compras novas')
    c.para(f'Hoje R$ {brl(dv["total"])}', 54, WHITE, True, gap=4)
    ok = abs(dv['total'] - 39067.79) < 1
    c.para(' · '.join(f'{k.split(" (")[0]} {brl(v)}' for k, v in sorted(dv['por_cartao'].items(), key=lambda kv: -kv[1])) + (' · confere com R$ 39.068' if ok else ''), 30, GREY, gap=20)
    pts = [('hoje', dv['total'])] + [(f'{MES[int(m[5:])-1]}/{m[2:4]}', v) for m, v in dv['serie']]
    vmax = max(v for _, v in pts) or 1; fl = F(30); LW = 130; VW = 170
    def graf():
        for i, (lab, v) in enumerate(pts):
            y = c.y; colr = '#a78bfa' if i == 0 else (PURPLE if v > dv['total']*0.25 else GREEN)
            c.text(X0, y, lab, fl, TXT if i == 0 else LIGHT)
            bw = int((CW - LW - VW) * v / vmax)
            if not c.dry and bw > 0: c.d.rounded_rectangle((X0+LW, y+6, X0+LW+max(bw, 12), y+32), 10, fill=colr)
            s = brl(v); c.text(XR - c.tw(s, F(30, True)), y, s, F(30, True), WHITE if i == 0 else TXT)
            c.y += 50
    c.box(graf)
    nota = 'Só parcelas já feitas, sem compras novas parceladas. Caixa termina em jun/27, Mercado Pago em nov/27.'
    inter = sum(v for k, v in dv['por_cartao'].items() if k in {r_.get('apelido') for r_ in perfil.carregar().get('cartoes', []) if r_.get('parado')})
    if inter: nota += f' Inter R$ {brl(inter)} sem dado novo, mantido.'
    c.para(nota, 30, GREY)
    secs.append(('faturas_colchao_divida', 'Faturas, colchão e dívida', c))
    # 3) placar
    if G:
        c = Cv(); ini = G['inicio_plano']
        c.h2('Placar do casal', f'{perfil.nome("placar", "Placar da família")} rumo ao prêmio · desde {ini[8:10]}/{ini[5:7]}')
        meta = G['regras']['meta_premio']; tot = G['pontos_total']
        conf = sum(x['pontos'] for x in G['conquistas'] if x.get('confirmado')); prov = tot - conf
        c.para(f'{tot} pts', 96, '#c4b5fd', True, gap=0)
        c.para(f'de {meta} para o prêmio do casal · faltam {max(meta-tot, 0)}', 36, TXT, gap=6)
        if prov: c.para((f'{conf} confirmados + ' if conf else 'todos os ') + f'{prov} a confirmar no fechamento do mês', 30, GREY, gap=16)
        c.bar(conf/meta, PURPLE, h=40, p2=tot/meta, ticks=(.25, .5, .75), gap=34)
        ab = G.get('semana_aberta'); seq = G['sequencia_semanas']; uc = G.get('ultima_conquista')
        blocos = [('Sequência', f'{seq} semana' + ('' if seq == 1 else 's'),
                   (f"semana atual no caminho: {brl(ab['mercado_restaurantes'])} de {brl(ab['teto_sequencia'])} em mercado + restaurantes" if ab and ab['dentro_sequencia'] else 'mercado + restaurantes no teto semanal'), GREY),
                  ('Última conquista', (uc['texto'][0].upper() + uc['texto'][1:]) if uc else 'ainda nenhuma',
                   (f"+{uc['pontos']} pts" + ('' if uc.get('confirmado') else ' · confirma em 01/11')) if uc else '', '#a5b4fc'),
                  ('Próxima chance', 'Novembro sem cheque especial', f"+{G['regras']['pontos']['mes_sem_cheque_especial']} pts se a conta não ficar no negativo", GREY)]
        for lab, val, nota, cn in blocos:
            def bl(lab=lab, val=val, nota=nota, cn=cn):
                c.para(lab, 30, GREY, gap=2); c.para(val, 40, WHITE, True, gap=4)
                if nota: c.para(nota, 30, cn, gap=0)
            c.box(bl)
        c.gapy(10); c.brk(); c.hbreaks.add(c.y)
        c.para('Como os pontos saem', 36, WHITE, True, gap=14)
        P = G['regras']['pontos']; sem = [s for s in G['semanas'] if s['fechada']]
        pr = sum(s['pontos'] for s in sem); pa = sum(x['pontos'] for x in G['conquistas'] if x['tipo'] == 'assinatura_cancelada')
        pp = sum(x['pontos'] for x in G['conquistas'] if x['tipo'] == 'mes_sem_parcelamento')
        mesn = MESL[int(G['mes']['mes'][5:])-1]; na = len(G['assinaturas_canceladas'])
        linhas = [(f'Semana no teto de restaurantes (+{P["semana_restaurante"]} cada)', pr,
                   f"ainda não pontuou · semana atual {brl(ab['restaurantes'])} de {brl(ab['teto_restaurantes'])}, no caminho" if (ab and not pr and ab['dentro_restaurantes'])
                   else f"{sum(1 for s in sem if s['pontos'])} de {len(sem)} semanas fechadas"),
                  (f'Assinatura cancelada (+{P["assinatura_cancelada"]} cada)', pa,
                   f'{na} cobrança recorrente saiu da fatura' if na == 1 else (f'{na} cobranças recorrentes saíram da fatura' if na else 'nenhuma cobrança recorrente sumiu ainda')),
                  (f'Mês sem compra parcelada nova (+{P["mes_sem_parcelamento"]})', pp,
                   (f'{mesn}' + ('' if G['mes']['fechado'] else ', a confirmar no fechamento de 01/11')) if pp else f'{mesn} teve parcelado novo'),
                  (f'Mês sem cheque especial (+{P["mes_sem_cheque_especial"]})', G['mes']['pontos_cheque_especial'],
                   f'Caixa ficou em R$ {brl(G["mes"]["cheque_especial"][0]["saldo"])} em {mesn} · novembro vale' if G['mes']['cheque_especial'] else f'{mesn} sem cheque especial')]
        for n, pts_, nota in linhas:
            def rw(n=n, pts_=pts_, nota=nota):
                c.lr(n, f'+{pts_}' if pts_ else '0', fl=F(34, True), fr=F(40, True), cr='#c4b5fd' if pts_ else GREY, gap=4)
                c.para(nota, 30, GREY, gap=0)
            c.box(rw, quebra=False)
        av = [x for x in G.get('avisos', []) if x.startswith('conta corrente')]
        c.para('100 pts liberam o prêmio do casal.' + (' ' + av[0].replace('conta corrente Caixa com lançamentos só até', 'Pix da conta Caixa só até').replace(': Pix dessa conta depois disso ainda não entram nas semanas', ', o resto ainda não entra nas semanas.') if av else ''), 30, GREY, gap=24)
        c.brk()
        if not c.dry: c.d.line((X0, c.y, XR, c.y), fill=ROW2, width=2)
        c.gapy(24)
        for t in rodape: c.para(t, 28, GREY, gap=8)
        secs.append(('placar', 'Placar do casal', c))
    return paginar(secs, 'Saúde financeira', f'valores em R$ · atualizado em {ref.day:02d}/{ref.month:02d}', outdir, 'saude')
