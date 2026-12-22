#!/usr/bin/env python3
"""Card de fechamento do mês (pt-BR), no estilo visual do card_orcamento_respiro.

Só lê dados (banco em modo leitura, JSONs do plano, extratos do Nubank).
Não altera nada e não envia nada. O respiro é rodado como processo separado,
só para ler o JSON que ele imprime (ele não é importado, porque executa ao importar).

Uso:
  python3 card_fechamento.py --ref 2026-10-31 --hd --partes <FINANCEIRO_DIR>/saida/fechamento
"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil, fontes  # noqa: E402
import argparse, calendar, collections, datetime as dt, json, os, re, sqlite3, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import motor  # biblioteca, segura para importar

ROOT = caminhos.ANALISE
DB = caminhos.DB
MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
MES3 = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

ap = argparse.ArgumentParser()
ap.add_argument('--ref', default=None, help='último dia do mês a fechar (AAAA-MM-DD)')
ap.add_argument('--hd', action='store_true')
ap.add_argument('--partes', default=None, help='pasta onde salvar um PNG por tema')
ap.add_argument('--out', default=None, help='PNG único com todos os temas empilhados (opcional)')
a = ap.parse_args()

hoje = dt.date.today()
if a.ref:
    ref = dt.date.fromisoformat(a.ref)
else:
    p = hoje.replace(day=1) - dt.timedelta(days=1); ref = p
ini = ref.replace(day=1)
fim = ref.replace(day=calendar.monthrange(ref.year, ref.month)[1])
YM = f'{ref.year}-{ref.month:02d}'
prox = (fim + dt.timedelta(days=1))
YMp = f'{prox.year}-{prox.month:02d}'
NOME_MES = MES[ref.month - 1]
NOME_PROX = MES[prox.month - 1]

# ---------------------------------------------------------------- formatação
def brl(v):
    s = f"{abs(round(v)):,.0f}".replace(',', '.'); return ("−" if round(v) < 0 else "") + s
def brl2(v):
    s = f"{abs(v):,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.'); return ("−" if round(v, 2) < 0 else "") + s
def R(v): return 'R$\u00a0' + brl(v)
def R2(v): return 'R$\u00a0' + brl2(v)
def dm(d):
    d = str(d); return f'{d[8:10]}/{d[5:7]}'
def mtxt(ym): return f'{MES3[int(ym[5:7]) - 1]}/{ym[2:4]}'

# ---------------------------------------------------------------- dados
FALTAS = []  # limitações que aparecem no card e no relatório

def respiro_json():
    tmp = tempfile.mkdtemp(prefix='fech_')
    r = subprocess.run([sys.executable, os.path.join(HERE, 'card_orcamento_respiro.py'), '--ref', str(ref), '--out', os.path.join(tmp, 'r.png')],
                       cwd=HERE, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        sys.exit('respiro falhou: ' + r.stderr[-800:])
    out = r.stdout
    dec = json.JSONDecoder()
    for i in [m.start() for m in re.finditer(r'(?m)^\{', out)][::-1]:
        try:
            return dec.raw_decode(out[i:])[0]
        except ValueError:
            continue
    sys.exit('respiro não imprimiu JSON')

RJ = respiro_json()
metas = json.load(open(os.path.join(caminhos.PLANO, 'metas.json')))
MM = metas['meses'].get(YM, {})
MMp = metas['meses'].get(YMp, {})
PO = metas.get('plano_oficial', {})
META_DIA = PO.get('dia_a_dia_mes') or sum((metas.get('tetos_flexiveis') or {}).values()) or 0
META_SEM = PO.get('teto_semanal') or round(META_DIA / 4.33, 2)
TETO_MES_VIG = MM.get('flexiveis')  # teto do dia a dia que valia no mês
TETOS_PROX = metas.get('tetos_flexiveis', {})

# lançamentos do mês (motor)
G, _renda = motor.gastos(str(ini), str(fim))
GM = [x for x in G if str(ini) <= x['data'] <= str(fim)]
CATS = [d['categoria'] for d in RJ['dia_a_dia']]

def top_recebedores(cat, n=3):
    t = collections.defaultdict(float); c = collections.Counter()
    for x in GM:
        if x['cat_plano'] == cat:
            t[str(x['recebedor'])] += x['valor']; c[cat] += 1
    return sorted(t.items(), key=lambda kv: -kv[1])[:n], c[cat]

# banco (só leitura)
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
ACC = {r[0]: dict(nome=r[1], tipo=r[2], sub=r[3], num=r[4], item=r[5]) for r in con.execute('select account_id, account_name, type, subtype, number, item_id from accounts')}
_CARTOES_PERFIL = perfil.cartoes(con)
def nome_cartao(a_):
    aid = next((k for k, v in ACC.items() if v is a_), None)
    return _CARTOES_PERFIL.get(aid, {}).get('apelido') or a_['nome']

def snap(aid, dia, primeiro=False):
    if primeiro:
        r = con.execute("select balance_cents, captured_at from account_balance_snapshots where account_id=? and substr(captured_at,1,10)>=? order by captured_at limit 1", (aid, str(dia))).fetchone()
    else:
        r = con.execute("select balance_cents, captured_at from account_balance_snapshots where account_id=? and substr(captured_at,1,10)<=? order by captured_at desc limit 1", (aid, str(dia))).fetchone()
    return (r[0] / 100, r[1][:10]) if r else (None, None)

prim_mes = con.execute("select min(substr(captured_at,1,10)) from account_balance_snapshots where substr(captured_at,1,10) between ? and ?", (str(ini), str(fim))).fetchone()[0]
ult_lanc = {}
for aid, mx in con.execute("select account_id, max(date) from transactions group by account_id"):
    ult_lanc[aid] = (mx or '')[:10]

def mudou_ultimo(aid):
    """data do último dia em que o saldo mudou (para detectar conta parada)"""
    rows = con.execute("select balance_cents, substr(captured_at,1,10) from account_balance_snapshots where account_id=? order by captured_at", (aid,)).fetchall()
    last = None; dia = None
    for b, d in rows:
        if b != last: dia = d; last = b
    return dia

CARTOES = []
for aid, a_ in ACC.items():
    if a_['tipo'] != 'CREDIT': continue
    i_, di = snap(aid, prim_mes, primeiro=True)
    f_, df = snap(aid, fim)
    CARTOES.append(dict(nome=nome_cartao(a_), ini=i_ or 0, fim=f_ or 0, d_ini=di, d_fim=df, parado=mudou_ultimo(aid), ult=ult_lanc.get(aid, '')))
CARTOES.sort(key=lambda c: -c['fim'])
DIV_INI = sum(c['ini'] for c in CARTOES); DIV_FIM = sum(c['fim'] for c in CARTOES)

_cb = perfil.contas_banco(con)
_APELIDOS_BANCO = {x['id']: x['apelido'] for x in _cb}
_GRUPOS_BANCO = {x['id']: x['grupo'] for x in _cb}
CONTAS = []
for aid, a_ in ACC.items():
    if a_['tipo'] != 'BANK': continue
    v, d = snap(aid, fim)
    if v is None: continue
    nm = _APELIDOS_BANCO.get(aid, a_['nome'])
    CONTAS.append(dict(nome=nm, valor=v, ult=ult_lanc.get(aid, ''), grupo=_GRUPOS_BANCO.get(aid, 'dia_a_dia')))
agr = collections.OrderedDict()
for c in CONTAS:
    g_ = agr.setdefault(c['nome'], dict(nome=c['nome'], valor=0.0, ult='', grupo=c['grupo']))
    g_['valor'] += c['valor']; g_['ult'] = max(g_['ult'], c['ult'])
CONTAS = sorted(agr.values(), key=lambda c: -c['valor'])
# Regra única: contas marcadas como colchão no perfil ficam fora do dia a dia.
POUP_COL = [c for c in CONTAS if c.get('grupo') == 'colchao']
CONTAS = [c for c in CONTAS if c not in POUP_COL]
POUP_COL_V = sum(c['valor'] for c in POUP_COL)
CAIXA_USO = sum(c['valor'] for c in CONTAS)

# investimentos (Pluggy)
INV = []
for iid, nm, st in con.execute("select investment_id, name, status from investments"):
    if st != 'ACTIVE': continue
    r1 = con.execute("select balance_cents, substr(captured_at,1,10) from investment_snapshots where investment_id=? and substr(captured_at,1,10)>=? order by captured_at limit 1", (iid, str(ini))).fetchone()
    r2 = con.execute("select balance_cents, substr(captured_at,1,10) from investment_snapshots where investment_id=? and substr(captured_at,1,10)<=? order by captured_at desc limit 1", (iid, str(fim))).fetchone()
    if r2: INV.append(dict(nome=nm.title().replace('Fmp', 'FMP'), ini=r1[0] / 100 if r1 else None, d_ini=r1[1] if r1 else None, fim=r2[0] / 100, d_fim=r2[1]))
INV_FIM = sum(i['fim'] for i in INV)

# Nubank: Nu Empresas (extratos semanais) e Guardado (Caixinhas PJ)
NU = dict(ini=None, d_ini=None, fim=None, d_fim=None, saidas=0.0, itens=[])
try:
    proc = json.load(open(os.path.join(ROOT, 'nubank', 'processados.json')))['processados']
    vistos = set()
    for p in sorted(proc, key=lambda p: p['periodo']):
        if p['periodo'] in vistos: continue  # e-mail duplicado do mesmo período
        vistos.add(p['periodo'])
        a0, a1 = p['periodo'].split(' a ')
        if a1 < str(ini) or a0 > str(fim): continue
        for it in p.get('itens', []):
            if str(ini) <= it['data'] <= str(fim) and it['valor'] < 0:
                NU['saidas'] += -it['valor']; NU['itens'].append(it)
        if p.get('saldo_final') is not None and a1 <= str(fim):
            NU['fim'] = p['saldo_final']; NU['d_fim'] = a1
        if NU['d_ini'] is None:
            pdf = os.path.join(ROOT, 'nubank', p['arquivo_csv'][:-4] + '.pdf')
            try:
                txt = subprocess.run(['pdftotext', '-layout', pdf, '-'], capture_output=True, text=True, timeout=60).stdout
                m = re.search(r'Saldo inicial[^\d\-]*(-?[\d\.]+,\d{2})', txt)
                if m: NU['ini'] = float(m.group(1).replace('.', '').replace(',', '.')); NU['d_ini'] = a0
            except Exception:
                pass
except Exception as e:
    FALTAS.append(f'Nu Empresas: não consegui ler os extratos ({e.__class__.__name__}).')

GUARD = None
try:
    gj = json.load(open(os.path.join(ROOT, 'nubank', 'guardado.json')))
    hs = [h for h in gj['historico'] if h['data'] <= str(fim)]
    if hs: GUARD = max(hs, key=lambda h: h['data'])
except Exception:
    pass

# parcelas que acabam
ATIVOS = []
try:
    import csv
    ATIVOS = list(csv.DictReader(open(os.path.join(ROOT, 'reports', 'cartoes_parcelamentos_ativos.csv'))))
except Exception:
    pass
def acabam_em(ym): return [r for r in ATIVOS if r['fatura_da_ultima_parcela'] == ym]
ACABOU = []
for x in G:
    if x['mes'] == YM and x.get('parcela'):
        m = re.match(r'(\d+)/(\d+)', str(x['parcela']))
        if m and m.group(1) == m.group(2) and int(m.group(2)) > 1:
            ACABOU.append(x)
NOVAS = [x for x in GM if x.get('parcela_nova')]

ASS = json.load(open(os.path.join(caminhos.PLANO, 'assinaturas.json')))
ASS_MES = [x for x in G if x['mes'] == YM and x['cat_plano'] == 'Assinaturas']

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

def cor_uso(g, lim):
    if not lim: return AZ
    r = g / lim
    return VERDE if r <= 0.85 else AMB if r <= 1.0 else VERM

# ---------------------------------------------------------------- números principais
renda = RJ['renda']; saidas = RJ['saidas']; sobra = RJ['sobra']
fixos_pg = RJ['fixos_sem_parcelas_pago']; parc_pg = RJ['parcelas']['pago']; dia = RJ['mes']
dia_cartao, dia_conta = RJ['cartao'], RJ['conta']
SEMS = RJ['semanas_mes']
DD = RJ['dia_a_dia']
FIX = RJ['fixos']

dados_ate = []
for aid, a_ in ACC.items():
    if ult_lanc.get(aid) and ult_lanc[aid] < str(fim - dt.timedelta(days=3)) and ult_lanc[aid] >= str(ini - dt.timedelta(days=200)):
        dados_ate.append((nome_cartao(a_) if a_['tipo'] == 'CREDIT' else ('Caixa conta' if a_['nome'] == 'CAIXA' and a_['sub'] == 'CHECKING_ACCOUNT' else None), ult_lanc[aid]))
LIM_LANC = []
for nm, d_ in dados_ate:
    if nm and nm not in ('Inter', 'Bradesco Visa Fácil') and d_ >= str(ini):
        LIM_LANC.append(f'{nm} com lançamentos só até {dm(d_)}')
if NU['d_ini'] and NU['d_ini'] > str(ini):
    LIM_LANC.append(f'Nu Empresas sem extrato de {dm(ini)} a {dm(dt.date.fromisoformat(NU["d_ini"]) - dt.timedelta(days=1))}')
txt_lim = 'Dados incompletos: ' + '; '.join(LIM_LANC) + '. Os totais podem estar um pouco abaixo do real.' if LIM_LANC else None
if txt_lim: FALTAS.append(txt_lim)

TEMAS = []

# ================================================================ 1. Resultado
t = Tema('01_resultado', f'Fechamento de {NOME_MES} · Resultado do mês', f'{dm(ini)} a {dm(fim)}/{fim.year} · quanto entrou, quanto saiu e o que sobrou')
t.hero('Resultado do mês', ('sobrou ' if sobra >= 0 else 'faltou ') + R2(abs(sobra)), VERDE if sobra >= 0 else VERM,
       [f'Entrou {R2(renda)} e saíram {R2(saidas)}.',
        (f'O plano do mês previa {("sobra de " if MM.get("saldo_previsto", 0) >= 0 else "falta de ")}{R(abs(MM.get("saldo_previsto", 0)))}; ficou {R(abs(sobra - MM.get("saldo_previsto", 0)))} {"pior" if sobra < MM.get("saldo_previsto", 0) else "melhor"}.', AZ2) if MM.get('saldo_previsto') is not None else None][:2 if MM.get('saldo_previsto') is not None else 1])
assin = next((f_['pago'] for f_ in FIX if 'Assinaturas (apps' in f_['conta']), 0)
juros = next((f_['pago'] for f_ in FIX if 'Juros' in f_['conta']), 0)
t.painel('Para onde foi o dinheiro', [
    dict(lab='Renda (salário em ' + (dm(RJ.get('renda_data')) if RJ.get('renda_data') else '01/10') + ')', val=R(renda), cor=AZ2, bold=True),
    dict(lab='Fixos da casa e contas', val='−' + brl(fixos_pg - assin - juros), notas=[('financiamento, água, luz, gás, mesada da casa, contas fixas',)]),
    dict(lab='Assinaturas (apps e IA)', val='−' + brl(assin), cor=VERM if assin > 300 else TXT, notas=[(f'previsto R$ 300', VERM2)] if assin > 300 else []),
    dict(lab='Juros, multas e IOF', val='−' + brl(juros), cor=AMB if juros > 0 else TXT),
    dict(lab='Parcelas do cartão', val='−' + brl(parc_pg), notas=[(f'{RJ["parcelas"]["n"]} parcelas, todas pagas',)]),
    dict(lab='Dia a dia', val='−' + brl(dia), cor=VERM, notas=[(f'cartão {R(dia_cartao)} · conta e Pix {R(dia_conta)}',)]),
    dict(lab='Resultado', val=('+' if sobra >= 0 else '−') + brl(abs(sobra)), cor=VERDE if sobra >= 0 else VERM, total=True,
         barra=(min(saidas / renda, 1), VERM if saidas > renda else AZ, None),
         notas=[(f'as saídas foram {saidas / renda * 100:.0f}% da renda', VERM2 if saidas > renda else CINZA)]),
], sub='Valores em reais, arredondados.')
over_meta = dia - META_DIA
t.hero('Dia a dia contra a meta', f'{R(dia)} de {R(META_DIA)}', VERM if dia > META_DIA else VERDE,
       [(f'{dia / META_DIA * 100:.0f}% da meta do plano Agressivo · passou {R(over_meta)}', VERM2) if over_meta > 0 else (f'dentro da meta, sobraram {R(-over_meta)}', VERDE2),
        f'Para caber em {R(META_DIA)}, o dia a dia precisa cair {(1 - META_DIA / dia) * 100:.0f}%.' if dia > META_DIA else ''])
if TETO_MES_VIG:
    t.painel('Dia a dia: meta nova e teto que valia em ' + NOME_MES, [
        dict(lab=f'Meta Agressivo ({R(META_DIA)} por mês)', val=f'{dia / META_DIA * 100:.0f}%', cor=cor_uso(dia, META_DIA), barra=(dia / META_DIA, cor_uso(dia, META_DIA), None),
             notas=[(f'passou {R(dia - META_DIA)}' if dia > META_DIA else 'dentro', VERM2 if dia > META_DIA else VERDE2)]),
        dict(lab=f'Teto do plano anterior ({R(TETO_MES_VIG)})', val=f'{dia / TETO_MES_VIG * 100:.0f}%', cor=cor_uso(dia, TETO_MES_VIG), barra=(dia / TETO_MES_VIG, cor_uso(dia, TETO_MES_VIG), None),
             notas=[(f'passou {R(dia - TETO_MES_VIG)}' if dia > TETO_MES_VIG else 'dentro', VERM2 if dia > TETO_MES_VIG else VERDE2)]),
    ], sub=f'O plano Agressivo vale a partir de {NOME_PROX}; {NOME_MES} ainda seguia o teto anterior. Os dois aparecem para comparar.')
if txt_lim: t.texto('O que falta nos dados', [(txt_lim, AMB2)], borda=AMB)
TEMAS.append(t)

# ================================================================ 2. Semanas
dentro = 0; itens = []; linhas = []
for s_ in SEMS:
    teto = META_SEM * s_['dias'] / 7
    ok = s_['gasto'] <= teto
    dentro += ok
    over = s_['gasto'] - teto
    c = VERDE if ok else (AMB if over <= teto * 0.05 else VERM)
    rot = f'{dm(s_["ini"])}' ; rot2 = f'a {dm(s_["fim"])}'
    itens.append(dict(rot=rot, rot2=rot2, val=s_['gasto'], teto=teto, cor=c))
    notas = []
    if s_['dias'] < 7: notas.append((f'{s_["dias"]} dias no mês, teto proporcional {R(teto)}',))
    notas.append((f'no teto que valia em {NOME_MES} ({R(s_["teto"])}): ' + ('dentro' if s_['gasto'] <= s_['teto'] else f'passou {R(s_["gasto"] - s_["teto"])}'), CINZA))
    linhas.append(dict(lab=f'{dm(s_["ini"])} a {dm(s_["fim"])}', val=R(s_['gasto']), cor=c,
                       chip=('dentro', VBG, VTX) if ok else (f'+{brl(over)}', '#3b2a10' if c == AMB else '#3b1414', AMB2 if c == AMB else '#fca5a5'),
                       barra=(s_['gasto'] / teto, c, None), notas=notas))
mx = max(SEMS, key=lambda s_: s_['gasto'])
t = Tema('02_semanas', f'Fechamento de {NOME_MES} · Semanas', f'Semanas de segunda a domingo, cortadas no mês · teto de {R(META_SEM)} por semana (plano Agressivo)')
t.hero('Semanas dentro do teto', f'{dentro} de {len(SEMS)}', VERDE if dentro == len(SEMS) else AZ2,
       [f'Teto de {R(META_SEM)} por semana; semana parcial usa teto proporcional aos dias.',
        (f'Maior semana: {dm(mx["ini"])} a {dm(mx["fim"])}, {R(mx["gasto"])} ({mx["gasto"] / dia * 100:.0f}% do mês).', VERM2)],
       selo=('dentro', VBG, VTX) if dentro == len(SEMS) else None)
t.grafico_barras('Gasto do dia a dia por semana', itens, sub='Linha tracejada: teto de R$ 1.000 (proporcional nas semanas parciais).')
t.painel('Semana a semana', linhas, sub='Selo verde: semana dentro do teto de R$ 1.000.')
# composição da maior semana
cs = collections.defaultdict(float)
for x in GM:
    if x['cat_plano'] in CATS and mx['ini'] <= x['data'] <= mx['fim']: cs[x['cat_plano']] += x['valor']
top = sorted(cs.items(), key=lambda kv: -kv[1])[:3]
t.painel(f'O que pesou em {dm(mx["ini"])} a {dm(mx["fim"])}', [dict(lab=k, val=R(v)) for k, v in top],
         sub=f'Total da semana {R(mx["gasto"])}; as três categorias maiores:')
TEMAS.append(t)

# ================================================================ 3. Categorias
DDs = sorted(DD, key=lambda c: -(c['gasto'] - c['teto']))
pior = DDs[0]; melhor = max(DD, key=lambda c: c['teto'] - c['gasto'])
t = Tema('03_categorias', f'Fechamento de {NOME_MES} · Categorias', f'Dia a dia por categoria contra os limites de {NOME_MES} em metas.json')
tt = sum(c['teto'] for c in DD); gg = sum(c['gasto'] for c in DD)
t.hero('Dia a dia por categoria', f'{R(gg)} de {R(tt)}', VERM if gg > tt else VERDE,
       [f'{sum(1 for c in DD if c["gasto"] <= c["teto"])} de {len(DD)} categorias dentro do limite.'])
lin = []
for c in sorted(DD, key=lambda c: -c['gasto']):
    cc = cor_uso(c['gasto'], c['teto'])
    tops, n = top_recebedores(c['categoria'], 2)
    notas = [(f'limite {R(c["teto"])} · ' + (f'passou {R(c["gasto"] - c["teto"])}' if c['gasto'] > c['teto'] else f'sobrou {R(c["teto"] - c["gasto"])}'), VERM2 if c['gasto'] > c['teto'] else (VERDE2 if cc == VERDE else AMB2))]
    if tops: notas.append(('maiores: ' + ', '.join(f'{k[:28]} {R(v)}' for k, v in tops),))
    if c['categoria'] in TETOS_PROX: notas.append((f'limite em {NOME_PROX}: {R(TETOS_PROX[c["categoria"]])}', AZ2))
    lin.append(dict(lab=c['categoria'], val=f'{c["gasto"] / c["teto"] * 100:.0f}%' if c['teto'] else R(c['gasto']), cor=cc,
                    barra=(c['gasto'] / c['teto'] if c['teto'] else 0, cc, None), notas=[(R(c['gasto']) + ' gastos', TXT)] + notas,
                    chip=('dentro', VBG, VTX) if c['gasto'] <= c['teto'] * 0.85 else None))
t.painel('Categoria por categoria', lin, sub='Verde: fechou com folga · amarelo: perto do limite · vermelho: passou.')
tp, _ = top_recebedores(pior['categoria'], 3)
t.hero('Maior estouro', pior['categoria'], VERM,
       [(f'{R(pior["gasto"])} contra limite de {R(pior["teto"])}: passou {R(pior["gasto"] - pior["teto"])}.', VERM2),
        'Maiores: ' + ', '.join(f'{k} {R(v)}' for k, v in tp) + '.'])
t.hero('Maior economia', melhor['categoria'], VERDE,
       [(f'{R(melhor["gasto"])} contra limite de {R(melhor["teto"])}: sobraram {R(melhor["teto"] - melhor["gasto"])}.', VERDE2)])
TEMAS.append(t)

# ================================================================ 4. Dívida e cartões
t = Tema('04_divida_cartoes', f'Fechamento de {NOME_MES} · Dívida e cartões', 'Saldo devedor informado pelos bancos (fatura aberta mais parcelas futuras)')
dif = DIV_FIM - DIV_INI
t.hero(f'Dívida dos cartões em {dm(fim)}', R(DIV_FIM), VERM if dif > 0 else AZ2,
       [f'Em {dm(prim_mes)} (primeiro dado do mês): {R(DIV_INI)} · ' + ('subiu ' if dif > 0 else 'caiu ') + R(abs(dif)) + '.',
        (f'Sem dado de {dm(ini)}: o primeiro retrato de saldo do mês é de {dm(prim_mes)}.', AMB2) if prim_mes > str(ini) else ''])
if prim_mes > str(ini): FALTAS.append(f'Dívida no início do mês: sem retrato de saldo antes de {dm(prim_mes)}; usei {dm(prim_mes)} como início.')
lin = []
for c in CARTOES:
    d_ = c['fim'] - c['ini']
    notas = [(f'{dm(c["d_ini"]) if c["d_ini"] else "?"}: {R(c["ini"])} → {dm(c["d_fim"]) if c["d_fim"] else "?"}: {R(c["fim"])}',)]
    if c['parado'] and c['parado'] < str(fim - dt.timedelta(days=7)):
        notas.append((f'saldo sem mudar desde {dm(c["parado"])}' + (f' (último lançamento {dm(c["ult"])})' if c['ult'] else '') + '; pode estar desatualizado', AMB2))
    lin.append(dict(lab=c['nome'], val=R(c['fim']), cor=VERM if d_ > 0.5 else (AZ2 if d_ < -0.5 else TXT),
                    chip=((('+' if d_ > 0 else '−') + brl(abs(d_))), '#3b1414' if d_ > 0 else '#1e3a5f', '#fca5a5' if d_ > 0 else AZ2) if abs(d_) >= 1 else None, notas=notas))
lin.append(dict(lab='Total', val=R(DIV_FIM), total=True, cor=VERM if dif > 0 else TXT))
t.painel('Cartão por cartão', lin)
# faturas pagas no mês (pagamentos de fatura nos lançamentos)
FPAG = []
for aid, a_ in ACC.items():
    if a_['tipo'] != 'CREDIT': continue
    for dta, amt, desc in con.execute("select substr(date,1,10), amount_cents/100.0, description from transactions where account_id=? and substr(date,1,10) between ? and ? and (upper(description) like '%PAGAMENTO%' or upper(description) like '%PAGTO%' or upper(description) like '%PGTO%')", (aid, str(ini), str(fim))):
        if amt < 0 or 'PAGAMENTO' in desc.upper():
            FPAG.append((nome_cartao(a_), dta, abs(amt), desc))
_fp = {}
for nm, dta, v, desc in FPAG:
    _fp.setdefault((nm, dta, round(v, 2)), (nm, dta, v))
FPAG = sorted(_fp.values(), key=lambda x: -x[2])
if FPAG:
    orig = {'Caixa Visa Infinite': 'boleto da conta Caixa', 'Mercado Pago': 'Pix da Nu Empresas', 'Bradesco Visa Fácil': 'débito na conta Bradesco'}
    t.painel(f'Faturas pagas em {NOME_MES}', [dict(lab=nm, val=R2(v), notas=[(f'{dm(dta)}' + (f' · {orig[nm]}' if nm in orig else ''),)]) for nm, dta, v in FPAG] +
             [dict(lab='Total pago', val=R2(sum(v for _, _, v in FPAG)), total=True)], sub='Pagamentos de fatura encontrados nos lançamentos dos cartões.')
pe = RJ['parcelas']
evo = [e for e in RJ.get('parcelas_evolucao', []) if e.get('total')]
if evo:
    it = []
    k0 = next((i for i, e in enumerate(evo) if e['mes'] == YM), len(evo) - 1)
    for e in evo[max(0, k0 - 3):k0 + 3]:
        proj = e['mes'] > YM
        it.append(dict(rot=mtxt(e['mes']), rot2='previsto' if proj else '', val=e['total'], cor=('#475569' if proj else (AZ if e['mes'] != YM else AZ2))))
    # destaca queda
    t.grafico_barras('Parcelas por mês', it, teto_linha=False, sub='Barras cinza escuro: previsão pelas parcelas já contratadas.')
lin = [dict(lab=f'Parcelas pagas em {NOME_MES}', val=R(pe['pago']), notas=[(f'{pe["n"]} parcelas, todas pagas',)])]
if ACABOU:
    lin.append(dict(lab=f'Terminaram em {NOME_MES}', val=str(len(ACABOU)), cor=VERDE, chip=('acabou', VBG, VTX),
                    notas=[(', '.join(f'{x["recebedor"]} {x["parcela"]} ({R(x["valor"])})' for x in ACABOU), VERDE2)]))
else:
    lin.append(dict(lab=f'Terminaram em {NOME_MES}', val='0'))
if NOVAS:
    lin.append(dict(lab=f'Compras parceladas novas em {NOME_MES}', val=str(len(NOVAS)), cor=AMB,
                    notas=[(', '.join(f'{x["recebedor"]} {x["parcela"]}' for x in NOVAS) + f' (1ª parcela somada {R(sum(x["valor"] for x in NOVAS))})', AMB2)]))
_p2 = prox.replace(day=28) + dt.timedelta(days=5)
a1 = acabam_em(YMp); a2 = acabam_em(f'{_p2.year}-{_p2.month:02d}')
if a1: lin.append(dict(lab=f'Terminam em {NOME_PROX}', val=str(len(a1)), cor=VERDE2, notas=[(f'liberam {R(sum(float(r["valor_parcela"]) for r in a1))} por mês a partir do mês seguinte',)]))
if a2: lin.append(dict(lab=f'Terminam em {MES[_p2.month - 1]}', val=str(len(a2)), cor=VERDE2, notas=[(f'liberam mais {R(sum(float(r["valor_parcela"]) for r in a2))} por mês',)]))
lin.append(dict(lab=f'Parcelas em {NOME_PROX} (previsto)', val=R(pe['proximo_mes']), cor=VERM if pe['proximo_mes'] > pe['pago'] else VERDE,
                notas=[((f'sobe {R(pe["proximo_mes"] - pe["pago"])} antes de começar a cair' if pe['proximo_mes'] > pe['pago'] else f'cai {R(pe["pago"] - pe["proximo_mes"])}'), VERM2 if pe['proximo_mes'] > pe['pago'] else VERDE2)]))
lin.append(dict(lab='Falta pagar de parcelas', val=R(pe['falta_depois']), total=True, notas=[(f'última parcela em {mtxt(pe["fim"])}',)]))
t.painel('Parcelas: o que caiu e o que acabou', lin)
fp = RJ.get('fatura_proximo_mes', {})
if fp.get('cartoes'):
    lf = []
    for nm, c in fp['cartoes'].items():
        v = c.get('fechada') or c.get('total') or 0
        nota = []
        if c.get('venc'): nota.append(f'vence {dm(c["venc"])}')
        nota.append('fechada' if c.get('fechada') else 'estimativa')
        if c.get('novas'): nota.append(f'inclui {R(c["novas"])} de parcelamentos novos')
        lf.append(dict(lab=nm, val=R(v), cor=AMB if c.get('venc') else TXT, notas=[(' · '.join(nota),)]))
    lf.append(dict(lab=f'Total em {NOME_PROX}', val=R(sum((c.get('fechada') or c.get('total') or 0) for c in fp['cartoes'].values())), total=True))
    t.painel(f'Faturas que vencem em {NOME_PROX}', lf, sub='Para planejar o caixa; nada foi pago por aqui.')
TEMAS.append(t)

# ================================================================ 5. Patrimônio e colchão
t = Tema('05_patrimonio_colchao', f'Fechamento de {NOME_MES} · Patrimônio e colchão', f'Saldos em {dm(fim)}, com a data e a fonte de cada um')
colchao = (NU['fim'] or 0) + (GUARD['saldo'] if GUARD else 0) + POUP_COL_V
t.hero(f'Colchão em {dm(fim)}', R2(colchao), AZ2,
       [f'Guardado no Nubank {R2(GUARD["saldo"]) if GUARD else "sem dado"} + Nu Empresas {R2(NU["fim"] or 0)} + poupança da reserva {R2(POUP_COL_V)}.'] +
       ([(f'O Guardado rendeu {R2(GUARD["rendimento_periodo"])} em {NOME_MES}.', VERDE2)] if GUARD and GUARD.get('rendimento_periodo') else []))
lin = []
if GUARD:
    g_ini = GUARD['saldo'] - (GUARD.get('rendimento_periodo') or 0)
    lin.append(dict(lab='Guardado no Nubank (Caixinhas PJ)', val=R(GUARD['saldo']),
                    notas=[(f'extrato até {dm(GUARD["data"])} · rendeu {R2(GUARD.get("rendimento_periodo") or 0)} no mês', VERDE2),
                           (f'em {dm(ini)} eram cerca de {R(g_ini)} (calculado: saldo menos rendimento; o extrato não mostra outros movimentos)',)]))
if NU['fim'] is not None:
    nn = [(f'extrato até {dm(NU["d_fim"])}' + (f' · em {dm(NU["d_ini"])}: {R(NU["ini"])} ({"−" if NU["fim"] < NU["ini"] else "+"}{brl(abs(NU["fim"] - NU["ini"]))})' if NU['ini'] else ''),)]
    if NU['saidas']:
        mai = sorted(NU['itens'], key=lambda i: i['valor'])[:3]
        nn.append((f'saíram {R(NU["saidas"])} no mês: ' + ', '.join(f'{re.sub(r"^Pix ", "", i["desc"]).split(" (")[0]} {R(-i["valor"])}' for i in mai) + ' e outros', CINZA))
    lin.append(dict(lab='Nu Empresas (conta)', val=R(NU['fim']), cor=AMB if NU['ini'] and NU['fim'] < NU['ini'] else TXT, notas=nn))
for c in POUP_COL:
    lin.append(dict(lab=c['nome'], val=R2(c['valor']), notas=[('saldo do Pluggy · rende como poupança',)]))
lin.append(dict(lab='Colchão', val=R(colchao), total=True))
t.painel('Colchão', lin, sub='Reserva: contas e aplicações do colchão, fora das contas do dia a dia.')
lin = []
for c in CONTAS:
    if abs(c['valor']) < 0.005 and not c['ult']: continue
    nt = []
    if c['valor'] < 0: nt.append(('conta no negativo: usa cheque especial e gera juros', VERM2))
    lin.append(dict(lab=c['nome'], val=R2(c['valor']), cor=VERM if c['valor'] < 0 else TXT, notas=nt))
lin.append(dict(lab='Contas do dia a dia', val=R2(CAIXA_USO), total=True))
t.painel(f'Contas do dia a dia em {dm(fim)}', lin, sub='Saldos sincronizados dos bancos.')
pl = CAIXA_USO + colchao + INV_FIM - DIV_FIM
lin = [dict(lab='Colchão', val=R(colchao)), dict(lab='Contas do dia a dia', val=R(CAIXA_USO))]
for i in INV:
    nt = [(f'{dm(i["d_ini"])}: {R(i["ini"])} → {dm(i["d_fim"])}: {R(i["fim"])} (fundo de ações, oscila)', VERM2 if i['ini'] and i['fim'] < i['ini'] else CINZA)] if i['ini'] else []
    lin.append(dict(lab=i['nome'], val=R(i['fim']), notas=nt))
lin.append(dict(lab='Dívida dos cartões', val='−' + brl(DIV_FIM), cor=VERM2, notas=[('saldo devedor total, inclui parcelas futuras',)]))
lin.append(dict(lab='Patrimônio líquido estimado', val=R(pl), total=True, cor=AZ2 if pl >= 0 else VERM))
t.painel('Patrimônio (estimativa)', lin, rodape='Não entra a casa nem o saldo do financiamento (não há esses dados no sistema). Sem comparação com o mês anterior: o histórico de saldos começa em ' + dm(prim_mes) + ' e o do Guardado em ' + (dm(GUARD['data']) if GUARD else '?') + '.')
FALTAS.append('Patrimônio: sem a casa e sem o saldo do financiamento; sem comparação com setembro (histórico de saldos começa em ' + dm(prim_mes) + ').')
if GUARD: FALTAS.append(f'Guardado em {dm(ini)} ({R(GUARD["saldo"] - (GUARD.get("rendimento_periodo") or 0))}) é calculado, não lido de extrato.')
TEMAS.append(t)

# ================================================================ 6. Lições
t = Tema('06_licoes', f'Fechamento de {NOME_MES} · Lições para {NOME_PROX}', f'Ajustes concretos tirados dos números de {NOME_MES}')
casa = next((c for c in DD if c['categoria'].startswith('Casa')), None)
rest = next((c for c in DD if c['categoria'].startswith('Restaurantes')), None)
ass_cancel = [c for c in ASS.get('canceladas', []) if c.get('cancelada_em', '') >= str(ini)]
ajustes = [c for c in ASS.get('ativas', []) if re.search(r'(voltou|mudou) para o plano', c.get('nota', ''))]
t.hero('Para caber no plano Agressivo', f'−{(1 - META_DIA / dia) * 100:.0f}%' if dia > META_DIA else 'já cabe', AMB if dia > META_DIA else VERDE,
       [f'O dia a dia de {NOME_MES} foi {R(dia)}; a meta de {NOME_PROX} é {R(META_DIA)}, ou {R(META_SEM)} por semana.'])
n = 1
if casa and casa['gasto'] > casa['teto']:
    tp, _ = top_recebedores(casa['categoria'], 3)
    t.texto(f'{n}. Obra fora do dia a dia', [
        f'{casa["categoria"]} gastou {R(casa["gasto"])} contra limite de {R(casa["teto"])}. Quase tudo foi obra: ' + ', '.join(f'{k} {R(v)}' for k, v in tp) + '.',
        (f'Ajuste: definir antes um valor fechado para a obra em {NOME_PROX}, numa linha própria (ou decidido como saque do colchão). Assim o limite de {R(TETOS_PROX.get(casa["categoria"], 0))} da categoria fica só para manutenção.', AZ2)], borda=AZ); n += 1
if assin > 300:
    cort = sum(c.get('valor', 0) for c in ass_cancel)
    redu = []
    for c in ajustes:
        m = re.search(r'antes R\$ ([\d\.,]+)', c['nota'])
        if m: redu.append((c['nome'], float(m.group(1).replace('.', '').replace(',', '.')) - c['esperado']))
    feito = cort + sum(r for _, r in redu)
    ps = [f'Assinaturas (apps e IA) custaram {R(assin)} contra {R(300)} previstos.']
    if feito:
        ps.append((f'Já feito em {dm(max([c.get("cancelada_em", "") for c in ass_cancel] or [str(fim)]))}: ' + ', '.join([f'cancelou {c["nome"]}' for c in ass_cancel] + [f'{nm} em plano menor' for nm, _ in redu]) + f'. Economia estimada de {R(feito)} por mês.', VERDE2))
    ps.append(('Ajuste: conferir na fatura de ' + NOME_PROX + ' que essas cobranças pararam ou caíram, e manter o total perto de R$ 300.', AZ2))
    t.texto(f'{n}. Assinaturas: conferir os cortes', ps, borda=VERDE if feito else AZ); n += 1
if rest and TETOS_PROX.get(rest['categoria']):
    tp, cnt = top_recebedores(rest['categoria'], 3)
    nr = sum(1 for x in GM if x['cat_plano'] == rest['categoria'])
    lim = TETOS_PROX[rest['categoria']]
    t.texto(f'{n}. Restaurantes e a semana pesada', [
        f'{rest["categoria"]} somou {R(rest["gasto"])} em {nr} compras; em {NOME_PROX} o limite é {R(lim)}, cerca de {R(lim * 7 / 30)} por semana ({(1 - lim / rest["gasto"]) * 100:.0f}% a menos).',
        f'A semana de {dm(mx["ini"])} a {dm(mx["fim"])} sozinha gastou {R(mx["gasto"])}, ' + f'{mx["gasto"] / META_SEM:.1f}'.replace('.', ',') + ' vezes o teto semanal.',
        (f'Ajuste: olhar o card semanal na quarta-feira; se a semana passar de {R(META_SEM * 0.6)} até lá, segurar delivery e restaurante até domingo.', AZ2)], borda=AZ); n += 1
TEMAS.append(t)

# ---------------------------------------------------------------- salvar
imgs = [(tm.slug, tm.fechar()) for tm in TEMAS]
saidos = []
if a.partes:
    os.makedirs(a.partes, exist_ok=True)
    for slug, im in imgs:
        cam = os.path.join(a.partes, slug + '.png'); im.save(cam, optimize=True); saidos.append(cam)
if a.out:
    H = sum(im.height for _, im in imgs)
    big = Image.new('RGB', (W * K, H), BG); y = 0
    for _, im in imgs: big.paste(im, (0, y)); y += im.height
    big.save(a.out); saidos.append(a.out)
print(json.dumps(dict(ref=str(ref), arquivos=saidos, resultado=dict(renda=renda, saidas=saidas, sobra=sobra, fixos=fixos_pg, parcelas=parc_pg, dia=dia),
                      semanas=[dict(ini=s_['ini'], fim=s_['fim'], gasto=s_['gasto'], teto=round(META_SEM * s_['dias'] / 7, 2)) for s_ in SEMS], dentro=dentro,
                      pior=pior, melhor=melhor, divida=dict(ini=DIV_INI, d_ini=prim_mes, fim=DIV_FIM), cartoes=CARTOES, faturas_pagas=FPAG,
                      colchao=colchao, nu=dict(ini=NU['ini'], d_ini=NU['d_ini'], fim=NU['fim'], saidas=NU['saidas']), guardado=GUARD, contas=CAIXA_USO, inv=INV, patrimonio=pl,
                      acabou=[(x['recebedor'], x['parcela'], x['valor']) for x in ACABOU], novas=[(x['recebedor'], x['parcela'], x['valor']) for x in NOVAS],
                      limitacoes=FALTAS), ensure_ascii=False, default=str))
