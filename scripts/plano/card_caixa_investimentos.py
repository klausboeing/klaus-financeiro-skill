#!/usr/bin/env python3
"""Card 'Caixa e investimentos' (pt-BR), no estilo visual do card_orcamento_respiro / card_fechamento.

Três imagens: onde está o dinheiro (dia a dia, colchão, investimento), investimento nos últimos
3 meses e projeção de 6 meses. Só lê dados (extrato Pluggy mais recente, extratos do Nubank,
cotas diárias públicas da CVM). Não altera nada e não envia nada. Não lê o .env.

Uso:
  python3 card_caixa_investimentos.py --hd --partes <FINANCEIRO_DIR>/saida/caixa_investimentos
"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil, fontes  # noqa: E402
import argparse, csv, datetime as dt, glob, io, json, math, os, subprocess, sys, zipfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = caminhos.ANALISE
PLUGGY = caminhos.EXTRATOS_PLUGGY
CVM_DIR = os.path.join(caminhos.DADOS, 'cvm')
FMP_CNPJ = perfil.get('investimento_principal.cnpj_fundo', '') or '__sem_cnpj__'
MES3 = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

ap = argparse.ArgumentParser()
ap.add_argument('--hd', action='store_true')
ap.add_argument('--partes', default=caminhos.saida('caixa_investimentos'))
ap.add_argument('--cdi', type=float, default=13.65, help='CDI anual atual em % (B3/BCB)')
ap.add_argument('--cdi-data', default='29/10/2026')
a = ap.parse_args()
hoje = dt.date.today()

def brl(v):
    s = f"{abs(round(v)):,.0f}".replace(',', '.'); return ("−" if round(v) < 0 else "") + s
def brl2(v):
    s = f"{abs(v):,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.'); return ("−" if round(v, 2) < 0 else "") + s
def R(v): return 'R$\u00a0' + brl(v)
def R2(v): return 'R$\u00a0' + brl2(v)
def sR(v): return ('+' if v >= 0 else '−') + 'R$\u00a0' + brl2(abs(v))
def pc(v, n=1): return (('+' if v >= 0 else '−') + f'{abs(v):.{n}f}%').replace('.', ',')
def dm(d): d = str(d); return f'{d[8:10]}/{d[5:7]}'
def mtxt(d): return f'{MES3[d.month - 1]}/{str(d.year)[2:]}'

# ---------------------------------------------------------------- dados: Pluggy (extrato mais recente)
snaps = sorted(d for d in glob.glob(PLUGGY + '/2*') if os.path.exists(d + '/accounts.csv'))
ULT = snaps[-1]
ACC = list(csv.DictReader(open(ULT + '/accounts.csv')))
def _regra_conta(r):
    for g in perfil.get('contas', []) or []:
        if perfil._casa(g, r.get('account_name'), r.get('subtype'), r.get('type'), r.get('number')): return g
    return {}
def nome_conta(r):
    return _regra_conta(r).get('apelido') or r['account_name']
CONTAS = [dict(nome=nome_conta(r), valor=float(r['balance']), grupo=_regra_conta(r).get('grupo', 'dia_a_dia')) for r in ACC if r['type'] == 'BANK']
CONTAS = sorted([c for c in CONTAS if abs(c['valor']) >= 0.005], key=lambda c: -c['valor'])
POUP_COLCHAO = [c for c in CONTAS if c['grupo'] == 'colchao']   # contas do colchão ficam fora do dia a dia
CONTAS = [c for c in CONTAS if c not in POUP_COLCHAO]
POUP = sum(c['valor'] for c in POUP_COLCHAO)
DIA = sum(c['valor'] for c in CONTAS)

INVS = []
for f in glob.glob(ULT + '/*/investments/*.json'):
    x = json.load(open(f)); INVS.append(x)
ATIVOS = [x for x in INVS if x.get('status') == 'ACTIVE' and (x.get('balance') or 0) > 0]
ENCERR = [x for x in INVS if x.get('status') != 'ACTIVE']
FMP = next(x for x in ATIVOS if 'FMP' in x['name'])
QTD = FMP['quantity']; FMP_LIQ = FMP['balance']; FMP_BRUTO = FMP['amount']; FMP_IR = FMP['taxes']
FMP_DATA = dt.date.fromisoformat(FMP['date'][:10])
FMP_COTA = FMP['value']
CUSTO = FMP_BRUTO - FMP_IR / 0.15          # custo estimado: IR de 15% sobre o ganho
OUTROS_INV = [x for x in ATIVOS if x is not FMP]
TX = []
for f in glob.glob(ULT + '/*/investment_transactions/*.json'): TX += json.load(open(f))
TX_FMP = json.load(open(glob.glob(ULT + f'/*/investment_transactions/{FMP["id"]}.json')[0]))

# quantidade de cotas em todos os extratos salvos (para provar que não houve aporte nem resgate)
QTDS = set()
for d in snaps:
    for f in glob.glob(d + f'/*/investments/{FMP["id"]}.json'):
        QTDS.add(json.load(open(f))['quantity'])

# ---------------------------------------------------------------- dados: cotas diárias da CVM (dados abertos)
def cotas_cvm():
    os.makedirs(CVM_DIR, exist_ok=True)
    out = {}
    d0 = (FMP_DATA.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    meses = []
    m = dt.date(FMP_DATA.year, FMP_DATA.month, 1)
    for _ in range(5):
        meses.append(m); m = (m - dt.timedelta(days=1)).replace(day=1)
    for m in sorted(meses):
        ym = f'{m.year}{m.month:02d}'; z = f'{CVM_DIR}/inf_{ym}.zip'
        if not os.path.exists(z):
            subprocess.run(['curl', '-s', '-f', '-o', z, f'https://dados.cvm.gov.br/dados/FI/DOC/INF_DIARIO/DADOS/inf_diario_fi_{ym}.zip'], timeout=300)
        if not os.path.exists(z): continue
        with zipfile.ZipFile(z) as zz:
            for nm in zz.namelist():
                for ln in io.TextIOWrapper(zz.open(nm), encoding='latin1'):
                    if FMP_CNPJ in ln:
                        r = ln.strip().split(';'); out[r[3]] = float(r[5])
    return out
COTAS = cotas_cvm()
COTAS[str(FMP_DATA)] = FMP_COTA   # cota do Pluggy (mais nova que a CVM, quando houver)
DIAS = sorted(COTAS)
def cota_ate(d):
    k = [x for x in DIAS if x <= str(d)]; return (k[-1], COTAS[k[-1]]) if k else (None, None)
def liq(bruto): return bruto - max(0.0, bruto - CUSTO) * 0.15

def fim_mes(y, m):
    n = dt.date(y + (m == 12), m % 12 + 1, 1); return n - dt.timedelta(days=1)
BASE_D = fim_mes(FMP_DATA.year if FMP_DATA.month > 3 else FMP_DATA.year - 1, (FMP_DATA.month - 4) % 12 + 1)  # fim do mês, 3 meses antes do mês da última cota
pts = []
d = BASE_D
while d <= FMP_DATA:
    dd, q = cota_ate(d); pts.append(dict(ref=d, dia=dd, cota=q, bruto=q * QTD))
    d = fim_mes(d.year + (d.month == 12), d.month % 12 + 1)
if pts[-1]['dia'] != str(FMP_DATA): pts.append(dict(ref=FMP_DATA, dia=str(FMP_DATA), cota=FMP_COTA, bruto=FMP_BRUTO))
NOV_REF = hoje  # mês corrente
MESES = []
for i in range(1, len(pts)):
    p0, p1 = pts[i - 1], pts[i]
    MESES.append(dict(mes=mtxt(p1['ref']), dia=p1['dia'], ini=p0['bruto'], fim=p1['bruto'], var=p1['bruto'] - p0['bruto'], pct=(p1['bruto'] / p0['bruto'] - 1) * 100,
                      aportes=0.0, liq=liq(p1['bruto'])))
# mês corrente (até hoje): última cota disponível
ult_dia, ult_q = cota_ate(hoje)
MESES.append(dict(mes=mtxt(hoje) + ' (até hoje)', dia=ult_dia, ini=pts[-1]['bruto'], fim=ult_q * QTD, var=ult_q * QTD - pts[-1]['bruto'], pct=(ult_q * QTD / pts[-1]['bruto'] - 1) * 100, aportes=0.0, liq=FMP_LIQ))
ACUM = MESES[-1]['fim'] - pts[0]['bruto']; ACUM_P = (MESES[-1]['fim'] / pts[0]['bruto'] - 1) * 100
PICO_D = max((x for x in DIAS if x > str(BASE_D)), key=lambda x: COTAS[x]); PICO = COTAS[PICO_D] * QTD
SERIE = [(dt.date.fromisoformat(x), COTAS[x] * QTD) for x in DIAS if x >= str(BASE_D)]
lr = [math.log(COTAS[DIAS[i]] / COTAS[DIAS[i - 1]]) for i in range(1, len(DIAS))]
VOL_A = float(np.std(lr)) * math.sqrt(252)

# ---------------------------------------------------------------- dados: Nubank (colchão)
proc = json.load(open(os.path.join(ROOT, 'nubank', 'processados.json')))['processados']
nu = [p for p in proc if p.get('saldo_final') is not None]
nu = max(nu, key=lambda p: p['periodo'])
NU = nu['saldo_final']; NU_D = nu['periodo'].split(' a ')[1]
G = max(json.load(open(os.path.join(ROOT, 'nubank', 'guardado.json')))['historico'], key=lambda h: h['data'])
CX = G['saldo']; CX_D = G['data']; CX_REND = G['rendimento_periodo']
COLCHAO = NU + CX + POUP
INV_TOTAL = FMP_LIQ + sum(x['balance'] for x in OUTROS_INV)
TOTAL = DIA + COLCHAO + INV_TOTAL

# ---------------------------------------------------------------- CDI e projeção
FER = ['2026-11-02', '2026-11-20', '2026-12-25', '2027-01-01', '2027-02-08', '2027-02-09', '2027-03-26', '2027-04-21', '2027-05-27']
def du(i, f): return int(np.busday_count(str(i), str(f + dt.timedelta(days=1)), holidays=FER))
# % do CDI real das Caixinhas em outubro (sem movimentos no mês, segundo o extrato)
du_out = int(np.busday_count('2026-10-01', '2026-11-01', holidays=['2026-10-12']))
r_out = CX_REND / (CX - CX_REND)
cdi_out = (1 + a.cdi / 100) ** (du_out / 252) - 1
PCT_CDI = r_out / cdi_out * 100
CDI_FOCUS = {11: 13.65, 12: 13.40, 1: 13.15, 2: 12.90, 3: 12.90, 4: 12.65, 5: 12.65}  # cortes de 0,25 por Copom, rumo ao Focus (13,25% no fim de 2026, 11,75% no fim de 2027)
proj_meses = []
d = fim_mes(FMP_DATA.year, FMP_DATA.month)
for _ in range(7):
    d = fim_mes(d.year + (d.month == 12), d.month % 12 + 1); proj_meses.append(d)
MU_A = math.log(1 + a.cdi / 100)
PROJ = []
cx_p, cx_f, prev = CX, CX, dt.date.fromisoformat(CX_D)
for i, d in enumerate(proj_meses):
    t = ((d - FMP_DATA).days) / 365.25
    b = FMP_BRUTO * math.exp(MU_A * t); lo = FMP_BRUTO * math.exp(MU_A * t - VOL_A * math.sqrt(t)); hi = FMP_BRUTO * math.exp(MU_A * t + VOL_A * math.sqrt(t))
    n = du(prev + dt.timedelta(days=1), d)
    cx_p *= (1 + a.cdi / 100) ** (n / 252); cx_f *= (1 + CDI_FOCUS[d.month] / 100) ** (n / 252)
    prev = d
    PROJ.append(dict(mes=mtxt(d), d=str(d), du=n, fmp_base=liq(b), fmp_lo=liq(lo), fmp_hi=liq(hi), fmp_base_b=b, fmp_lo_b=lo, fmp_hi_b=hi,
                     cx_parado=cx_p, cx_focus=cx_f))
# ---------------------------------------------------------------- desenho (estilo respiro)
K = 2 if a.hd else 1
W = 1080
M = 36          # margem externa
P = 32          # padding interno do painel
GAP = 110
BG, PAN, ZEB, TOT = '#0f172a', '#1e293b', '#273449', '#334155'
TXT, CINZA, LINHA = '#e2e8f0', '#94a3b8', '#2c3a50'
AZ, AZ2 = '#7c9cc4', '#a9bdd8'
AMB, AMB2 = '#f59e0b', '#fbbf24'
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
        s.y = 0
        s.blocos = 0
        s._header()

    # cabeçalho e legenda
    def _header(s):
        d = s.d; y = 40
        for ln in wrap(d, s.titulo, F(46, True), W - 2 * M):
            d.text((M, y), ln, font=F(46, True), fill='white'); y += 58
        y += 6
        for ln in wrap(d, s.subtitulo, F(24), W - 2 * M):
            d.text((M, y), ln, font=F(24), fill=CINZA); y += 34
        y += 18
        # legenda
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

    # bloco herói: rótulo, número grande, detalhe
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

    # painel com título e linhas
    def painel(s, titulo, linhas, sub=None, rodape=None):
        """linhas: dict(lab, val, cor, nota, notacor, bold, total, barra=(frac,cor,marca), chip=(t,bg,fg))"""
        s.sep(); d = s.d; x0, x1 = M, W - M; y0 = s.y; iw = x1 - x0 - 2 * P
        # medir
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
            val = L.get('val', '')
            vw = d.tl(val, F(28, True))
            lab = L['lab']
            cw = 0
            if L.get('chip'):
                cw = d.tl(L['chip'][0], F(20, True)) + 26 + 14
            maxlab = iw - vw - cw - 24
            while d.tl(lab, f) > maxlab and len(lab) > 4: lab = lab[:-2].rstrip() + '…' if not lab.endswith('…') else lab[:-2] + '…'
            d.text((x0 + P, y + 10), lab, font=f, fill=L.get('labcor', TXT))
            if L.get('chip'):
                s.chip(x1 - P - vw - cw, y + 8, L['chip'][0], L['chip'][1], L['chip'][2], sz=20)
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
        """bloco de texto corrido; paragrafos: lista de (texto, cor) ou str"""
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

    def grafico_barras(s, titulo, itens, sub=None, rodape=None, teto_linha=True):
        """itens: dict(rot, rot2, val, teto, cor)"""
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
        vmax = max(max(i['val'] for i in itens), max((i.get('teto') or 0) for i in itens)) * 1.08
        n = len(itens); slot = iw / n; bw = min(110, slot * 0.58)
        for k_, it in enumerate(itens):
            cx = x0 + P + slot * (k_ + 0.5)
            hb = ch * it['val'] / vmax
            d.rr((cx - bw / 2, base - hb, cx + bw / 2, base), 8, fill=it['cor'])
            t = brl(it['val']); tw = d.tl(t, F(22, True))
            ytop = base - hb
            if teto_linha and it.get('teto'): ytop = min(ytop, base - ch * it['teto'] / vmax)
            d.text((cx - tw / 2, ytop - 36), t, font=F(22, True), fill=TXT)
            if teto_linha and it.get('teto'):
                yt = base - ch * it['teto'] / vmax
                xx = cx - slot * 0.45
                while xx < cx + slot * 0.45:
                    d.line((xx, yt, min(xx + 12, cx + slot * 0.45), yt), width=3, fill=TXT); xx += 20
            for j, r_ in enumerate([it['rot'], it.get('rot2', '')]):
                if not r_: continue
                fw = F(21, j == 0); rw = d.tl(r_, fw)
                d.text((cx - rw / 2, base + 14 + 30 * j), r_, font=fw, fill=TXT if j == 0 else CINZA)
        y = base + 80
        for ln in rodl: d.text((x0 + P, y), ln, font=F(21), fill=CINZA); y += 30
        s.y = y0 + h

    def fechar(s):
        s.y += 40
        d = s.d
        t = f'Gerado em {hoje.strftime("%d/%m/%Y")} · só leitura dos dados, nada foi pago ou alterado'
        for ln in wrap(d, t, F(20), W - 2 * M):
            d.text((M, s.y), ln, font=F(20), fill='#64748b'); s.y += 28
        s.y += 30
        return s.img.crop((0, 0, W * K, int(s.y * K)))


# ---------------------------------------------------------------- gráficos extras (mesmo estilo)
def grafico_linha(s, titulo, serie, marcos, sub=None, rodape=None, ch=330, cor=None):
    s.sep(); d = s.d; x0, x1 = M, W - M; y0 = s.y; iw = x1 - x0 - 2 * P
    subl = wrap(d, sub, F(22), iw) if sub else []; rodl = wrap(d, rodape, F(21), iw) if rodape else []
    h = 26 + 44 + 34 * len(subl) + 40 + ch + 70 + (30 * len(rodl) + 10 if rodl else 0) + 20
    d.rr((x0, y0, x1, y0 + h), 22, fill=PAN)
    y = y0 + 26
    d.text((x0 + P, y), titulo, font=F(30, True), fill='white'); y += 44
    for ln in subl: d.text((x0 + P, y), ln, font=F(22), fill=CINZA); y += 34
    y += 40; top = y; base = y + ch
    gx0, gx1 = x0 + P + 70, x1 - P - 10
    vs = [v for _, v in serie]; vmin, vmax = min(vs), max(vs); pad = (vmax - vmin) * 0.15; vmin -= pad; vmax += pad
    t0, t1 = serie[0][0], serie[-1][0]
    X = lambda t: gx0 + (gx1 - gx0) * (t - t0).days / max(1, (t1 - t0).days)
    Y = lambda v: base - ch * (v - vmin) / (vmax - vmin)
    for k in range(4):
        v = vmin + (vmax - vmin) * k / 3; yy = Y(v)
        d.line((gx0, yy, gx1, yy), width=1, fill=LINHA)
        tx = brl(v); d.text((gx0 - 12 - d.tl(tx, F(18)), yy - 11), tx, font=F(18), fill=CINZA)
    ptsxy = [(X(t), Y(v)) for t, v in serie]
    for i in range(1, len(ptsxy)): d.line((*ptsxy[i - 1], *ptsxy[i]), width=4, fill=cor or AZ2)
    for t, v, rot, c in marcos:
        xx, yy = X(t), Y(v)
        d.ellipse((xx - 8, yy - 8, xx + 8, yy + 8), fill=c)
        tv = brl(v) if rot else 'pico ' + brl(v); tw = d.tl(tv, F(20, True))
        ty = yy - 40 if yy - 40 > top - 30 else yy + 14
        d.text((min(max(xx - tw / 2, gx0 - 60), gx1 - tw), ty), tv, font=F(20, True), fill=TXT)
        if not rot: continue
        rw = d.tl(rot, F(20)); d.text((min(max(xx - rw / 2, gx0 - 60), gx1 - rw), base + 14), rot, font=F(20), fill=CINZA)
    y = base + 70
    for ln in rodl: d.text((x0 + P, y), ln, font=F(21), fill=CINZA); y += 30
    s.y = y0 + h

def grafico_faixa(s, titulo, x_rot, base_v, lo, hi, v0, sub=None, rodape=None, ch=360):
    s.sep(); d = s.d; x0, x1 = M, W - M; y0 = s.y; iw = x1 - x0 - 2 * P
    subl = wrap(d, sub, F(22), iw) if sub else []; rodl = wrap(d, rodape, F(21), iw) if rodape else []
    h = 26 + 44 + 34 * len(subl) + 50 + ch + 70 + 50 + (30 * len(rodl) + 10 if rodl else 0) + 20
    d.rr((x0, y0, x1, y0 + h), 22, fill=PAN)
    y = y0 + 26
    d.text((x0 + P, y), titulo, font=F(30, True), fill='white'); y += 44
    for ln in subl: d.text((x0 + P, y), ln, font=F(22), fill=CINZA); y += 34
    y += 50; base = y + ch
    gx0, gx1 = x0 + P + 70, x1 - P - 40
    allv = lo + hi + [v0]; vmin, vmax = min(allv) * 0.92, max(allv) * 1.04
    n = len(x_rot)
    X = lambda i: gx0 + (gx1 - gx0) * i / n
    Y = lambda v: base - ch * (v - vmin) / (vmax - vmin)
    for k in range(5):
        v = vmin + (vmax - vmin) * k / 4; yy = Y(v)
        d.line((gx0, yy, gx1, yy), width=1, fill=LINHA)
        tx = brl(v); d.text((gx0 - 12 - d.tl(tx, F(18)), yy - 11), tx, font=F(18), fill=CINZA)
    poly = [(X(0), Y(v0))] + [(X(i + 1), Y(hi[i])) for i in range(n)] + [(X(i + 1), Y(lo[i])) for i in range(n - 1, -1, -1)]
    s.d.dr.polygon([(px * K, py * K) for px, py in poly], fill='#2b3d57')
    linhas = [(lo, VERM2, 3), (hi, AZ, 3), (base_v, AZ2, 5)]
    for serie, c, w in linhas:
        p_ = [(X(0), Y(v0))] + [(X(i + 1), Y(serie[i])) for i in range(n)]
        for i in range(1, len(p_)): d.line((*p_[i - 1], *p_[i]), width=w, fill=c)
    d.ellipse((X(0) - 8, Y(v0) - 8, X(0) + 8, Y(v0) + 8), fill=TXT)
    for i, r_ in enumerate(['hoje'] + x_rot):
        rw = d.tl(r_, F(19)); d.text((X(i) - rw / 2, base + 14), r_, font=F(19), fill=CINZA)
    for serie, c in [(hi, AZ), (base_v, AZ2), (lo, VERM2)]:
        t_ = brl(serie[-1]); d.text((min(X(n) - d.tl(t_, F(20, True)) / 2, x1 - P - d.tl(t_, F(20, True))), Y(serie[-1]) - 34 if c != VERM2 else Y(serie[-1]) + 10), t_, font=F(20, True), fill=c)
    y = base + 60
    x = x0 + P
    for c, t_ in [(AZ, 'otimista'), (AZ2, 'base'), (VERM2, 'conservador'), ('#2b3d57', 'faixa provável')]:
        d.rr((x, y + 8, x + 28, y + 18), 4, fill=c); d.text((x + 36, y), t_, font=F(20), fill=CINZA); x += 36 + d.tl(t_, F(20)) + 28
    y += 50
    for ln in rodl: d.text((x0 + P, y), ln, font=F(21), fill=CINZA); y += 30
    s.y = y0 + h

TEMAS = []
# ================================================================ 1. Onde está o dinheiro
t = Tema('01_onde_esta_o_dinheiro', 'Caixa e investimentos · Onde está o dinheiro', f'Saldos de {dm(hoje)}/{hoje.year}: dia a dia, colchão e investimento, separados')
t.hero('Total em contas e aplicações', R2(TOTAL), AZ2, [
    f'Dia a dia {R(DIA)} · Colchão {R(COLCHAO)} · Investimento {R(INV_TOTAL)}',
    f'O colchão é {COLCHAO / TOTAL * 100:.0f}% do total; o investimento, {INV_TOTAL / TOTAL * 100:.0f}%.'.replace('.', ',', 0)])
lin = []
for c in CONTAS:
    nt = [('no negativo: cheque especial, gera juros', VERM2)] if c['valor'] < 0 else []
    lin.append(dict(lab=c['nome'], val=R2(c['valor']), cor=VERM if c['valor'] < 0 else TXT, notas=nt))
lin.append(dict(lab='Dia a dia', val=R2(DIA), total=True))
t.painel('1. Dia a dia', lin, sub='Contas correntes e poupanças pequenas, para pagar as contas do mês. Saldos do Pluggy.')
meses_colchao = COLCHAO / 22385.30
t.painel('2. Colchão', [
    dict(lab='Caixinhas PJ (RDB resgate imediato)', val=R2(CX), notas=[(f'extrato de {dm(CX_D)} · rendeu {R2(CX_REND)} em outubro ({brl2(r_out * 100)}% no mês, perto de 100% do CDI)'.replace('.', ','), VERDE2),
                                                                      ('sugestão: é reserva por ter resgate no mesmo dia; se quiser, uma parte pode virar investimento',)]),
    dict(lab='Nu Empresas (conta)', val=R2(NU), notas=[(f'extrato até {dm(NU_D)} · dinheiro parado, não rende',)]),
] + [dict(lab=c['nome'], val=R2(c['valor']), notas=[('saldo do Pluggy · rende como poupança',)]) for c in POUP_COLCHAO] + [
    dict(lab='Colchão', val=R2(COLCHAO), total=True, notas=[(f'dá cerca de {meses_colchao:.1f}'.replace('.', ',') + ' meses das saídas de outubro (R$ 22.385)',)]),
], sub='Reserva de emergência: dá para sacar no mesmo dia, sem risco de perder valor.')
lin = [dict(lab='FMP-FGTS Eletrobras (Axia)', val=R2(FMP_LIQ), notas=[
    (f'líquido de IR · bruto {R2(FMP_BRUTO)}, IR estimado {R2(FMP_IR)}',),
    (f'{brl2(QTD)} cotas a {FMP_COTA:.4f} em {dm(FMP_DATA)} · fundo de uma ação só, oscila muito'.replace('.', ',', 1) if False else f'{brl2(QTD)} cotas · cota de {dm(FMP_DATA)} · fundo de uma ação só, oscila muito',),
    ('em regra, o resgate do FMP-FGTS volta para a conta do FGTS, não para a conta corrente',)])]
for x in OUTROS_INV: lin.append(dict(lab=x['name'], val=R2(x['balance'])))
lin.append(dict(lab='Investimento', val=R2(INV_TOTAL), total=True))
enc = sorted({('LCI Caixa' if 'LCI' in x['name'] else x['name'].title()) for x in ENCERR})
t.painel('3. Investimento', lin, sub='Aplicações de longo prazo ou que variam de preço.',
         rodape=('Encerradas: ' + ', '.join(enc) + ' (R$ 10.000 aplicados em 19/12/2025 e R$ 12.030,13 resgatados em 09/04/2026). Hoje estão zeradas.') if enc else None)
t.texto('Critério usado', [
    'Dia a dia: contas para as despesas do mês.',
    'Colchão: dinheiro que dá para sacar no mesmo dia e não perde valor (reserva aplicada, conta PJ e poupança da reserva).',
    'Investimento: aplicação de prazo longo ou com preço que sobe e desce (o FMP Eletrobras é um fundo de uma ação só).',
    ('As Caixinhas ficaram no colchão porque o resgate é imediato. Essa classificação é uma sugestão.', AZ2)], borda=AZ)
TEMAS.append(t)

# ================================================================ 2. Investimento: últimos 3 meses
t = Tema('02_investimento_3_meses', 'Caixa e investimentos · Investimento: últimos 3 meses', f'FMP-FGTS Eletrobras, de {dm(BASE_D)} até hoje · cotas oficiais da CVM e do Pluggy')
t.hero(f'Desde {dm(BASE_D)}', sR(ACUM), VERM if ACUM < 0 else AZ2, [
    (f'{pc(ACUM_P)} no valor bruto, tudo por variação da cota: nenhum aporte nem resgate.', VERM2 if ACUM < 0 else CINZA),
    f'Hoje vale {R2(FMP_LIQ)} líquido de IR ({R2(FMP_BRUTO)} bruto).'])
marcos = [(dt.date.fromisoformat(p['dia']), p['bruto'], dm(p['dia']), TXT) for p in pts]
pk = dt.date.fromisoformat(PICO_D)
marcos.insert(-1, (pk, PICO, '', AZ2))
grafico_linha(t, 'Valor bruto da posição, dia a dia', SERIE, marcos, sub=f'{brl2(QTD)} cotas × cota diária. Pontos no último dia útil de cada mês.')
lin = [dict(lab=f'Fim de {mtxt(BASE_D)} (ponto de partida)', val=R2(pts[0]['bruto']), notas=[(f'cota de {dm(pts[0]["dia"])}',)])]
for m in MESES:
    c = VERM if m['var'] < -0.005 else (AZ2 if m['var'] > 0.005 else TXT)
    lin.append(dict(lab=m['mes'].capitalize(), val=sR(m['var']) if abs(m['var']) >= 0.005 else 'R$ 0,00', cor=c, notas=[
        (f'{pc(m["pct"])} · {"vale" if "até hoje" in m["mes"] else "fechou em"} {R2(m["fim"])} bruto ({dm(m["dia"])}) · aportes e resgates: R$ 0', VERM2 if m['var'] < -0.005 else CINZA)] +
        ([('ainda sem pregão em novembro: vale a última cota, de ' + dm(m['dia']),)] if 'até hoje' in m['mes'] else [])))
lin.append(dict(lab='Acumulado', val=sR(ACUM), total=True, cor=VERM if ACUM < 0 else AZ2, notas=[(pc(ACUM_P) + ' · 100% por valorização ou desvalorização, sem aportes',)]))
t.painel('Mês a mês', lin, sub='Variação em reais e em %, sobre o valor bruto (antes do IR).')
t.texto('O que aconteceu', [
    f'Agosto ficou estável e setembro subiu. A cota bateu o pico em {dm(PICO_D)} ({R(PICO)} brutos).',
    ('Em 26/10, depois da eleição, a Bolsa caiu 13,9% e a ação da Axia (ex-Eletrobras) caiu cerca de 12%. Com isso, o fundo terminou outubro 14% abaixo de setembro.', VERM2),
    f'Mesmo assim, a posição continua acima do custo estimado de {R(CUSTO)} (calculado a partir do IR que o banco reserva).',
    'Não houve nenhum aporte nem resgate: a quantidade de cotas não mudou em nenhum extrato, e o Pluggy não mostra movimentações do fundo em 12 meses.'], borda=AZ)
TEMAS.append(t)

# ================================================================ 3. Projeção 6 meses
t = Tema('03_projecao_6_meses', 'Caixa e investimentos · Projeção 6 meses', f'De hoje até {PROJ[-1]["mes"]}, sem novos aportes · estimativa, não é garantia')
f_ = PROJ[-1]
t.hero(f'FMP Eletrobras em {f_["mes"]} (base)', R(f_['fmp_base']), AZ2, [
    f'Faixa provável de {R(f_["fmp_lo"])} a {R(f_["fmp_hi"])} líquido, contra {R(FMP_LIQ)} hoje.',
    ('É um fundo de uma ação só: ele pode sair dessa faixa para cima ou para baixo.', AMB2)])
grafico_faixa(t, 'FMP Eletrobras: cenários (líquido de IR)', [p['mes'] for p in PROJ], [p['fmp_base'] for p in PROJ], [p['fmp_lo'] for p in PROJ], [p['fmp_hi'] for p in PROJ], FMP_LIQ,
              sub='Linha do meio: base. A faixa vai do conservador ao otimista e fica mais larga quanto mais longe no tempo.')
lin = []
for p in PROJ:
    if p['mes'] in (PROJ[0]['mes'], PROJ[1]['mes'], PROJ[3]['mes'], PROJ[-1]['mes']):
        lin.append(dict(lab=p['mes'], val=R(p['fmp_base']), notas=[(f'conservador {R(p["fmp_lo"])} · otimista {R(p["fmp_hi"])}',)]))
t.painel('FMP Eletrobras por mês (líquido)', lin, rodape=f'Premissas: base com valorização igual ao CDI ({brl2(a.cdi)}% ao ano); conservador e otimista a um desvio-padrão, usando a volatilidade real da cota de jun a out ({VOL_A * 100:.0f}% ao ano). A chance de ficar dentro da faixa é de cerca de 2 em 3. O IR de 15% é calculado sobre o ganho acima do custo estimado.'.replace('.', ',', 0))
ganho_p = f_['cx_parado'] - CX; ganho_f = f_['cx_focus'] - CX
t.hero(f'Caixinhas (colchão) em {f_["mes"]}', R(f_['cx_parado']), AZ2, [
    f'Só com o rendimento, sem tirar nem colocar: {sR(ganho_p)} em 7 meses, cerca de {R(ganho_p / 7)} por mês.',
    f'Se a Selic cair como o mercado espera: {R(f_["cx_focus"])} ({sR(ganho_f)}).'])
lin = []
for p in PROJ:
    if p['mes'] in (PROJ[0]['mes'], PROJ[1]['mes'], PROJ[3]['mes'], PROJ[-1]['mes']):
        lin.append(dict(lab=p['mes'], val=R(p['cx_parado']), notas=[(f'com cortes da Selic {R(p["cx_focus"])}',)]))
lin.append(dict(lab='Nu Empresas (conta)', val=R(NU), notas=[('não rende, então fica igual se não mexer',)]))
POUP_F = POUP * 1.005 ** len(PROJ)
if POUP_COLCHAO: lin.append(dict(lab=f'{POUP_COLCHAO[0]["nome"]} em {f_["mes"]}', val=R(POUP_F), notas=[(f'hoje {R2(POUP)} · poupança rende 0,5% ao mês mais TR (sem IR)',)]))
lin.append(dict(lab=f'Colchão total em {f_["mes"]}', val=R(f_['cx_parado'] + NU + POUP_F), total=True, notas=[(f'hoje {R(COLCHAO)}',)]))
t.painel('Colchão: só pelo rendimento (bruto)', lin, rodape=f'Premissas: Caixinhas a 100% do CDI (outubro rendeu {brl2(r_out * 100)}%, em linha com isso). CDI de {brl2(a.cdi)}% ao ano ({a.cdi_data}), ou caindo 0,25 ponto por reunião do Copom até 12,65%, perto do Focus. São valores brutos: para PJ o IR sai no resgate. Não considera retiradas do colchão.')
t.texto('Sem cenário com aporte', [
    'O plano Agressivo usa o que sobrar até mai/27 para zerar os cartões. Por isso a projeção não tem aportes novos.',
    ('Depois disso, um aporte mensal no investimento passa a fazer sentido.', AZ2)], borda=AZ)
TEMAS.append(t)

# ---------------------------------------------------------------- salvar
os.makedirs(a.partes, exist_ok=True)
saidos = []
for tm in TEMAS:
    im = tm.fechar(); cam = os.path.join(a.partes, tm.slug + '.png'); im.save(cam, optimize=True); saidos.append((cam, im.size))
print(json.dumps(dict(arquivos=saidos, extrato_pluggy=os.path.basename(ULT), dia=DIA, contas=CONTAS, colchao=dict(nu=NU, nu_data=NU_D, caixinhas=CX, cx_data=CX_D, rend_out=CX_REND, pct_cdi=PCT_CDI, du_out=du_out, total=COLCHAO),
                      investimento=dict(fmp_liq=FMP_LIQ, fmp_bruto=FMP_BRUTO, ir=FMP_IR, custo_est=CUSTO, qtd=QTD, qtds_vistas=sorted(QTDS), data=str(FMP_DATA), vol_anual=VOL_A, pico=(PICO_D, PICO)),
                      total=TOTAL, pontos=[(str(p['ref']), p['dia'], p['bruto'], liq(p['bruto'])) for p in pts], meses=MESES, acumulado=(ACUM, ACUM_P), projecao=PROJ), ensure_ascii=False, default=str, indent=1))
