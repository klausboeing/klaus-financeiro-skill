#!/usr/bin/env python3
"""Card que explica o plano Agressivo (novo orçamento) e por que ele faz sentido.

Um PNG por tema (--partes), mobile 1080 px (2160 px com --hd), no estilo visual aprovado do
respiro/fechamento (estilo copiado aqui, sem importar o respiro). Pensado para o casal:
sem nomes de terceiros e sem o valor do colchão (só meses de cobertura).

Fontes (só leitura): metas.json, assinaturas.json, gamificacao.json,
reports/cartoes_parcelamentos_ativos.csv, finance.db (via extras_card.dados) e o JSON do
respiro de outubro (rodado em subprocesso, só leitura).

Uso: python3 card_plano_explicado.py --hd --partes <FINANCEIRO_DIR>/saida/plano_explicado
"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil, fontes  # noqa: E402
import argparse, collections, csv, datetime as dt, json, os, re, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = caminhos.ANALISE
sys.path.insert(0, HERE)

MES3 = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

ap = argparse.ArgumentParser()
ap.add_argument('--hd', action='store_true')
ap.add_argument('--partes', default=caminhos.saida('plano_explicado'))
ap.add_argument('--ref', default='2026-10-31', help='último dia do mês de partida (outubro)')
ap.add_argument('--meta', default='2027-05', help='mês da meta de zerar os cartões')
a = ap.parse_args()
hoje = dt.date.today()
REF = dt.date.fromisoformat(a.ref)
YM_REF = a.ref[:7]

def addm(ym, k):
    y, m = int(ym[:4]), int(ym[5:7]) - 1 + k
    return f'{y + m // 12}-{m % 12 + 1:02d}'
def mdiff(a_, b_): return (int(b_[:4]) - int(a_[:4])) * 12 + int(b_[5:7]) - int(a_[5:7])
YM0 = addm(YM_REF, 1)          # primeiro mês do plano (nov/26)

def brl(v):  return f'{v:,.0f}'.replace(',', '.')
def brl2(v): return f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
def R(v):  return 'R$\u00a0' + brl(v)
def Rs(v): return ('-' if round(v) < 0 else '') + R(abs(v))
MESL = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
def R2(v): return 'R$\u00a0' + brl2(v)
def mtxt(ym): return f'{MES3[int(ym[5:7]) - 1]}/{ym[2:4]}'
def pct(x): return f'{x * 100:.0f}%'
def dm(s): return f'{s[8:10]}/{s[5:7]}'

# ---------------------------------------------------------------- dados reais
metas = json.load(open(os.path.join(caminhos.PLANO, 'metas.json')))
PO = metas['plano_oficial']
MM = metas['meses']
M0 = MM[YM0]
TF = metas['tetos_fixos']
TFLEX = metas['tetos_flexiveis']
TFLEX_ANT = PO['anterior']['tetos_flexiveis']
MEDIA = metas.get('media_jul_set_flexiveis', {})
ASS = json.load(open(os.path.join(caminhos.PLANO, 'assinaturas.json')))
GAM = json.load(open(os.path.join(caminhos.PLANO, 'gamificacao.json')))

# respiro de outubro (só leitura, subprocesso)
def respiro_json():
    tmp = tempfile.mkdtemp(prefix='plano_')
    r = subprocess.run([sys.executable, os.path.join(HERE, 'card_orcamento_respiro.py'), '--ref', a.ref,
                        '--out', os.path.join(tmp, 'r.png')], cwd=HERE, capture_output=True, text=True, timeout=600)
    if r.returncode != 0: sys.exit('respiro falhou: ' + r.stderr[-800:])
    dec = json.JSONDecoder()
    for i in [m.start() for m in re.finditer(r'(?m)^\{', r.stdout)][::-1]:
        try: return dec.raw_decode(r.stdout[i:])[0]
        except ValueError: continue
    sys.exit('respiro não imprimiu JSON')
RJ = respiro_json()
OUT_CAT = {d['categoria']: d for d in RJ['dia_a_dia']}
OUT_FIX = {f['conta']: f for f in RJ['fixos']}

# dívida e colchão (finance.db via extras_card, só leitura)
_argv = sys.argv; sys.argv = [sys.argv[0]]
import extras_card
D = extras_card.dados(REF)
sys.argv = _argv
DV = D['divida']
SERIE = dict(DV['serie'])
COLCHAO = extras_card.soma_grupo(D, 'colchao')
# dívida no fim de outubro: retrato do fechamento, se existir; senão o saldo atual
DIV_OUT, DIV_OUT_FONTE = DV['total'], f'saldo sincronizado em {dm(str(DV["sinc"]))}'
_fj = caminhos.saida('fechamento', 'fech.json')
try:
    _f = json.load(open(_fj))
    if _f.get('ref') == a.ref: DIV_OUT, DIV_OUT_FONTE = _f['divida']['fim'], 'retrato de 31/10'
except Exception:
    pass

# parcelas antigas (já feitas) por mês e quando acabam
ATIVOS = list(csv.DictReader(open(os.path.join(ROOT, 'reports', 'cartoes_parcelamentos_ativos.csv'))))
def parcelas_mes(ym):
    s = 0
    for r in ATIVOS:
        n = int(r['parcela_atual']) + mdiff(r['ultima_fatura_com_parcela'], ym)
        if int(r['parcela_atual']) <= n <= int(r['total_parcelas']) and n > int(r['parcela_atual']) or (ym == r['ultima_fatura_com_parcela']):
            s += float(r['valor_parcela'])
    return round(s, 2)
CURVA = []
ym = YM0
while True:
    v = parcelas_mes(ym)
    CURVA.append((ym, v))
    if v == 0 or len(CURVA) > 24: break
    ym = addm(ym, 1)
CURVA = [c for c in CURVA if c[1] > 0]
FIM = collections.defaultdict(lambda: [0, 0.0])
for r in ATIVOS:
    last = r['fatura_da_ultima_parcela']
    FIM[last][0] += 1; FIM[last][1] += float(r['valor_parcela'])
ACABA_1, ACABA_2 = FIM[YM0], FIM[addm(YM0, 1)]

# economia das assinaturas (cortes de 31/10)
CANC = sum(x['valor'] for x in ASS['canceladas'])
REB = [(x['nome'], x['de'] - x['para']) for x in ASS['rebaixadas']]
ECON_ASS = CANC + sum(v for _, v in REB)

# plano de novembro
RENDA = M0['renda_prevista']
FIXOS = M0['fixos']; ASSD = M0['assinaturas_digitais']
CART = M0['fatura_comprometida']; PARC0 = M0['parcelas_antigas']; CART_FIX = M0['assinaturas_cartao']
DIA = PO['dia_a_dia_mes']; SEM = PO['teto_semanal']
SAIDA_PLANO = M0['gasto_total_meta']; SOBRA0 = M0['saldo_previsto']

# ---------------------------------------------------------------- caixa real, dia a dia (estimativa)
# Regra segura aprovada pelo usuário em 01/11/2026: novembro sem antecipar (as faturas de 10 a 14/11 trazem os
# gastos de outubro); R$ 2.600 da reserva uma vez, até 12/11; devolve R$ 1.300 em dez e R$ 1.300 em jan;
# a partir de dez, antecipa só no dia 15, depois de separar o dia a dia que falta e um piso de R$ 1.000.
import calendar
COLCHAO_NOV, COLCHAO_DIA, DEVOLVE, PISO, DIA_ANT = 2600, 12, {addm(YM0, 1): 1300, addm(YM0, 2): 1300}, 1000, 15
FERIADOS = {'01-01', '04-21', '05-01', '09-07', '10-12', '11-02', '11-15', '12-25'}
def dia_salario(ym):        # 1º dia útil (o histórico mostra o salário sempre no 1º dia útil)
    d = dt.date(int(ym[:4]), int(ym[5:7]), 1)
    while d.weekday() >= 5 or d.strftime('%m-%d') in FERIADOS: d += dt.timedelta(days=1)
    return d.day
Q_CART = RJ['cartao'] / (RJ['cartao'] + RJ['conta'])      # parte do dia a dia que foi no cartão em outubro
INTER = sum(v for k, v in DV['por_cartao'].items() if k.startswith('Inter'))   # cartão parado, fora da conta
FAT0 = [(int(f['venc'][8:10]), f['valor']) for f in D['faturas'] if f.get('conta') and f.get('venc', '') and f['venc'][:7] == YM0]
SALDO_USO0 = extras_card.soma_grupo(D, 'dia')
def _ev_caixa(ym):
    E = collections.defaultdict(float); s_ = dia_salario(ym); mm_ = MM.get(ym, {})
    E[s_] += mm_.get('renda_prevista', RENDA)
    cfix_k = perfil.chave_contas_fixas(metas); agua, cfix = TF['Água, luz e gás'], TF[cfix_k]
    E[max(2, s_)] -= 280 + 133                      # Pix de água/gás e conta fixa do começo do mês (histórico)
    E[5] -= TF['Financiamento da casa']; E[10] -= TF['Esposa (mesada da casa)']
    E[10] -= 116; E[11] -= agua - 280; E[13] -= cfix - 133 - 116
    if ym == YM0:
        for d_, v_ in FAT0: E[d_] -= v_
    else:                                           # parcelas + fixos no cartão + assinaturas + dia a dia do mês anterior no cartão
        tot = mm_.get('fatura_comprometida', parcelas_mes(ym) + CART_FIX) + ASSD + DIA * Q_CART
        E[10] -= 24; E[11] -= (tot - 24) * 0.75; E[14] -= (tot - 24) * 0.25
    if ym == YM0: E[COLCHAO_DIA] += COLCHAO_NOV
    if ym in DEVOLVE: E[DIA_ANT - 1] -= DEVOLVE[ym]
    return E
CAIXA = []; _b = SALDO_USO0; _prep = 0.0; ym = YM0
while ym <= a.meta:
    y_, m_ = int(ym[:4]), int(ym[5:7]); nd = calendar.monthrange(y_, m_)[1]; E = _ev_caixa(ym); s_ = dia_salario(ym)
    ant = 0; mn = None; fim_div = max(0.0, SERIE.get(ym, INTER) - INTER)
    for d_ in range(1, nd + 1):
        _b += E.get(d_, 0) - DIA * (1 - Q_CART) / nd
        if ym != YM0 and d_ == DIA_ANT:
            livre = _b - DIA * (1 - Q_CART) * (nd - d_) / nd - 150 - PISO   # 150: dias antes do próximo salário
            falta_ = max(0.0, fim_div - _prep)
            ant = 0 if falta_ <= 0.5 else falta_ if falta_ <= livre else max(0, int(livre // 100) * 100)
            _b -= ant; _prep += ant
        if d_ >= s_ and (mn is None or _b < mn[0]): mn = (_b, d_)
    CAIXA.append(dict(ym=ym, ant=ant, prep=_prep, min=mn[0], min_dia=mn[1], fim=_b, div=SERIE.get(ym),
                      falta=max(0.0, fim_div - _prep), colchao=COLCHAO_NOV if ym == YM0 else -DEVOLVE.get(ym, 0), sal=s_))
    ym = addm(ym, 1)
CX0 = CAIXA[0]
# novembro sem a reserva, só para contar a história (mesma conta, sem os R$ 2.600)
_b = SALDO_USO0; E = _ev_caixa(YM0); E[COLCHAO_DIA] -= COLCHAO_NOV
for d_ in range(1, calendar.monthrange(int(YM0[:4]), int(YM0[5:7]))[1] + 1): _ndn = calendar.monthrange(int(YM0[:4]), int(YM0[5:7]))[1]; _b += E.get(d_, 0) - DIA * (1 - Q_CART) / _ndn
NOV_SEM_RESERVA = _b

# ---------------------------------------------------------------- desenho (estilo respiro, copiado)
K = 2 if a.hd else 1
W = 1080
M = 36
P = 32
GAP = 110
BG, PAN, ZEB, TOT = '#0f172a', '#1e293b', '#273449', '#334155'
TXT, CINZA, LINHA, CLARO = '#e2e8f0', '#94a3b8', '#2c3a50', '#cbd5e1'
AZ, AZ2, AZ3 = '#7c9cc4', '#a9bdd8', '#4f6d96'
AMB, AMB2 = '#f59e0b', '#d6b26a'
VERM, VERM2 = '#ef4444', '#c98a8a'
VERDE, VERDE2, VBG, VTX = '#22c55e', '#86efac', '#14532d', '#bbf7d0'

_FC = {}
def F(sz, b=False):
    k = (sz, b)
    if k not in _FC:
        _FC[k] = ImageFont.truetype(fontes.caminho(b), int(sz * K))
    return _FC[k]

class SD:
    def __init__(s, dr): s.dr = dr
    def _b(s, b): return tuple(v * K for v in b)
    def text(s, xy, t, font=None, **kw): s.dr.text((xy[0] * K, xy[1] * K), t, font=font, **kw)
    def tl(s, t, font): return s.dr.textlength(t, font=font) / K
    def rr(s, b, r=0, **kw): s.dr.rounded_rectangle(s._b(b), r * K, **kw)
    def rect(s, b, **kw): s.dr.rectangle(s._b(b), **kw)
    def ellipse(s, b, **kw): s.dr.ellipse(s._b(b), **kw)
    def line(s, b, width=1, **kw): s.dr.line(s._b(b), width=max(1, int(width * K)), **kw)

def wrap(d, t, font, maxw):
    out = []
    for par in t.split('\n'):
        cur = ''
        for w_ in par.split(' '):
            tt = (cur + ' ' + w_).strip()
            if d.tl(tt, font) <= maxw: cur = tt
            else:
                if cur: out.append(cur)
                cur = w_
        out.append(cur)
    return out

class Tema:
    def __init__(s, slug, titulo, subtitulo):
        s.slug, s.titulo, s.subtitulo = slug, titulo, subtitulo
        s.img = Image.new('RGB', (W * K, 9000 * K), BG)
        s.d = SD(ImageDraw.Draw(s.img))
        s.y = 0; s.blocos = 0
        s._header()

    def _header(s):
        d = s.d; y = 40
        for ln in wrap(d, s.titulo, F(46, True), W - 2 * M):
            d.text((M, y), ln, font=F(46, True), fill='white'); y += 58
        y += 6
        for ln in wrap(d, s.subtitulo, F(24), W - 2 * M):
            d.text((M, y), ln, font=F(24), fill=CINZA); y += 34
        y += 18
        x = M
        for c, t in [(AZ, 'neutro'), (AMB, 'perto do limite'), (VERM, 'passou'), (VERDE, 'conquista')]:
            if x + 30 + d.tl(t, F(21)) > W - M: x = M; y += 34
            d.ellipse((x, y + 6, x + 16, y + 22), fill=c); d.text((x + 24, y), t, font=F(21), fill=CINZA)
            x += 24 + d.tl(t, F(21)) + 30
        s.y = y + 50

    def sep(s):
        if s.blocos:
            yy = s.y + GAP / 2 - 30
            s.d.line((M + 40, yy, W - M - 40, yy), width=2, fill=LINHA)
            s.y += GAP - 30
        s.blocos += 1

    def hero(s, rotulo, numero, cor, detalhe=None, selo=None):
        s.sep(); d = s.d; x0, x1 = M, W - M; y0 = s.y
        lines = []
        if detalhe:
            for t in (detalhe if isinstance(detalhe, list) else [detalhe]):
                lines += [(ln, t[1] if isinstance(t, tuple) else CINZA) for ln in wrap(d, t[0] if isinstance(t, tuple) else t, F(24), x1 - x0 - 2 * P)]
        h = 28 + 34 + 86 + 34 * len(lines) + 26
        d.rr((x0, y0, x1, y0 + h), 22, fill=PAN)
        y = y0 + 28
        d.text((x0 + P, y), rotulo.upper(), font=F(24, True), fill=CINZA); y += 38
        d.text((x0 + P, y), numero, font=F(68, True), fill=cor)
        if selo: s.chip(x0 + P + d.tl(numero, F(68, True)) + 22, y + 22, selo[0], selo[1], selo[2])
        y += 86
        for ln, c in lines:
            d.text((x0 + P, y), ln, font=F(24), fill=c); y += 34
        s.y = y0 + h

    def chip(s, x, y, t, bg, fg, sz=22):
        d = s.d; w = d.tl(t, F(sz, True)) + 26
        d.rr((x, y, x + w, y + sz + 18), (sz + 18) / 2, fill=bg)
        d.text((x + 13, y + 7), t, font=F(sz, True), fill=fg)
        return w

    def barra(s, x0, x1, y, frac, cor, h=16, marca=None):
        d = s.d
        d.rr((x0, y, x1, y + h), h / 2, fill=BG)
        f = max(0, min(frac, 1))
        if f > 0: d.rr((x0, y, x0 + max(h, (x1 - x0) * f), y + h), h / 2, fill=cor)
        if marca is not None and 0 < marca < 1:
            xm = x0 + (x1 - x0) * marca; d.line((xm, y - 6, xm, y + h + 6), width=3, fill=TXT)

    def painel(s, titulo, linhas, sub=None, rodape=None):
        s.sep(); d = s.d; x0, x1 = M, W - M; y0 = s.y; iw = x1 - x0 - 2 * P
        def alt_linha(L):
            h = 58
            if L.get('barra'): h += 26
            for n in L.get('notas', []): h += 30 * len(wrap(d, n[0], F(21), iw - 16))
            return h + 8
        hs = 26 + 44 + (34 * len(wrap(d, sub, F(22), iw)) if sub else 0) + 14
        hs += sum(alt_linha(L) for L in linhas)
        if rodape: hs += 14 + 30 * len(wrap(d, rodape, F(21), iw))
        hs += 22
        d.rr((x0, y0, x1, y0 + hs), 22, fill=PAN)
        y = y0 + 26
        d.text((x0 + P, y), titulo, font=F(30, True), fill='white'); y += 44
        if sub:
            for ln in wrap(d, sub, F(22), iw): d.text((x0 + P, y), ln, font=F(22), fill=CINZA); y += 34
        y += 14
        for i, L in enumerate(linhas):
            h = alt_linha(L)
            if L.get('total'): d.rect((x0 + 12, y - 4, x1 - 12, y + h - 8), fill=TOT)
            elif i % 2 == 1: d.rect((x0 + 12, y - 4, x1 - 12, y + h - 8), fill=ZEB)
            f = F(26, True) if (L.get('bold') or L.get('total')) else F(26)
            val = L.get('val', ''); vw = d.tl(val, F(28, True)); lab = L['lab']; cw = 0
            if L.get('chip'): cw = d.tl(L['chip'][0], F(20, True)) + 26 + 14
            maxlab = iw - vw - cw - 24
            while d.tl(lab, f) > maxlab and len(lab) > 4: lab = lab[:-2].rstrip() + '…' if not lab.endswith('…') else lab[:-2] + '…'
            d.text((x0 + P, y + 10), lab, font=f, fill=L.get('labcor', TXT))
            if L.get('chip'): s.chip(x1 - P - vw - cw, y + 8, L['chip'][0], L['chip'][1], L['chip'][2], sz=20)
            d.text((x1 - P - vw, y + 8), val, font=F(28, True), fill=L.get('cor', TXT))
            yy = y + 54
            if L.get('barra'):
                fr, cb, mk = L['barra']; s.barra(x0 + P, x1 - P, yy, fr, cb, h=14, marca=mk); yy += 26
            for n in L.get('notas', []):
                for ln in wrap(d, n[0], F(21), iw - 16):
                    d.text((x0 + P + 16, yy), ln, font=F(21), fill=n[1] if len(n) > 1 else CINZA); yy += 30
            y += h
        if rodape:
            y += 14
            for ln in wrap(d, rodape, F(21), iw): d.text((x0 + P, y), ln, font=F(21), fill=CINZA); y += 30
        s.y = y0 + hs

    def texto(s, titulo, paragrafos, cor_titulo='white', borda=None):
        s.sep(); d = s.d; x0, x1 = M, W - M; y0 = s.y; iw = x1 - x0 - 2 * P
        L = []
        for p_ in paragrafos:
            t, c = (p_, TXT) if isinstance(p_, str) else p_
            L.append([(ln, c) for ln in wrap(d, t, F(24), iw)])
        h = 26 + 46 + sum(36 * len(l) + 16 for l in L) + 14
        d.rr((x0, y0, x1, y0 + h), 22, fill=PAN)
        if borda: d.rr((x0, y0, x0 + 8, y0 + h), 4, fill=borda)
        y = y0 + 26
        d.text((x0 + P, y), titulo, font=F(30, True), fill=cor_titulo); y += 46
        for l in L:
            for ln, c in l: d.text((x0 + P, y), ln, font=F(24), fill=c); y += 36
            y += 16
        s.y = y0 + h

    def grafico_barras(s, titulo, itens, sub=None, rodape=None, teto_linha=True, vsz=22):
        s.sep(); d = s.d; x0, x1 = M, W - M; y0 = s.y; iw = x1 - x0 - 2 * P
        subl = wrap(d, sub, F(22), iw) if sub else []
        rodl = wrap(d, rodape, F(21), iw) if rodape else []
        ch = 300
        h = 26 + 44 + 34 * len(subl) + 50 + ch + 80 + (30 * len(rodl) + 10 if rodl else 0) + 20
        d.rr((x0, y0, x1, y0 + h), 22, fill=PAN)
        y = y0 + 26
        d.text((x0 + P, y), titulo, font=F(30, True), fill='white'); y += 44
        for ln in subl: d.text((x0 + P, y), ln, font=F(22), fill=CINZA); y += 34
        y += 50
        base = y + ch
        vmax = max(max(i['val'] for i in itens), max((i.get('teto') or 0) for i in itens)) * 1.08 or 1
        n = len(itens); slot = iw / n; bw = min(110, slot * 0.58)
        for k_, it in enumerate(itens):
            cx = x0 + P + slot * (k_ + 0.5)
            hb = ch * it['val'] / vmax
            if hb > 0: d.rr((cx - bw / 2, base - max(hb, 6), cx + bw / 2, base), min(8, bw / 4), fill=it['cor'])
            else: d.rect((cx - bw / 2, base - 3, cx + bw / 2, base), fill=it['cor'])
            t = it.get('vt', brl(it['val'])); tw = d.tl(t, F(vsz, True))
            ytop = base - max(hb, 6)
            if teto_linha and it.get('teto'): ytop = min(ytop, base - ch * it['teto'] / vmax)
            d.text((cx - tw / 2, ytop - vsz - 14), t, font=F(vsz, True), fill=TXT)
            if teto_linha and it.get('teto'):
                yt = base - ch * it['teto'] / vmax; xx = cx - slot * 0.45
                while xx < cx + slot * 0.45:
                    d.line((xx, yt, min(xx + 12, cx + slot * 0.45), yt), width=3, fill=TXT); xx += 20
            for j, r_ in enumerate([it['rot'], it.get('rot2', '')]):
                if not r_: continue
                fw = F(21, j == 0); rw = d.tl(r_, fw)
                d.text((cx - rw / 2, base + 14 + 30 * j), r_, font=fw, fill=TXT if j == 0 else CINZA)
        y = base + 80
        for ln in rodl: d.text((x0 + P, y), ln, font=F(21), fill=CINZA); y += 30
        s.y = y0 + h

    def pilha(s, titulo, total, partes, sub=None, rodape=None):
        """barra horizontal empilhada: partes = [(rótulo, valor, cor)]; total = 100% da barra"""
        s.sep(); d = s.d; x0, x1 = M, W - M; y0 = s.y; iw = x1 - x0 - 2 * P
        subl = wrap(d, sub, F(22), iw) if sub else []
        rodl = wrap(d, rodape, F(21), iw) if rodape else []
        h = 26 + 44 + 34 * len(subl) + 14 + 56 + 24 + 50 * len(partes) + (14 + 30 * len(rodl) if rodl else 0) + 22
        d.rr((x0, y0, x1, y0 + h), 22, fill=PAN)
        y = y0 + 26
        d.text((x0 + P, y), titulo, font=F(30, True), fill='white'); y += 44
        for ln in subl: d.text((x0 + P, y), ln, font=F(22), fill=CINZA); y += 34
        y += 14
        bx0, bx1, bh = x0 + P, x1 - P, 56
        d.rr((bx0, y, bx1, y + bh), 14, fill=BG)
        xx = bx0
        for i, (_, v, c) in enumerate(partes):
            w_ = (bx1 - bx0) * v / total
            if i == 0: d.rr((xx, y, xx + w_, y + bh), 14, fill=c); d.rect((xx + 14, y, xx + w_, y + bh), fill=c)
            elif i == len(partes) - 1: d.rr((xx, y, min(bx1, xx + w_), y + bh), 14, fill=c); d.rect((xx, y, xx + w_ - 14, y + bh), fill=c)
            else: d.rect((xx, y, xx + w_, y + bh), fill=c)
            xx += w_
        y += bh + 24
        for lab, v, c in partes:
            d.rr((bx0, y + 8, bx0 + 22, y + 30), 6, fill=c)
            d.text((bx0 + 36, y + 2), lab, font=F(25), fill=TXT)
            t = f'{R(v)}  ·  {pct(v / total)}'; tw = d.tl(t, F(25, True))
            d.text((bx1 - tw, y + 2), t, font=F(25, True), fill=TXT); y += 50
        if rodl:
            y += 14
            for ln in rodl: d.text((x0 + P, y), ln, font=F(21), fill=CINZA); y += 30
        s.y = y0 + h

    def fechar(s):
        s.y += 40; d = s.d
        t = f'Gerado em {hoje.strftime("%d/%m/%Y")} · só leitura dos dados, nada foi pago ou alterado'
        for ln in wrap(d, t, F(20), W - 2 * M):
            d.text((M, s.y), ln, font=F(20), fill='#64748b'); s.y += 28
        s.y += 30
        return s.img.crop((0, 0, W * K, int(s.y * K)))

def cor_uso(g, lim):
    if not lim: return AZ
    r = g / lim
    return VERDE if r <= 0.85 else AMB if r <= 1.0 else VERM

TEMAS = []
RESUMO = {}

# ================================================================ 01 o plano em uma tela
t = Tema('01_plano_em_uma_tela', 'O plano em uma tela',
         f'Plano Agressivo, vale a partir de {mtxt(YM0)}. Números de {mtxt(YM0)}, o primeiro mês.')
t.hero('Renda do mês', R2(RENDA), AZ,
       ['Só o salário. Entradas extras e 13º não entram na conta: se vierem, são bônus.'])
t.pilha('Para onde vai cada real', RENDA, [
    ('Fixos da casa', FIXOS, AZ3),
    ('Cartão já comprometido', CART, AZ),
    ('Dia a dia', DIA, AZ2),
    ('Assinaturas (apps e IA)', ASSD, '#475569'),
    ('Sobra no plano', SOBRA0, VERDE)],
    sub=f'Saídas previstas {R(SAIDA_PLANO)} de {R(RENDA)} ({pct(SAIDA_PLANO / RENDA)} da renda). Conta pelo mês da compra.')
t.texto('E no caixa de novembro?', [
    (f'Na conta, novembro é mais apertado que o plano. As faturas que vencem agora trazem os gastos de outubro.', 'white'),
    f'Sem ajuda, a conta fecharia o mês perto de {Rs(NOV_SEM_RESERVA)} (estimado). Por isso: usar {R(COLCHAO_NOV)} da reserva uma vez, '
    f'até {COLCHAO_DIA:02d}/{YM0[5:7]}, e não antecipar nada em novembro. Esse valor volta para a reserva em dezembro e janeiro.'],
    borda=AMB)
fx = [dict(lab='Financiamento da casa', val=R(TF['Financiamento da casa'])),
      dict(lab='Água, luz e gás', val=R(TF['Água, luz e gás'])),
      dict(lab='Mesada da casa', val=R(TF['Esposa (mesada da casa)'])),
      dict(lab='Internet, telefone, seguro do carro', val=R(TF[cfix_k])),
      dict(lab='Total dos fixos', val=R(FIXOS), total=True)]
t.painel('Fixos: o que não muda', fx, sub='Contas que chegam todo mês, com valor conhecido.')
t.painel('Cartão e dia a dia', [
    dict(lab='Parcelas já feitas', val=R(PARC0), notas=[('compras antigas que ainda estão sendo pagas; diminuem mês a mês',)]),
    dict(lab='Contador, telefone e anuidade', val=R(CART_FIX)),
    dict(lab='Dia a dia do mês', val=R(DIA), bold=True,
         notas=[(f'mercado, restaurantes, carro, farmácia e o resto: {R(SEM)} por semana, de segunda a domingo',)])],
    sub='O cartão já vem com um valor certo. O dia a dia é onde a gente decide.')
t.texto('A meta', [
    (f'Zerar os cartões até {mtxt(a.meta)}.', 'white'),
    f'Para isso: nenhuma compra parcelada nova, nada de juros e nada de cheque especial. A partir de {mtxt(addm(YM0, 1))}, o que sobra vai para os cartões, antecipando no dia {DIA_ANT}.'],
    borda=VERDE)
TEMAS.append(t)
RESUMO['01'] = dict(nov_sem_reserva=NOV_SEM_RESERVA, renda=RENDA, fixos=FIXOS, cartao=CART, parcelas=PARC0, dia_a_dia=DIA, semana=SEM,
                    assinaturas=ASSD, saidas=SAIDA_PLANO, sobra=SOBRA0, meta=a.meta)

# ================================================================ 02 de onde viemos
renda_o, saidas_o, sobra_o = RJ['renda'], RJ['saidas'], RJ['sobra']
fixos_o, parc_o, dia_o = RJ['fixos_sem_parcelas_pago'], RJ['parcelas']['pago'], RJ['mes']
teto_o = MM[YM_REF]['flexiveis']
ass_o = OUT_FIX.get('Assinaturas (apps e IA)', {})
t = Tema('02_de_onde_viemos', 'De onde viemos: outubro',
         'Por que precisamos de um plano novo. Outubro foi o mês de partida.')
t.hero('Faltou em outubro', R(-sobra_o), VERM,
       [f'Saíram {R(saidas_o)} para uma renda de {R(renda_o)}: {pct(saidas_o / renda_o)} da renda.',
        'A diferença saiu da reserva.'])
t.painel('Onde foi o dinheiro', [
    dict(lab='Fixos da casa e assinaturas', val=R(fixos_o),
         notas=[(f'só as assinaturas foram {R(ass_o.get("pago", 0))}, com {R(ass_o.get("previsto", 0))} previstos', VERM2)]),
    dict(lab='Parcelas do cartão', val=R(parc_o)),
    dict(lab='Dia a dia', val=R(dia_o), cor=VERM, barra=(dia_o / (dia_o * 1.0), VERM, teto_o / dia_o),
         notas=[(f'teto de outubro {R(teto_o)}: {pct(dia_o / teto_o)} do teto', VERM2),
                (f'no plano novo o teto é {R(DIA)}: outubro foi {pct(dia_o / DIA)} disso',)]),
    dict(lab='Total das saídas', val=R(saidas_o), total=True)],
    sub='A traço branco na barra marca o teto de outubro.'.replace('A traço', 'O traço'))
sems = RJ['semanas_mes']
itens = []
for w_ in sems:
    g, tt = w_['gasto'], round(SEM * w_['dias'] / 7, 2)   # teto novo (R$ 1.000/semana, proporcional)
    itens.append(dict(rot=f'{dm(w_["ini"])}', rot2=f'a {dm(w_["fim"])}', val=g, teto=tt, cor=cor_uso(g, tt)))
dentro = sum(1 for w_ in sems if w_['gasto'] <= SEM * w_['dias'] / 7)
pior = max(sems, key=lambda w_: w_['gasto'])
t.grafico_barras('Semanas de outubro', itens,
                 sub=f'Com o teto novo de {R(SEM)} por semana (linha tracejada, proporcional nas semanas curtas), só {dentro} de {len(sems)} semanas caberiam.',
                 rodape=f'A semana mais pesada foi de {dm(pior["ini"])} a {dm(pior["fim"])}: {R(pior["gasto"])}.')
nov_par = GAM['mes'].get('parcelamentos_novos', 0)
t.hero('Dívida dos cartões no fim de outubro', R(DIV_OUT), AMB,
       [f'Inclui as faturas abertas e todas as parcelas que ainda vão vir ({DIV_OUT_FONTE}).',
        (f'Em outubro entraram {nov_par} compras parceladas novas.', AMB2)])
casa_o = OUT_CAT.get('Casa e manutenção', {}).get('gasto', 0)
rest_o = OUT_CAT.get('Restaurantes e delivery', {}).get('gasto', 0)
t.texto('O que outubro ensina', [
    f'O maior estouro foi o dia a dia: sozinho ele passou do teto em {R(dia_o - teto_o)}. As assinaturas também passaram, e já foram cortadas.',
    f'Parte foi pontual: a obra da casa custou {R(casa_o)} e já acabou. Outra parte é hábito: restaurantes e delivery foram {R(rest_o)}.'],
    borda=AMB)
TEMAS.append(t)
RESUMO['02'] = dict(renda=renda_o, saidas=saidas_o, pct=saidas_o / renda_o, faltou=-sobra_o, fixos=fixos_o, parcelas=parc_o,
                    dia=dia_o, teto=teto_o, semanas_dentro=f'{dentro}/{len(sems)}', divida=DIV_OUT, parcelamentos_novos=nov_par)

# ================================================================ 03 por que esses tetos
RAZAO = {
    'Supermercado e padaria': lambda o: f'cerca de {R(TFLEX["Supermercado e padaria"] * SEM / DIA)} por semana. Outubro foi {R(o)}, então cabe com cuidado.',
    'Restaurantes e delivery': lambda o: f'uma saída por semana, cerca de {R(TFLEX["Restaurantes e delivery"] * SEM / DIA)}. Foi o que mais passou: {R(o)} em outubro.',
    'Carro e transporte': lambda o: f'combustível, manutenção, aplicativo e pedágio. Outubro foi {R(o)}.',
    'Saúde e farmácia': lambda o: f'farmácia do mês. Tratamentos já parcelados estão nas parcelas do cartão. Outubro foi {R(o)}.',
    'Casa e manutenção': lambda o: f'a obra acabou. Outubro foi {R(o)} por causa dela; sem obra o gasto é pequeno.',
    'Roupas e beleza': lambda o: f'o essencial do mês. Outubro foi {R(o)}.',
    'Diversos': lambda o: f'Pix, compras online e outros. Outubro foi {R(o)}, já perto do teto novo.',
}
ORD = ['Supermercado e padaria', 'Restaurantes e delivery', 'Carro e transporte', 'Saúde e farmácia',
       'Casa e manutenção', 'Roupas e beleza', 'Diversos']
t = Tema('03_por_que_esses_tetos', 'Por que esses tetos',
         'Cada categoria do dia a dia ganhou um teto. O corte foi maior onde outubro mais passou.')
tot_ant = sum(TFLEX_ANT[c] for c in ORD); tot_nov = sum(TFLEX[c] for c in ORD)
t.hero('Dia a dia por mês', f'{R(tot_ant)} para {R(tot_nov)}', AZ,
       [f'São {R(tot_ant - tot_nov)} a menos por mês. Na semana, {R(SEM)}.'])
L3 = []
for c in ORD:
    o = OUT_CAT.get(c, {}).get('gasto', 0)
    L3.append(dict(lab=c, val=R(TFLEX[c]), bold=True,
                   chip=(f'antes {brl(TFLEX_ANT[c])}', '#475569', TXT),
                   barra=(min(1, o / max(o, TFLEX[c])), cor_uso(o, TFLEX[c]), TFLEX[c] / o if o > TFLEX[c] else None),
                   notas=[(RAZAO[c](o),)]))
L3.append(dict(lab='Total do dia a dia', val=R(tot_nov), total=True))
t.painel('Teto novo por categoria', L3,
         sub='A barra mostra o gasto de outubro. Vermelha: outubro passaria do teto novo; o traço branco marca onde o teto fica.')
RB = {n: v for n, v in REB}
lin_ass = [dict(lab=f'{len(ASS["canceladas"])} apps cancelados', val=R(CANC), cor=VERDE)]
for n, v in REB: lin_ass.append(dict(lab=f'{n.split(" (")[0]}: plano menor', val=R(v), cor=VERDE))
lin_ass.append(dict(lab='Economia por mês', val=R(ECON_ASS), total=True, cor=VERDE))
t.painel('Assinaturas: cortes já feitos', lin_ass,
         sub=f'Feitos em 31/10. Em outubro as assinaturas foram {R(ass_o.get("pago", 0))}; de novembro em diante o previsto é {R(ASSD)}.',
         rodape='Economia estimada: diferença entre o valor antigo e o novo de cada assinatura.')
TEMAS.append(t)
RESUMO['03'] = dict(tetos={c: (TFLEX_ANT[c], TFLEX[c], OUT_CAT.get(c, {}).get('gasto', 0)) for c in ORD},
                    total=(tot_ant, tot_nov), economia_assinaturas=ECON_ASS)

# ================================================================ 04 o alívio que vem
t = Tema('04_alivio_que_vem', 'O alívio que vem',
         'As parcelas antigas vão acabando sozinhas. Cada uma que acaba vira dinheiro livre no mês.')
t.hero(f'Parcelas no cartão em {mtxt(YM0)}', R(PARC0), AZ,
       [f'É o mês mais pesado. Depois disso, só cai.'])
t.painel('O que acaba logo', [
    dict(lab=f'Acabam em {mtxt(YM0)}', val=f'+{R(ACABA_1[1])}/mês', cor=VERDE,
         notas=[(f'{ACABA_1[0]} parcelas. O valor fica livre a partir de {mtxt(addm(YM0, 1))}.',)]),
    dict(lab=f'Acabam em {mtxt(addm(YM0, 1))}', val=f'+{R(ACABA_2[1])}/mês', cor=VERDE,
         notas=[(f'{ACABA_2[0]} parcelas. O valor fica livre a partir de {mtxt(addm(YM0, 2))}.',)]),
    dict(lab='Juntas', val=f'+{R(ACABA_1[1] + ACABA_2[1])}/mês', total=True, cor=VERDE)])
itens = [dict(rot=MES3[int(m[5:7]) - 1], rot2=m[2:4], val=v, cor=AZ) for m, v in CURVA]
t.grafico_barras('Parcelas já feitas, mês a mês', itens, teto_linha=False, vsz=17,
                 sub=f'De {R(CURVA[0][1])} em {mtxt(CURVA[0][0])} até a última em {mtxt(CURVA[-1][0])}. Valores em reais.',
                 rodape=f'Total que ainda falta pagar dessas parcelas: {R(sum(v for _, v in CURVA))}. Só conta o que já foi comprado.')
t.texto('A condição', [
    'Esse alívio só aparece se não entrar parcela nova. Cada compra parcelada nova come o espaço que acabou de abrir.'],
    borda=AMB)
TEMAS.append(t)
RESUMO['04'] = dict(nov=PARC0, acaba1=ACABA_1, acaba2=ACABA_2, curva=CURVA, falta=sum(v for _, v in CURVA))

# ================================================================ 05 onde isso nos leva
meses5 = CAIXA
zera = next((x['ym'] for x in meses5 if x['falta'] <= 0.5), None)
t = Tema('05_onde_isso_nos_leva', 'Onde isso nos leva',
         f'Projeção pelo dinheiro que entra e sai da conta, de {mtxt(YM0)} a {mtxt(a.meta)}. É uma estimativa, não uma promessa.')
t.hero(f'Cartões zerados em', mtxt(zera) if zera else 'depois da meta', VERDE if zera and zera <= a.meta else AMB,
       [f'Estimativa: antecipando no dia 15 o que sobra na conta, a partir de {mtxt(addm(YM0, 1))}. A meta é {mtxt(a.meta)}.'],
       selo=('antes da meta', VBG, VTX) if zera and zera < a.meta else None)
t.texto(f'{MESL[int(YM0[5:7]) - 1].capitalize()} é diferente', [
    (f'As faturas que vencem de {dm(min(f["venc"] for f in D["faturas"] if f.get("venc")))} a '
     f'{dm(max(f["venc"] for f in D["faturas"] if f.get("venc")))} trazem os gastos de outubro, que passaram do teto. '
     f'Por isso, mesmo seguindo o plano, novembro fecharia perto de {Rs(NOV_SEM_RESERVA)} na conta (estimado).', 'white'),
    f'A saída: usar {R(COLCHAO_NOV)} da reserva uma vez em novembro, até {COLCHAO_DIA:02d}/{YM0[5:7]}. Assim a conta não entra no cheque especial.',
    f'Em novembro não se antecipa nada. A reserva recebe de volta ' +
    ' e '.join(f'{R(v)} em {MESL[int(k[5:7]) - 1]}' for k, v in DEVOLVE.items()) + '.'],
    borda=AMB)
L5 = []
for x in meses5:
    if x['div'] is None: continue
    if x['ym'] == YM0: lab_v, cor_v = 'não antecipa', CINZA
    elif x['ant'] > 0: lab_v, cor_v = f'antecipa {R(round(x["ant"], -2))}', VERDE
    else: lab_v, cor_v = ('já zerado' if x['falta'] <= 0.5 else 'nada'), (VERDE if x['falta'] <= 0.5 else CINZA)
    nt = [(f'falta nos cartões: {"zerado" if x["falta"] <= 0.5 else R(x["falta"])} · menor saldo na conta: {Rs(x["min"])}',)]
    if x['colchao'] > 0: nt.append((f'entram {R(x["colchao"])} da reserva, uma vez só', AMB2))
    elif x['colchao'] < 0: nt.append((f'voltam {R(-x["colchao"])} para a reserva', AZ2))
    L5.append(dict(lab=mtxt(x['ym']) + ' (estimado)', val=lab_v, cor=cor_v, bold=x['falta'] <= 0.5 and x['ant'] > 0, notas=nt))
t.painel('Mês a mês', L5,
         sub='Antecipação no dia 15. Menor saldo = o mais baixo que a conta chega depois do salário.',
         rodape=f'Antecipação total até {mtxt(zera) if zera else mtxt(a.meta)}: cerca de {R(round(max(x["prep"] for x in meses5), -2))}.')
itens = [dict(rot=MES3[int(x['ym'][5:7]) - 1], rot2=x['ym'][2:4], val=x['falta'],
              vt=brl(x['falta']) if x['falta'] > 0.5 else '0', cor=VERDE if x['falta'] <= 0.5 else AMB) for x in meses5 if x['div'] is not None]
t.grafico_barras('A dívida caindo', itens, teto_linha=False, vsz=20, sub='Falta pagar nos cartões no fim de cada mês, já com as antecipações. Valores em reais.')
t.texto('A regra da antecipação', [
    (f'Só no dia {DIA_ANT}, a partir de {mtxt(addm(YM0, 1))}.', 'white'),
    'Nesse dia as faturas, o financiamento e a mesada já saíram. Então dá para ver o que sobrou de verdade.',
    f'Antecipa o que estiver na conta depois de separar o dia a dia que falta no mês e deixar {R(PISO)} de piso.',
    'Se o mês apertar, antecipa menos. O piso fica.'],
    borda=VERDE)
def _m1(x): return f'{x:.1f}'.replace('.', ',')
m_col_out = COLCHAO / saidas_o; m_col_plano = COLCHAO / SAIDA_PLANO
t.texto('Premissas da conta (estimativa)', [
    f'Salário no 1º dia útil de cada mês ({dia_salario(YM0):02d}/{YM0[5:7]} em novembro, por causa do feriado). Só o salário, sem extras.',
    f'Fixos e dia a dia no teto, nenhuma compra parcelada nova. Cerca de {pct(Q_CART)} do dia a dia vai no cartão e é pago na fatura do mês seguinte.',
    f'Faturas de novembro: as que já fecharam e a prevista. A partir de {mtxt(addm(YM0, 1))}: parcelas antigas, fixos no cartão, assinaturas e o dia a dia do mês anterior no cartão.',
    'Antecipação sem desconto (se o banco der desconto, termina antes). O cartão parado, de ' + R(INTER) + ', fica fora da conta.'])
t.texto('E a reserva?', [
    f'Fica guardada para emergência. Só sai dela, uma vez, o reforço de novembro, que volta até {MESL[int(max(DEVOLVE)[5:7]) - 1]}. Hoje ela cobre cerca de {_m1(m_col_out)} meses no ritmo de outubro, ou {_m1(m_col_plano)} meses no ritmo do plano.'],
    borda=AZ)
TEMAS.append(t)
RESUMO['05'] = dict(meses=meses5, zera=zera, nov_sem_reserva=NOV_SEM_RESERVA, cobertura=(round(m_col_out, 1), round(m_col_plano, 1)))

# ================================================================ 06 como vamos acompanhar
RG = GAM['regras']; PTS = RG['pontos']
t = Tema('06_como_vamos_acompanhar', 'Como vamos acompanhar',
         'Pouca coisa para lembrar: o card chega, a gente olha junto e ajusta a semana.')
t.painel('O que chega e quando', [
    dict(lab='Segunda, 9h', val='card da semana', bold=True,
         notas=[('como fechou a semana anterior e o teto da semana nova',)]),
    dict(lab='Quinta, 9h', val='meio da semana', bold=True,
         notas=[('quanto já foi do teto e quanto ainda dá para gastar até domingo',)]),
    dict(lab='Dia 1, 9h', val='fechamento do mês', bold=True,
         notas=[('o mês inteiro: plano contra realizado, dívida e pontos',)])],
    sub='Os dados dos bancos são atualizados antes de cada card.')
pt = GAM['pontos_total']; meta_p = RG['meta_premio']
t.hero('Placar do prêmio do casal', f'{pt} de {meta_p} pts', VERDE if pt >= meta_p else AZ,
       [f'Contando desde {dm(GAM["inicio_plano"])}. Faltam {GAM["faltam_para_premio"]} pts para o prêmio.'])
t.painel('Como ganhar pontos', [
    dict(lab='Semana no teto de restaurantes', val=f'+{PTS["semana_restaurante"]}', cor=VERDE,
         notas=[(f'até {R2(RG["teto_semanal_restaurantes"])} por semana, de segunda a domingo',)]),
    dict(lab='Assinatura cancelada', val=f'+{PTS["assinatura_cancelada"]}', cor=VERDE,
         notas=[('conta quando passa a data de renovação sem cobrança',)]),
    dict(lab='Mês sem compra parcelada nova', val=f'+{PTS["mes_sem_parcelamento"]}', cor=VERDE),
    dict(lab='Mês sem cheque especial', val=f'+{PTS["mes_sem_cheque_especial"]}', cor=VERDE)],
    rodape=f'Outubro não pontuou: {nov_par} compras parceladas novas e a conta fechou o mês no negativo.')
t.texto(f'Dia {DIA_ANT}: dia de antecipar', [
    (f'Todo dia {DIA_ANT}, a partir de {mtxt(addm(YM0, 1))}, a gente olha a conta e antecipa o que sobrou nos cartões.', 'white'),
    f'Antes, separa o dia a dia que falta no mês e deixa {R(PISO)} de piso. Em novembro não tem antecipação.'],
    borda=AZ)
dz = GAM.get('desafio_mes', {})
t.texto('Desafio de novembro', [
    (dz.get('texto', 'Novembro sem nenhuma compra parcelada nova') + '.', 'white'),
    f'Vale {PTS["mes_sem_parcelamento"]} pts. Junto com o mês sem cheque especial, são {PTS["mes_sem_parcelamento"] + PTS["mes_sem_cheque_especial"]} pts em um mês só.'],
    borda=VERDE)
TEMAS.append(t)
RESUMO['06'] = dict(pontos=pt, meta=meta_p, regras=PTS, desafio=dz)

# ---------------------------------------------------------------- saída
os.makedirs(a.partes, exist_ok=True)
arqs = []
for tm in TEMAS:
    im = tm.fechar()
    p = os.path.join(a.partes, tm.slug + '.png')
    im.save(p, optimize=True); arqs.append((p, im.size))
print(json.dumps(dict(arquivos=arqs, resumo=RESUMO), ensure_ascii=False, default=str, indent=1))
