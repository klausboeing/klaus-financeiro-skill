#!/usr/bin/env python3
"""Card de fechamento SIMPLIFICADO (pt-BR), para o grupo Finanças. Uma imagem só.

Usa os mesmos dados e cálculos do card_fechamento.py (respiro em subprocesso para o resultado do mês,
finance.db em modo leitura para a dívida dos cartões). Só lê; não altera nem envia nada.
Sem nomes de contas, sem faturas por cartão, sem categorias, sem projeções.

Uso:
  python3 card_fechamento_simples.py --ref 2026-10-31 --hd
  (saída padrão: <FINANCEIRO_DIR>/saida/fechamento_simples/fechamento_simples_AAAA-MM.png)
"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil, fontes  # noqa: E402
import argparse, calendar, datetime as dt, json, os, re, sqlite3, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
DB = caminhos.DB
MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
MES3 = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']

# Plano aprovado pelo usuário em 01/11/2026 (regra segura): meta de zerar os cartões em mar/27,
# antecipação só no dia 15, a partir de dez/26. Ponto de partida da dívida: retrato de 31/10/2026.
META_ZERAR = '2027-03'
ANTECIP = [('2026-12', 300), ('2027-01', 2200), ('2027-02', 3900), ('2027-03', 3600)]
INICIO_PLANO = '2026-10-31'

ap = argparse.ArgumentParser()
ap.add_argument('--ref', default=None, help='último dia do mês a fechar (AAAA-MM-DD)')
ap.add_argument('--hd', action='store_true')
ap.add_argument('--out', default=None)
a = ap.parse_args()

hoje = dt.date.today()
ref = dt.date.fromisoformat(a.ref) if a.ref else hoje.replace(day=1) - dt.timedelta(days=1)
ini = ref.replace(day=1)
fim = ref.replace(day=calendar.monthrange(ref.year, ref.month)[1])
YM = f'{ref.year}-{ref.month:02d}'
prox = fim + dt.timedelta(days=1)
YMp = f'{prox.year}-{prox.month:02d}'
NOME_MES, NOME_PROX = MES[ref.month - 1], MES[prox.month - 1]
OUT = a.out or caminhos.saida('fechamento_simples', f'fechamento_simples_{YM}.png')

def brl(v):
    s = f"{abs(round(v)):,.0f}".replace(',', '.'); return ("−" if round(v) < 0 else "") + s
def R(v): return 'R$\u00a0' + brl(v)
def mtxt(ym): return f'{MES3[int(ym[5:7]) - 1]}/{ym[2:4]}'
def dm(d): d = str(d); return f'{d[8:10]}/{d[5:7]}'

# ---------------------------------------------------------------- dados (mesmos do card_fechamento.py)
def respiro_json():
    tmp = tempfile.mkdtemp(prefix='fechs_')
    r = subprocess.run([sys.executable, os.path.join(HERE, 'card_orcamento_respiro.py'), '--ref', str(ref), '--out', os.path.join(tmp, 'r.png')],
                       cwd=HERE, capture_output=True, text=True, timeout=600)
    if r.returncode != 0: sys.exit('respiro falhou: ' + r.stderr[-800:])
    dec = json.JSONDecoder()
    for i in [m.start() for m in re.finditer(r'(?m)^\{', r.stdout)][::-1]:
        try: return dec.raw_decode(r.stdout[i:])[0]
        except ValueError: continue
    sys.exit('respiro não imprimiu JSON')

RJ = respiro_json()
metas = json.load(open(os.path.join(caminhos.PLANO, 'metas.json')))
PO = metas.get('plano_oficial', {})
META_DIA = PO.get('dia_a_dia_mes') or sum((metas.get('tetos_flexiveis') or {}).values()) or 0
META_SEM = PO.get('teto_semanal') or round(META_DIA / 4.33, 2)
renda, saidas, dia = RJ['renda'], RJ['saidas'], RJ['mes']
# arredonda primeiro, para os três números baterem entre si na tela
E_, S_ = round(renda), round(saidas); SOBRA = E_ - S_

con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
CRED = [r[0] for r in con.execute("select account_id from accounts where type='CREDIT'")]
def divida(dia_):
    t = 0.0
    for aid in CRED:
        r = con.execute("select balance_cents from account_balance_snapshots where account_id=? and substr(captured_at,1,10)<=? order by captured_at desc limit 1", (aid, str(dia_))).fetchone()
        t += r[0] / 100 if r else 0
    return t
DIV_BASE = divida(INICIO_PLANO)
DIV_FIM = divida(fim)
PAGO = max(0.0, DIV_BASE - DIV_FIM)

# ponto bom (conquista real do mês, em ordem de prioridade)
ASS = json.load(open(os.path.join(caminhos.PLANO, 'assinaturas.json')))
corte = sum(x['valor'] for x in ASS.get('canceladas', []) if str(ini) <= x.get('cancelada_em', '') <= str(fim)) + \
        sum(x['de'] - x['para'] for x in ASS.get('rebaixadas', []) if str(ini) <= x.get('em', '') <= str(fim))
SEMS = RJ['semanas_mes']
dentro = sum(1 for s_ in SEMS if s_['gasto'] <= META_SEM * s_['dias'] / 7)
if SOBRA >= 0:
    BOM = f'Sobrou dinheiro no mês: {R(SOBRA)}.'
elif dia <= META_DIA:
    BOM = f'O dia a dia ficou dentro da meta de {R(META_DIA)}.'
elif corte >= 1:
    BOM = f'Cortamos {R(corte)} por mês em assinaturas.'
elif PAGO >= 1:
    BOM = f'A dívida dos cartões já caiu {R(PAGO)}.'
elif dentro:
    BOM = f'{dentro} de {len(SEMS)} semanas ficaram dentro de {R(META_SEM)}.'
else:
    BOM = None

# ponto de atenção
if dia > META_DIA:
    ATENCAO = f'O dia a dia gastou {R(dia)}. A meta é {R(META_DIA)}.'
elif SOBRA < 0:
    ATENCAO = f'Saiu mais do que entrou: faltaram {R(-SOBRA)}.'
else:
    ATENCAO = f'Manter o dia a dia em {R(META_SEM)} por semana.'

plano_novo = PO.get('mes_vigente_desde') == YMp
if SOBRA < 0:
    VEREDITO = f'{NOME_MES.capitalize()} fechou no vermelho, mas {NOME_PROX} já começa no plano novo.' if plano_novo else \
               f'{NOME_MES.capitalize()} fechou no vermelho. {NOME_PROX.capitalize()} precisa caber no plano.'
else:
    VEREDITO = f'{NOME_MES.capitalize()} fechou no azul. Seguimos no plano.'

# ---------------------------------------------------------------- desenho (estilo respiro)
K = 2 if a.hd else 1
W, M, P = 1080, 36, 36
BG, PAN, TOT = '#0f172a', '#1e293b', '#334155'
TXT, CINZA, LINHA = '#e2e8f0', '#94a3b8', '#2c3a50'
AZ, AZ2 = '#7c9cc4', '#a9bdd8'
AMB, AMB2 = '#f59e0b', '#fbbf24'
VERM, VERM2 = '#ef4444', '#fca5a5'
VERDE, VERDE2, VBG, VTX = '#22c55e', '#86efac', '#14532d', '#bbf7d0'

_FC = {}
def F(sz, b=False):
    if (sz, b) not in _FC:
        _FC[(sz, b)] = ImageFont.truetype(fontes.caminho(b), int(sz * K))
    return _FC[(sz, b)]

img = Image.new('RGB', (W * K, 4000 * K), BG)
dr = ImageDraw.Draw(img)
def T(xy, t, f, c): dr.text((xy[0] * K, xy[1] * K), t, font=f, fill=c)
def tl(t, f): return dr.textlength(t, font=f) / K
def RR(b, r, c): dr.rounded_rectangle(tuple(v * K for v in b), r * K, fill=c)
def wrap(t, f, mw):
    out, cur = [], ''
    for w_ in t.split(' '):
        tt = (cur + ' ' + w_).strip()
        if tl(tt, f) <= mw: cur = tt
        else:
            if cur: out.append(cur)
            cur = w_
    out.append(cur); return out

x0, x1 = M, W - M; iw = x1 - x0 - 2 * P
y = 44
T((M, y), f'Fechamento de {NOME_MES}', F(50, True), 'white'); y += 64
T((M, y), f'{dm(ini)} a {dm(fim)}/{fim.year} · resumo para o grupo', F(25), CINZA); y += 62

# 1. veredito
cor_v = VERM if SOBRA < 0 else VERDE
L = wrap(VEREDITO, F(40, True), iw - 10)
h = 40 + 52 * len(L) + 34
RR((x0, y, x1, y + h), 24, PAN); RR((x0, y, x0 + 10, y + h), 5, cor_v)
yy = y + 38
for ln in L: T((x0 + P + 8, yy), ln, F(40, True), 'white'); yy += 52
y += h + 34

# 2. três números
linhas = [('Entrou', R(E_), AZ2), ('Saiu', R(S_), TXT),
          ('Faltou' if SOBRA < 0 else 'Sobrou', R(abs(SOBRA)), VERM if SOBRA < 0 else VERDE)]
rh = 104; h = 26 + rh * 3 + 14
RR((x0, y, x1, y + h), 24, PAN)
yy = y + 26
for i, (lab, val, c) in enumerate(linhas):
    if i == 2: RR((x0 + 14, yy - 4, x1 - 14, yy + rh - 10), 16, TOT)
    elif i: dr.line(((x0 + P) * K, (yy - 6) * K, (x1 - P) * K, (yy - 6) * K), fill=LINHA, width=2 * K)
    T((x0 + P, yy + 26), lab.upper(), F(30, True), CINZA)
    T((x1 - P - tl(val, F(60, True)), yy + 10), val, F(60, True), c)
    yy += rh
y += h + 34

# 3. meta de zerar os cartões
frac = PAGO / DIV_BASE if DIV_BASE else 0
h = 34 + 46 + 84 + 40 + 70 + 44 + 72 + 20
RR((x0, y, x1, y + h), 24, PAN)
yy = y + 30
T((x0 + P, yy), f'META: CARTÕES ZERADOS ATÉ {mtxt(META_ZERAR).upper()}', F(26, True), CINZA); yy += 46
T((x0 + P, yy), f'Faltam {R(DIV_FIM)}', F(64, True), AMB if DIV_FIM > 0 else VERDE); yy += 92
bx0, bx1, bh = x0 + P, x1 - P, 30
RR((bx0, yy, bx1, yy + bh), bh / 2, BG)
if frac > 0: RR((bx0, yy, bx0 + max(bh, (bx1 - bx0) * min(frac, 1)), yy + bh), bh / 2, VERDE)
yy += bh + 14
T((bx0, yy), f'Pago: {R(PAGO)} ({frac * 100:.0f}%)' if PAGO >= 1 else 'A contagem começa agora', F(24, True), VERDE2 if PAGO >= 1 else CINZA)
t2 = f'Partida em {dm(INICIO_PLANO)}: {R(DIV_BASE)}'
T((bx1 - tl(t2, F(24)), yy), t2, F(24), CINZA); yy += 56
T((x0 + P, yy), 'Antecipações combinadas (dia 15):', F(25), TXT); yy += 44
# pílulas por mês
px = x0 + P; gap = 14; pw = (iw - gap * (len(ANTECIP) - 1)) / len(ANTECIP)
for ym, v in ANTECIP:
    RR((px, yy, px + pw, yy + 58), 29, TOT)
    t = f'{MES3[int(ym[5:7]) - 1]}  {brl(v)}'
    T((px + (pw - tl(t, F(25, True))) / 2, yy + 14), t, F(25, True), AZ2)
    px += pw + gap
y += h + 34

# 4. ponto bom e ponto de atenção
def ponto(rot, txt, cor, cor_txt):
    global y
    L = wrap(txt, F(30, True), iw - 10)
    h = 30 + 38 + 42 * len(L) + 28
    RR((x0, y, x1, y + h), 24, PAN); RR((x0, y, x0 + 10, y + h), 5, cor)
    yy = y + 28
    T((x0 + P + 8, yy), rot, F(25, True), cor); yy += 40
    for ln in L: T((x0 + P + 8, yy), ln, F(30, True), cor_txt); yy += 42
    y += h + 24
if BOM: ponto('PONTO BOM', BOM, VERDE, VTX)
ponto('ATENÇÃO', ATENCAO, AMB, 'white')
y += 10

# 5. combinado
L = wrap(f'{R(META_SEM)} por semana no dia a dia', F(44, True), iw)
h = 30 + 40 + 56 * len(L) + 26
RR((x0, y, x1, y + h), 24, '#1e3a5f')
yy = y + 30
T((x0 + P, yy), f'O COMBINADO DE {NOME_PROX.upper()}', F(26, True), AZ2); yy += 44
for ln in L: T((x0 + P, yy), ln, F(44, True), 'white'); yy += 56
y += h + 36

t = f'Gerado em {hoje.strftime("%d/%m/%Y")} · só leitura dos dados, nada foi pago ou alterado'
T((M, y), t, F(20), '#64748b'); y += 50

os.makedirs(os.path.dirname(OUT), exist_ok=True)
img.crop((0, 0, W * K, int(y * K))).save(OUT, optimize=True)
print(json.dumps(dict(arquivo=OUT, ref=str(ref), renda=renda, saidas=saidas, sobra_exata=renda - saidas, entrou=E_, saiu=S_, sobra_tela=SOBRA,
                      dia=dia, meta_dia=META_DIA, divida_base=DIV_BASE, divida_fim=DIV_FIM, pago=PAGO, corte_assinaturas=corte,
                      semanas_dentro=f'{dentro}/{len(SEMS)}', veredito=VEREDITO, bom=BOM, atencao=ATENCAO), ensure_ascii=False))
