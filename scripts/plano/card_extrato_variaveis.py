#!/usr/bin/env python3
"""Extrato do dia a dia (variáveis): lista cada gasto que alimenta o card 02_categorias.

Estilo de extrato bancário, mesmo visual escuro dos cards de orçamento (W=1830, HD K=2).
Privado para usuário: NÃO entra no pacote diário do grupo Finanças (mostra nomes e contas).

Uso:
  python3 card_extrato_variaveis.py --mes 2026-11 --hd
  python3 card_extrato_variaveis.py --ref 2026-11-09 --hd --out /caminho/card.png

Só lê finance.db / motor; não chama Pluggy nem altera nada.
"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil, fontes  # noqa: E402
import argparse, calendar, collections, datetime as dt, json, os, re, sqlite3, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import motor

DB = caminhos.DB
MES_EXT = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
           'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
DIAS = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo']
NOMES = {
    'Supermercado e padaria': 'Supermercado',
    'Restaurantes e delivery': 'Restaurantes',
    'Carro e transporte': 'Carro',
    'Saúde e farmácia': 'Saúde',
    'Casa e manutenção': 'Casa',
    'Roupas e beleza': 'Roupas',
    'Diversos': 'Diversos',
}
# cores de badge por categoria (neutras; verde só em conquista, não usado aqui)
CAT_COR = {
    'Supermercado e padaria': ('#0e7490', '#a5f3fc'),   # ciano
    'Restaurantes e delivery': ('#9a3412', '#fed7aa'),  # laranja
    'Carro e transporte': ('#1e3a5f', '#93c5fd'),       # azul
    'Saúde e farmácia': ('#4c1d95', '#ddd6fe'),          # roxo
    'Casa e manutenção': ('#78350f', '#fde68a'),         # âmbar
    'Roupas e beleza': ('#9d174d', '#fbcfe8'),           # rosa
    'Diversos': ('#334155', '#cbd5e1'),                  # cinza
}

ap = argparse.ArgumentParser()
ap.add_argument('--mes', help='AAAA-MM (padrão: mês de --ref ou hoje)')
ap.add_argument('--ref', help='último dia a incluir AAAA-MM-DD (padrão: hoje, ou fim do --mes se mês passado)')
ap.add_argument('--hd', action='store_true')
ap.add_argument('--out', default=caminhos.saida('card_temas', '04_extrato_variaveis.png'))
a = ap.parse_args()

hoje = dt.date.today()
if a.mes:
    y, m = map(int, a.mes.split('-'))
    ini_m = dt.date(y, m, 1)
    dim = calendar.monthrange(y, m)[1]
    fim_m = dt.date(y, m, dim)
    ref = dt.date.fromisoformat(a.ref) if a.ref else min(hoje, fim_m)
    ref = min(max(ref, ini_m), fim_m)
else:
    ref = dt.date.fromisoformat(a.ref) if a.ref else hoje
    ini_m = ref.replace(day=1)
    dim = calendar.monthrange(ref.year, ref.month)[1]
    fim_m = dt.date(ref.year, ref.month, dim)

metas = json.load(open(os.path.join(caminhos.PLANO, 'metas.json')))
tetos = motor.tetos_flex_mes(metas, f'{ref.year}-{ref.month:02d}')
g, _ = motor.gastos(ini_m.isoformat(), ref.isoformat())
itens = [x for x in g if x['cat_plano'] in tetos and ini_m.isoformat() <= x['data'] <= ref.isoformat()]


def brl(v):
    s = f"{abs(v):,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')
    return ("−" if v < 0 else "") + s


def brl0(v):
    s = f"{abs(round(v)):,.0f}".replace(',', '.')
    return ("−" if round(v) < 0 else "") + s


def curto(n):
    n = re.sub(r'\(.*?\)', '', str(n)).upper()
    n = re.sub(r'^(DL|IFD|MP|EC|PG|DM|B91)\*', '', n)
    n = re.sub(r'[&*.,/-]', ' ', n)
    n = re.sub(
        r'\b(LTDA|S ?A|CIA|ME|EIRELI|INC|COM|DO BRASIL|DE|DA|DO|E|BR|SUPERMERCADOS?|'
        r'SUPERMECADOS|COMERCIO|ALIMENTOS|INSTITUICAO|PAGAMENTO|PAGAMENTOS|TECNOLOGIA|'
        r'AGENCIA|RESTAURANTES|ONLINE|LT|PARTIC|ASSESSORIA|ADM|MATERIAIS|CONSTRUCAO)\b',
        ' ', n)
    w = [p for p in n.split() if len(p) > 1 or p.isdigit()]
    if not w:
        return 'Outros'
    t = ' '.join(w[:3]).title()
    t = {
        'Ifood Com': 'iFood', 'Ifood': 'iFood', 'Ifd': 'iFood',
        'Mercado Livre': 'Mercado Livre', 'Mercadolivre': 'Mercado Livre',
        'Uber': 'Uber', 'Uberraides': 'Uber',
        'Pao Quente': 'Pão Quente', 'Pao Quente Paes': 'Pão Quente',
        'Vale Rede': 'Posto Vale', 'Vale Rede De': 'Posto Vale', 'Vale Rede Postos': 'Posto Vale',
        'Nacoes Shopping': 'Nações Shopping',
        'Varela Rosa': 'Varela da Rosa', 'Varela Rosa Rodrigu': 'Varela da Rosa', 'Varela Da Rosa': 'Varela da Rosa',
         'Mercado Livre Mercado': 'Mercado Livre', 'Mercadolivre Mercadolivre': 'Mercado Livre',
        'Karladesamiranda': 'Karla de Sá Miranda', 'Karla De Sa': 'Karla de Sá Miranda',
        'Carlos Rodrigo': 'Carlos Rodrigo', 'Carlos Rodrigo Hebert': 'Carlos Rodrigo',
        **perfil.apelidos_lojas(),
        'Constancio Neto': 'Constancio Neto',
        'Pagamento De Boleto': None,  # placeholder, handled below
    }.get(t, t)
    return (t or 'Outros')[:36]


def descricao_limpa(x):
    rec = str(x.get('recebedor') or '').strip()
    desc = str(x.get('descricao') or '').strip()
    # boleto Nu: o recebedor genérico esconde o favorecido
    if re.search(r'pagamento de boleto', desc, re.I):
        m = re.search(r'boleto efetuado\s*-\s*(.+)$', desc, re.I)
        if m:
            return curto(m.group(1))
    if rec and not re.search(r'pagamento de boleto|transfer[eê]ncia enviada', rec, re.I):
        # prefer short clean name from recebedor, unless it's a generic
        c = curto(rec)
        if c and c != 'Outros':
            return c
    if re.search(r'Transfer[eê]ncia enviada pelo Pix\s*-\s*(.+)', desc, re.I):
        m = re.search(r'Transfer[eê]ncia enviada pelo Pix\s*-\s*(.+)', desc, re.I)
        return curto(m.group(1).split(' - ')[0])
    return curto(rec or desc)


def conta_curta(origem, account_name=None):
    o = str(origem or '')
    an = str(account_name or '').upper()
    if 'Nu Empresas' in o:
        return 'Nu Empresas'
    if 'Mercado Pago' in o:
        return 'Mercado Pago'
    if 'Caixa Visa' in o or 'VISA INFINITE' in an:
        return 'Caixa Visa'
    if 'Visa Fácil' in o or 'VISA FACIL' in an:
        return 'Visa Fácil'
    if 'Inter' in o or re.search(perfil.rx_titular(), an):
        return 'Inter'
    if 'Bradesco' in o or 'BRADESCO' in an:
        return 'Bradesco'
    if 'CAIXA CHEC' in an or 'CAIXA CONT' in an or an.strip() == 'CAIXA':
        return 'Caixa CC'
    if 'CAIXA POUP' in an or 'POUPAN' in an:
        return 'Caixa poup.'
    if o.startswith('Cartão '):
        return o.replace('Cartão ', '')[:16]
    if o.startswith('Banco '):
        rest = o.replace('Banco ', '')
        if rest == 'Pix':
            return 'Caixa CC' if (not an or 'CAIXA' in an) else rest
        return rest[:16]
    return (o or 'Conta')[:16]


def carregar_horas(ids):
    """Busca horário real no JSON bruto do Pluggy (campo date ISO). Sem inventar.
    CSVs do Nu Empresas não têm hora → None."""
    out = {i: None for i in ids}
    if not ids:
        return out, {}
    con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    # também pega account_name da tabela transactions
    contas = {}
    for tid in ids:
        r = con.execute(
            'select account_name from transactions where transaction_id=?', (tid,)
        ).fetchone()
        if r:
            contas[tid] = r[0]
    # horários: um lookup por id (volume típico do mês é pequeno)
    for tid in ids:
        row = con.execute(
            'select json_text from raw_documents where json_text like ? order by id desc limit 1',
            (f'%{tid}%',),
        ).fetchone()
        if not row:
            continue
        try:
            data = json.loads(row[0])
        except Exception:
            continue
        items = data if isinstance(data, list) else (data.get('results') or [])
        hit = next((it for it in items if it.get('id') == tid), None)
        if not hit:
            continue
        raw = hit.get('date') or (hit.get('creditCardMetadata') or {}).get('transactionDateTime')
        if raw and 'T' in str(raw):
            out[tid] = str(raw)
        if not contas.get(tid) and hit.get('accountId'):
            pass
    con.close()
    return out, contas


def iso_para_hora_local(iso):
    """Devolve HH:MM com o relogio que veio na fonte.

    Open Finance/Pluggy no Brasil costuma gravar a hora local do banco com sufixo Z;
    converter como UTC atrasaria 3h. Sem inventar: se nao houver T, devolve None.
    """
    s = str(iso)
    if 'T' not in s:
        return None
    try:
        tpart = s.split('T', 1)[1]
        hh, mm = tpart[0:2], tpart[3:5]
        int(hh); int(mm)
        return f'{hh}:{mm}'
    except Exception:
        return None


ids = [x['id'] for x in itens]
horas, contas_db = carregar_horas(ids)

# monta linhas
linhas = []
for x in itens:
    hora = iso_para_hora_local(horas.get(x['id'])) if horas.get(x['id']) else None
    linhas.append(dict(
        id=x['id'],
        data=x['data'],
        hora=hora,
        desc=descricao_limpa(x),
        cat=x['cat_plano'],
        cat_lab=NOMES.get(x['cat_plano'], x['cat_plano']),
        valor=float(x['valor']),
        conta=conta_curta(x['origem'], contas_db.get(x['id'])),
        cartao=str(x['origem']).startswith('Cart'),
        origem=x['origem'],
    ))

# ordena: dia mais novo primeiro; dentro do dia, hora desc (sem hora no fim do dia)
def chave(r):
    h = r['hora'] or '00:00'
    return (r['data'], h, r['valor'])

linhas.sort(key=chave, reverse=True)
total = round(sum(r['valor'] for r in linhas), 2)
n_tx = len(linhas)
por_conta = collections.Counter()
por_tipo = collections.Counter()
for r in linhas:
    por_conta[(r['cartao'], r['conta'])] += r['valor']
    por_tipo['cartao' if r['cartao'] else 'conta'] += r['valor']

por_dia = collections.OrderedDict()
for r in linhas:
    por_dia.setdefault(r['data'], []).append(r)

# ---------------------------------------------------------------- desenho
K = 2 if a.hd else 1
W, X0, X1 = 1830, 80, 1750
BG, PAN = '#0f172a', '#1e293b'
TXT, CINZA, LINHA = '#e2e8f0', '#94a3b8', '#2c3a50'
ZEBRA = '#273449'

_FC = {}
def F(sz, b=False):
    if (sz, b) not in _FC:
        _FC[(sz, b)] = ImageFont.truetype(
            fontes.caminho(b),
            int(sz * K))
    return _FC[(sz, b)]

# estima altura
n_dias = len(por_dia)
H_EST = 280 + n_dias * 70 + n_tx * 78 + 260 + 40 * max(1, len(por_conta)) + 100 + 260   # 02/12/2026: folga p/ mês sem lançamentos (card saía cortado, com faixa preta)
img = Image.new('RGB', (W * K, H_EST * K), BG)
dr = ImageDraw.Draw(img)

class SD:
    def __init__(s, d): s.d = d
    def text(s, xy, t, font=None, **kw): s.d.text((xy[0] * K, xy[1] * K), t, font=font, **kw)
    def textlength(s, t, font=None): return s.d.textlength(t, font=font) / K
    def rounded_rectangle(s, b, r=0, **kw):
        s.d.rounded_rectangle(tuple(v * K for v in b), r * K, **{k: (v * K if k == 'width' else v) for k, v in kw.items()})
    def line(s, b, **kw):
        s.d.line(tuple(v * K for v in b), **{k: (v * K if k == 'width' else v) for k, v in kw.items()})
    def rectangle(s, b, **kw):
        s.d.rectangle(tuple(v * K for v in b), **kw)

d = SD(dr)

d.rounded_rectangle((30, 30, W - 30, H_EST - 30), 36, fill=PAN)

# cabeçalho
mes_nome = MES_EXT[ref.month - 1]
d.text((X0, 66), f'Extrato do dia a dia · {mes_nome}', font=F(44, True), fill='white')
d.text((X0, 124),
       f'cada gasto das categorias variáveis · valores em R$ · atualizado em {ref.day:02d}/{ref.month:02d}',
       font=F(24), fill=CINZA)

# hero números
d.text((X0, 190), 'TOTAL NO MÊS', font=F(22, True), fill=CINZA)
d.text((X0, 222), f'R$ {brl0(total)}', font=F(64, True), fill='white')
sub = f'{n_tx} lançamento' + ('s' if n_tx != 1 else '') + f' · teto do mês R$ {brl0(sum(tetos.values()))}'
d.text((X0, 300), sub, font=F(24), fill=CINZA)

# colunas
# data/hora | descrição | badge | valor | conta
C_DATA, C_DESC, C_BADGE, C_VAL, C_CONTA = X0, 280, 980, 1380, 1520
y = 360

d.text((C_DATA, y), 'Data', font=F(22, True), fill=CINZA)
d.text((C_DESC, y), 'Descrição', font=F(22, True), fill=CINZA)
d.text((C_BADGE, y), 'Categoria', font=F(22, True), fill=CINZA)
t = 'Valor'; d.text((C_VAL - d.textlength(t, font=F(22, True)), y), t, font=F(22, True), fill=CINZA)
d.text((C_CONTA, y), 'Pago com', font=F(22, True), fill=CINZA)
y += 40
d.line((60, y, W - 60, y), fill=LINHA, width=1)
y += 20

for dia, rs in por_dia.items():
    d_obj = dt.date.fromisoformat(dia)
    dia_tot = round(sum(r['valor'] for r in rs), 2)
    rot = f'{DIAS[d_obj.weekday()]} {d_obj.day:02d}/{d_obj.month:02d}'
    d.rounded_rectangle((60, y - 6, W - 60, y + 46), 14, fill='#334155')
    d.text((X0, y + 8), rot, font=F(26, True), fill='white')
    t = f'R$ {brl(dia_tot)} · {len(rs)} lançamento' + ('s' if len(rs) != 1 else '')
    d.text((W - 80 - d.textlength(t, font=F(24, True)), y + 10), t, font=F(24, True), fill=CINZA)
    y += 60

    for i, r in enumerate(rs):
        if i % 2 == 0:
            d.rounded_rectangle((60, y - 4, W - 60, y + 66), 12, fill=ZEBRA)
        # data + hora
        if r['hora']:
            d.text((C_DATA, y + 8), f'{d_obj.day:02d}/{d_obj.month:02d}', font=F(24), fill=TXT)
            d.text((C_DATA, y + 36), r['hora'], font=F(22), fill=CINZA)
        else:
            d.text((C_DATA, y + 18), f'{d_obj.day:02d}/{d_obj.month:02d}', font=F(24), fill=TXT)
        # descrição
        d.text((C_DESC, y + 18), r['desc'], font=F(28), fill='white')
        # badge categoria
        bg, fg = CAT_COR.get(r['cat'], ('#334155', '#cbd5e1'))
        lab = r['cat_lab']
        tw = d.textlength(lab, font=F(20, True))
        bx0 = C_BADGE
        d.rounded_rectangle((bx0, y + 16, bx0 + tw + 28, y + 50), 16, fill=bg)
        d.text((bx0 + 14, y + 22), lab, font=F(20, True), fill=fg)
        # valor
        vt = f'R$ {brl(r["valor"])}'
        d.text((C_VAL - d.textlength(vt, font=F(28, True)), y + 18), vt, font=F(28, True), fill=TXT)
        # conta
        if r['cartao']:
            lab_t, bgc, fgc = 'CARTÃO', '#7c2d12', '#fed7aa'
        else:
            lab_t, bgc, fgc = 'CONTA', '#1e3a5f', '#bfdbfe'
        tw2 = d.textlength(lab_t, font=F(16, True))
        d.rounded_rectangle((C_CONTA, y + 6, C_CONTA + tw2 + 18, y + 30), 10, fill=bgc)
        d.text((C_CONTA + 9, y + 9), lab_t, font=F(16, True), fill=fgc)
        d.text((C_CONTA, y + 36), r['conta'], font=F(20), fill=TXT if r['cartao'] else CINZA)
        y += 74

    y += 16

# rodapé: totais por conta
y += 10
d.line((60, y, W - 60, y), fill=LINHA, width=1)
y += 24
d.text((X0, y), 'Cartão x conta', font=F(26, True), fill='white')
y += 44
for chave_t, rot_t, cor_t in (('cartao', 'No cartão de crédito (vem na fatura)', '#fdba74'), ('conta', 'Saiu direto da conta (Pix/débito)', '#93c5fd')):
    v = por_tipo.get(chave_t, 0)
    d.text((X0, y), rot_t, font=F(26, True), fill=cor_t)
    t = f'R$ {brl(v)}'
    d.text((C_VAL - d.textlength(t, font=F(26, True)), y), t, font=F(26, True), fill=cor_t)
    y += 40
    for (eh_c, conta), v2 in sorted(por_conta.items(), key=lambda kv: -kv[1]):
        if eh_c != (chave_t == 'cartao'):
            continue
        d.text((X0 + 30, y), conta, font=F(24), fill=CINZA)
        t = f'R$ {brl(v2)}'
        d.text((C_VAL - d.textlength(t, font=F(24)), y), t, font=F(24), fill=TXT)
        y += 36
    y += 12

y += 20
n_com_hora = sum(1 for r in linhas if r['hora'])
nota = f'{n_com_hora} de {n_tx} com horário da fonte (Pluggy) · Nu Empresas sem hora no extrato CSV'
d.text((X0, y), nota, font=F(20), fill='#64748b')
y += 40
# 12/12/2026 (usuário): impostos da empresa (Nu Empresas) são exceção, fora do dia a dia; mostrados à parte, fora do total
try: _imp = motor.impostos_empresa(ini_m.isoformat(), ref.isoformat())
except Exception: _imp = []
if _imp:
    _tipos = []
    for _x in _imp:
        _t = _x['recebedor'].split(' (')[0]
        if _t not in _tipos: _tipos.append(_t)
    _datas = ', '.join(f"{_d[8:10]}/{_d[5:7]}" for _d in sorted({_x['data'] for _x in _imp}))
    d.text((X0, y), f"Fora do dia a dia (exceção): impostos da empresa pagos pela Nu Empresas R$ {brl(sum(_x['valor'] for _x in _imp))} ({' e '.join(_tipos)}, {_datas})", font=F(20), fill='#64748b')
    y += 40
d.text((X0, y),
       'Verde só marca conquista · este card é privado (mostra nomes) · não vai para o grupo',
       font=F(20), fill='#64748b')
y += 60

os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
final = img.crop((0, 0, W * K, int((y + 30) * K)))
# redesenha a borda com a altura certa
img2 = Image.new('RGB', final.size, BG)
dr2 = ImageDraw.Draw(img2)
dr2.rounded_rectangle((30 * K, 30 * K, (W - 30) * K, final.size[1] - 30 * K), 36 * K, fill=PAN)
img2.paste(final.crop((0, 0, final.size[0], final.size[1])), (0, 0))
# simpler: just save the crop; the outer bg already shows
# 02/12/2026: fecha o painel embaixo (antes a imagem saía cortada, sem a borda de baixo): faixa de fundo + cantos arredondados
_dz = ImageDraw.Draw(final); _hh = final.size[1]; _r = 36 * K
_dz.rectangle((0, _hh - 30 * K, W * K, _hh), fill=BG)
_cn = Image.new('RGB', (2 * _r, 2 * _r), BG); ImageDraw.Draw(_cn).rounded_rectangle((0, 0, 2 * _r - 1, 2 * _r - 1), _r, fill=PAN)
final.paste(_cn.crop((0, _r, _r, 2 * _r)), (30 * K, _hh - 30 * K - _r))
final.paste(_cn.crop((_r, _r, 2 * _r, 2 * _r)), ((W - 30) * K - _r, _hh - 30 * K - _r))
final.save(a.out, optimize=True)

print(json.dumps(dict(
    arquivo=a.out,
    mes=f'{ref.year}-{ref.month:02d}',
    ref=str(ref),
    n=n_tx,
    total=round(total, 2),
    com_hora=n_com_hora,
    sem_hora=n_tx - n_com_hora,
    por_conta={('Cartão ' if k[0] else 'Conta ')+k[1]: round(v, 2) for k, v in por_conta.items()},
    por_tipo={k: round(v, 2) for k, v in por_tipo.items()},
    por_categoria={k: round(sum(r['valor'] for r in linhas if r['cat'] == k), 2) for k in tetos},
    largura=final.size[0],
    altura=final.size[1],
), ensure_ascii=False, indent=1))
