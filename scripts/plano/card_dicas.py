"""PROTÓTIPO (01/11/2026): card 'Dicas da semana', exemplo para a gamificação.
Mesmo visual de card_orcamento_respiro.py (fundo escuro, cantos arredondados, respiro, número em destaque,
azul acinzentado neutro, verde só para conquista, amarelo/vermelho para aviso, HD K=2, 3660 px).
Escolhe 3 desafios pelos dados reais (motor.py) do mês de `ref` e da semana passada, para a semana seguinte.
Salva os desafios em desafios_semana.json (regras legíveis por máquina) para a gamificação avaliar depois.
Não altera gamificacao.json; só lê os pontos de lá.
Uso: python3 card_dicas.py [--ref AAAA-MM-DD] [--out card.png] [--json desafios_semana.json] [--sem-json]
     python3 card_dicas.py --avaliar desafios_semana.json [--ate AAAA-MM-DD]   (só avalia e imprime, sem desenhar)"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil, fontes  # noqa: E402
import argparse, json, calendar, datetime as dt, os, sys, collections
from PIL import Image, ImageDraw, ImageFont
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import motor

MES = ['jan','fev','mar','abr','mai','jun','jul','ago','set','out','nov','dez']
MESES_EXT = ['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro']
DIAS = ['segunda','terça','quarta','quinta','sexta','sábado','domingo']
NOME = {'Supermercado e padaria': 'Supermercado', 'Restaurantes e delivery': 'Restaurantes e delivery', 'Carro e transporte': 'Carro e transporte',
        'Saúde e farmácia': 'Saúde e farmácia', 'Casa e manutenção': 'Casa e manutenção', 'Roupas e beleza': 'Roupas e beleza', 'Diversos': 'Diversos'}
# categorias do dia a dia que o casal controla direto (o desafio (a) sai daqui; mercado tem desafio próprio)
CONTROLAVEIS = ['Restaurantes e delivery', 'Carro e transporte', 'Diversos', 'Roupas e beleza']
def brl(v): s = f"{abs(round(v)):,.0f}".replace(',', '.'); return ("−" if round(v) < 0 else "") + s
def dm(d): return f'{d.day:02d}/{d.month:02d}'

# ---------------- avaliação automática (a gamificação pode importar isto) ----------------
def gasto_regra(regra, ate=None):
    """Soma o gasto que a regra olha, de regra['de'] até min(regra['ate'], ate)."""
    de = dt.date.fromisoformat(regra['de']); fim = dt.date.fromisoformat(regra['ate'])
    if ate: fim = min(fim, ate)
    if fim < de: return 0.0, []
    g, _ = motor.gastos(de.isoformat(), fim.isoformat())
    cats = regra.get('categorias') or ([regra['categoria']] if regra.get('categoria') else None)
    tot = 0.0; dias = collections.defaultdict(float)
    for x in g:
        if cats and x['cat_plano'] not in cats: continue
        if not cats and x['cat_plano'] not in motor.tetos_flex_semana(json.load(open(os.path.join(caminhos.PLANO, 'metas.json'))), de): continue
        d_ = dt.date.fromisoformat(x['data'])
        if 'dias_semana' in regra and d_.weekday() not in regra['dias_semana']: continue
        tot += x['valor']; dias[x['data']] += x['valor']
    return tot, dias

def avaliar(desafio, hoje=None):
    """Devolve 'aberto', 'feito' ou 'nao_deu'. Só fecha depois do último dia da regra (ou antes, se já estourou)."""
    r = desafio['regra']; hoje = hoje or dt.date.today()
    fim = dt.date.fromisoformat(r['ate']); fechada = hoje > fim
    tot, dias = gasto_regra(r, hoje)
    if r['tipo'] in ('teto_categoria', 'zero_categoria_dias'):
        if tot > r['max'] + 0.5: return 'nao_deu'
        return 'feito' if fechada else 'aberto'
    if r['tipo'] == 'dias_sem_gasto':
        de = dt.date.fromisoformat(r['de']); ult = min(fim, hoje)
        zero = sum(1 for i in range((ult - de).days + 1) if dias.get((de + dt.timedelta(days=i)).isoformat(), 0) < 1)
        if zero >= r['min_dias']: return 'feito'
        return 'nao_deu' if fechada else 'aberto'
    return 'aberto'

# ---------------- escolha dos desafios pelos dados ----------------
def escolher(ref, metas):
    ini_m = ref.replace(day=1); dim = calendar.monthrange(ref.year, ref.month)[1]
    seg_prox = ref + dt.timedelta(days=7 - ref.weekday()) if ref.weekday() != 0 else ref
    if ref.weekday() == 0: seg_prox = ref
    dom_prox = seg_prox + dt.timedelta(days=6)
    seg_pass = seg_prox - dt.timedelta(days=7)
    tet_m = motor.tetos_flex_mes(metas, f'{ref.year}-{ref.month:02d}')
    ym_prox = f'{seg_prox.year}-{seg_prox.month:02d}'; tet_m_prox = motor.tetos_flex_mes(metas, ym_prox)
    tet_s = motor.tetos_flex_semana(metas, seg_prox)
    g, _ = motor.gastos(min(ini_m, seg_pass).isoformat(), ref.isoformat())
    gm = collections.defaultdict(float); gp = collections.defaultdict(float); maior = collections.defaultdict(float)
    meio = collections.defaultdict(float)   # restaurantes de terça a quinta, por dia
    for x in g:
        k = x['cat_plano']
        if k not in tet_m: continue
        d_ = dt.date.fromisoformat(x['data'])
        if ini_m <= d_ <= ref:
            gm[k] += x['valor']; maior[k] = max(maior[k], x['valor'])
            if k == 'Restaurantes e delivery' and d_.weekday() in (1, 2, 3) and x['valor'] >= 1: meio[x['data']] += x['valor']
        if seg_pass <= d_ <= ref: gp[k] += x['valor']
    rule = lambda **kw: dict(de=seg_prox.isoformat(), ate=dom_prox.isoformat(), **kw)
    # (a) categoria que mais passou do teto no mês, entre as controláveis; ignora estouro puxado por uma compra pontual (> 40% do mês)
    cand = [(gm[k] / tet_m[k], k) for k in CONTROLAVEIS if tet_m.get(k) and gm[k] > tet_m[k] and maior[k] <= 0.4 * gm[k]]
    excl = [k for k in tet_m if gm[k] > tet_m[k] and k not in CONTROLAVEIS and k != 'Supermercado e padaria']   # ex.: Casa (obra pontual)
    if not cand: cand = [(gm[k] / tet_m[k], k) for k in CONTROLAVEIS if tet_m.get(k)]
    _, ka = max(cand); lim_a = tet_s[ka]
    A = dict(id='teto_' + ka.split()[0].lower(), titulo=f'{NOME[ka]} até R$ {brl(lim_a)} na semana',
             motivo=f'{NOME[ka]} passou R$ {brl(gm[ka] - tet_m[ka])} em {MESES_EXT[ref.month-1]} (R$ {brl(gm[ka])} de {brl(tet_m[ka])}). Na semana passada foram R$ {brl(gp[ka])}.',
             acao=f'Gastar no máximo R$ {brl(lim_a)} em {NOME[ka].lower()} de {dm(seg_prox)} a {dm(dom_prox)}, o teto da semana.',
             dica='Combinar antes os dias de comer fora e deixar o resto em casa.' if ka.startswith('Restaurantes') else 'Juntar as saídas de carro e planejar o abastecimento.',
             regra=rule(tipo='teto_categoria', categoria=ka, max=round(lim_a, 2)), limite=round(lim_a, 2), pontos=10, status='aberto',
             numeros=dict(gasto_mes=round(gm[ka], 2), teto_mes=tet_m[ka], passou=round(gm[ka] - tet_m[ka], 2), semana_passada=round(gp[ka], 2),
                          estouraram_fora_do_desafio=excl))
    # (b) supermercado dentro do teto semanal
    kb = 'Supermercado e padaria'; lim_b = tet_s[kb]; media = gm[kb] / ref.day * 7
    B = dict(id='teto_supermercado', titulo=f'Supermercado até R$ {brl(lim_b)}',
             motivo=f'Em {MESES_EXT[ref.month-1]} foram R$ {brl(gm[kb])} no mercado, uns R$ {brl(media)} por semana; em {MESES_EXT[seg_prox.month-1]} o teto do mês cai para R$ {brl(tet_m_prox[kb])}.',
             acao=f'Ficar em até R$ {brl(lim_b)} em supermercado e padaria de {dm(seg_prox)} a {dm(dom_prox)}.',
             dica='Lista pronta antes de sair e uma compra grande na semana; padaria só no que estiver na lista.',
             regra=rule(tipo='teto_categoria', categoria=kb, max=round(lim_b, 2)), limite=round(lim_b, 2), pontos=10, status='aberto',
             numeros=dict(gasto_mes=round(gm[kb], 2), media_semana=round(media, 2), teto_mes_seguinte=tet_m_prox[kb], semana_passada=round(gp[kb], 2)))
    # (c) hábito: meio da semana sem restaurante nem delivery
    kc = 'Restaurantes e delivery'; tm = sum(meio.values())
    C = dict(id='meio_semana_sem_delivery', titulo='Terça a quinta sem restaurante nem delivery',
             motivo=f'Em {MESES_EXT[ref.month-1]}, só de terça a quinta, foram R$ {brl(tm)} em restaurantes e delivery, em {len(meio)} dias.',
             acao=f'Nenhum gasto em restaurantes e delivery na terça {dm(seg_prox + dt.timedelta(1))}, quarta {dm(seg_prox + dt.timedelta(2))} e quinta {dm(seg_prox + dt.timedelta(3))}.',
             dica='Deixar a janta do meio da semana adiantada no domingo.',
             regra=dict(de=(seg_prox + dt.timedelta(1)).isoformat(), ate=(seg_prox + dt.timedelta(3)).isoformat(), tipo='zero_categoria_dias', categoria=kc,
                        dias_semana=[1, 2, 3], max=0), limite=0, pontos=5, status='aberto',
             numeros=dict(gasto_ter_qui_mes=round(tm, 2), dias=len(meio)))
    return seg_prox, dom_prox, seg_pass, [A, B, C]

# ---------------- desenho (mesmo visual do respiro) ----------------
W = 1830; K = 2
VERDE, VERDE_L, NEUTRO, NEUTRO_L, AMAR, VERM = '#22c55e', '#86efac', '#7c9cc4', '#a9bdd8', '#f59e0b', '#ef4444'
CINZA, FUNDO, CARD, LINHA, ZEBRA = '#94a3b8', '#0f172a', '#1e293b', '#2c3a50', '#273449'
F = lambda s, b=False: ImageFont.truetype(fontes.caminho(b), s*K)
class _SD:
    def __init__(s, dr): s.dr = dr
    def _b(s, b): return tuple(v*K for v in b)
    def text(s, xy, t, font=None, **kw): s.dr.text((xy[0]*K, xy[1]*K), t, font=font, **kw)
    def textlength(s, t, font=None): return s.dr.textlength(t, font=font)/K
    def rounded_rectangle(s, b, r=0, width=1, **kw): s.dr.rounded_rectangle(s._b(b), r*K, width=width*K, **kw)
    def line(s, b, width=1, **kw): s.dr.line(s._b(b), width=width*K, **kw)
class _Medidor(_SD):
    def text(s, *a_, **k_): pass
    def rounded_rectangle(s, *a_, **k_): pass
    def line(s, *a_, **k_): pass

def status_icone(d, x, y, st, t=40):
    """Status desenhado (a fonte não tem emoji): aberto = quadrado vazio, feito = verde com visto, não deu = vermelho com X."""
    if st == 'feito':
        d.rounded_rectangle((x, y, x+t, y+t), 9, fill=VERDE)
        d.line((x+t*.24, y+t*.52, x+t*.43, y+t*.72), fill='white', width=5); d.line((x+t*.43, y+t*.72, x+t*.78, y+t*.30), fill='white', width=5)
    elif st == 'nao_deu':
        d.rounded_rectangle((x, y, x+t, y+t), 9, fill=VERM)
        d.line((x+t*.28, y+t*.28, x+t*.72, y+t*.72), fill='white', width=5); d.line((x+t*.72, y+t*.28, x+t*.28, y+t*.72), fill='white', width=5)
    else:
        d.rounded_rectangle((x, y, x+t, y+t), 9, outline=NEUTRO_L, width=4)

def quebra(d, t, font, maxw):
    out, cur = [], ''
    for w_ in t.replace('R$ ', 'R$\u00a0').split(' '):   # 'R$ 1.750' nunca quebra no meio
        n_ = (cur + ' ' + w_).strip()
        if d.textlength(n_, font=font) <= maxw: cur = n_
        else: out.append(cur); cur = w_
    if cur: out.append(cur)
    return out

def desenhar(d, ref, seg, dom, des, gam):
    X0, X1 = 80, W - 80
    d.text((X0, 70), f'Dicas da semana · {dm(seg)} a {dm(dom)}', font=F(60, True), fill='white')
    d.text((X0, 145), f'baseadas na semana passada e no mês de {MESES_EXT[ref.month-1]}', font=F(28), fill=CINZA)
    y = 195 + 110
    d.line((60, y - 65, W-60, y - 65), fill=LINHA, width=1)
    # hero: pontos
    pts = int(gam.get('pontos_total') or 0); meta = int((gam.get('regras') or {}).get('meta_premio') or 100)
    d.text((X0, y), 'PONTOS DO PRÊMIO', font=F(24, True), fill=CINZA)
    num = f'{pts} de {meta}'; d.text((X0, y + 36), num, font=F(68, True), fill=VERDE if pts >= meta else 'white')
    falt = max(meta - pts, 0)
    uc = gam.get('ultima_conquista') or {}
    det = f'faltam {falt} pontos' + (f' · último: {uc.get("texto")} (+{uc.get("pontos")}' + (', a confirmar no fechamento)' if not uc.get('confirmado') else ')') if uc else '')
    d.text((X0, y + 122), det, font=F(24), fill=CINZA)
    y += 205
    pot = sum(x['pontos'] for x in des)
    bw = X1 - X0; f1 = bw * min(pts, meta) / meta; f2 = bw * min(pts + pot, meta) / meta
    d.rounded_rectangle((X0, y, X1, y + 40), 20, fill=FUNDO)
    if f2 > f1: d.rounded_rectangle((X0 + max(f1 - 20, 0), y, X0 + f2, y + 40), 20, outline=NEUTRO, width=3)
    if f1 > 40: d.rounded_rectangle((X0, y, X0 + f1, y + 40), 20, fill=VERDE if pts >= meta else NEUTRO)
    y += 56
    d.text((X0, y), f'{pts} hoje', font=F(24, True), fill=NEUTRO)
    t_ = f'contorno: +{pot} possíveis nesta semana'; d.text((X0 + f2 - d.textlength(t_, font=F(24)) if X0 + f2 - d.textlength(t_, font=F(24)) > X0 + 200 else X0 + 200, y), t_, font=F(24), fill=CINZA)
    t_ = f'{meta}'; d.text((X1 - d.textlength(t_, font=F(24, True)), y), t_, font=F(24, True), fill=CINZA)
    y += 40 + 110
    d.line((60, y - 65, W-60, y - 65), fill=LINHA, width=1)
    # desafios
    d.text((X0, y), 'Desafios da semana', font=F(34, True), fill='white')
    d.text((X0 + d.textlength('Desafios da semana', font=F(34, True)) + 24, y + 8), 'escolhidos pelos números; cada um vale pontos', font=F(24), fill=CINZA)
    y += 80
    for i, x in enumerate(des, 1):
        ix = X0 + 30; tx = ix + 76; maxw = X1 - 30 - tx
        y0 = y; yy = y + 32
        # medida antes de desenhar o fundo
        linhas = [(F(26), CINZA, 'Por quê: ', x['motivo']), (F(26), 'white', 'Meta: ', x['acao']), (F(24), CINZA, 'Dica: ', x['dica'])]
        blocos = [(fn, c, quebra(d, lab + tx_, fn, maxw)) for fn, c, lab, tx_ in linhas]
        h = 32 + 50 + 18 + sum(len(b_) * (fn.size // K + 14) + 16 for fn, c, b_ in blocos) + 20
        d.rounded_rectangle((60, y0, W-60, y0 + h), 22, fill=ZEBRA)
        status_icone(d, ix, yy + 2, x['status'], 44)
        d.text((tx, yy), f'{i}. {x["titulo"]}', font=F(34, True), fill='white')
        pl = f'+{x["pontos"]} pts'; pw = d.textlength(pl, font=F(26, True))
        d.rounded_rectangle((X1 - 30 - pw - 36, yy, X1 - 30, yy + 46), 23, fill='#334155'); d.text((X1 - 30 - pw - 18, yy + 8), pl, font=F(26, True), fill='white')
        yy += 50 + 18
        for fn, c, b_ in blocos:
            for j, l_ in enumerate(b_):
                if j == 0 and ':' in l_:
                    lab, rest = l_.split(': ', 1)
                    d.text((tx, yy), lab + ':', font=F(fn.size // K, True), fill=c)
                    d.text((tx + d.textlength(lab + ': ', font=F(fn.size // K, True)), yy), rest, font=fn, fill=c)
                else: d.text((tx, yy), l_, font=fn, fill=c)
                yy += fn.size // K + 14
            yy += 16
        y = y0 + h + 30
    y += 110 - 30
    d.line((60, y - 65, W-60, y - 65), fill=LINHA, width=1)
    # placar
    d.text((X0, y), 'Placar da semana', font=F(34, True), fill='white'); y += 70
    for i, x in enumerate(des):
        if i % 2 == 0: d.rounded_rectangle((60, y - 8, W-60, y + 50), 14, fill=ZEBRA)
        status_icone(d, X0, y + 3, x['status'], 34)
        d.text((X0 + 56, y + 4), x['titulo'], font=F(28), fill='#e2e8f0')
        t_ = f'+{x["pontos"]}'; d.text((X1 - d.textlength(t_, font=F(28, True)), y + 4), t_, font=F(28, True), fill='#e2e8f0')
        y += 58
    d.rounded_rectangle((60, y - 8, W-60, y + 56), 16, fill='#334155')
    d.text((X0, y + 6), 'Possível na semana', font=F(30, True), fill='white')
    t_ = f'{pot} pts'; d.text((X1 - d.textlength(t_, font=F(30, True)), y + 6), t_, font=F(30, True), fill='white')
    y += 80
    fica = pts + pot
    t_ = (f'Hoje são {pts} de {meta}; faltam {falt}. Fechando os três desafios, vão para {fica} e ficam faltando {max(meta - fica, 0)}.'
          if fica < meta else f'Hoje são {pts} de {meta}. Fechando os três desafios, o prêmio sai nesta semana.')
    for l_ in quebra(d, t_, F(26), X1 - X0): d.text((X0, y), l_, font=F(26), fill=NEUTRO_L); y += 40
    y += 110
    d.line((60, y - 65, W-60, y - 65), fill=LINHA, width=1)
    # rodapé
    t_ = 'Na quinta mostramos como estão os desafios'; d.text(((W - d.textlength(t_, font=F(30, True))) / 2, y), t_, font=F(30, True), fill='white'); y += 60
    itens = [('aberto', 'aberto'), ('feito', 'feito'), ('nao_deu', 'não deu')]
    tw = sum(34 + 14 + d.textlength(l_, font=F(24)) + 40 for _, l_ in itens) - 40; xx = (W - tw) / 2
    for st, l_ in itens:
        status_icone(d, xx, y, st, 30); xx += 30 + 14; d.text((xx, y + 2), l_, font=F(24), fill=CINZA); xx += d.textlength(l_, font=F(24)) + 40
    y += 50
    t_ = 'Verde: conquista · Azul acinzentado: em andamento · Amarelo: perto do limite · Vermelho: estourou'
    d.text(((W - d.textlength(t_, font=F(24))) / 2, y), t_, font=F(24), fill=CINZA)
    return y + 40 + 80

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--ref'); ap.add_argument('--out', default=caminhos.saida('card_dicas_exemplo.png'))
    ap.add_argument('--json', default=os.path.join(caminhos.PLANO, 'desafios_semana.json')); ap.add_argument('--sem-json', action='store_true')
    ap.add_argument('--avaliar', metavar='DESAFIOS_JSON'); ap.add_argument('--ate')
    a = ap.parse_args()
    if a.avaliar:
        J = json.load(open(a.avaliar)); hoje = dt.date.fromisoformat(a.ate) if a.ate else dt.date.today()
        print(json.dumps([dict(id=x['id'], status=avaliar(x, hoje), gasto=round(gasto_regra(x['regra'], hoje)[0], 2)) for x in J['desafios']], ensure_ascii=False, indent=1)); sys.exit()
    ref = dt.date.fromisoformat(a.ref) if a.ref else dt.date.today()
    metas = json.load(open(os.path.join(caminhos.PLANO, 'metas.json'))); gam = json.load(open(os.path.join(caminhos.PLANO, 'gamificacao.json')))
    seg, dom, seg_pass, des = escolher(ref, metas)
    for x in des: x['status'] = avaliar(x, ref)
    H = int(desenhar(_Medidor(ImageDraw.Draw(Image.new('RGB', (10, 10)))), ref, seg, dom, des, gam))
    img = Image.new('RGB', (W*K, H*K), FUNDO); d = _SD(ImageDraw.Draw(img))
    d.rounded_rectangle((30, 30, W-30, H-30), 36, fill=CARD)
    desenhar(d, ref, seg, dom, des, gam); img.save(a.out)
    J = dict(semana=dict(inicio=seg.isoformat(), fim=dom.isoformat()), gerado_em=dt.datetime.now().isoformat(timespec='seconds'), ref=ref.isoformat(),
             base=dict(mes=f'{ref.year}-{ref.month:02d}', semana_passada=dict(inicio=seg_pass.isoformat(), fim=(seg_pass + dt.timedelta(6)).isoformat(), dados_ate=ref.isoformat())),
             pontos_atuais=int(gam.get('pontos_total') or 0), meta_premio=int((gam.get('regras') or {}).get('meta_premio') or 100),
             pontos_possiveis=sum(x['pontos'] for x in des),
             status_valores={'aberto': 'semana em andamento', 'feito': 'cumprido', 'nao_deu': 'não cumprido'},
             tipos_regra={'teto_categoria': 'soma da categoria de de a ate <= max', 'zero_categoria_dias': 'soma da categoria nos dias_semana (0 = segunda) de de a ate <= max',
                          'dias_sem_gasto': 'pelo menos min_dias sem gasto do dia a dia (< R$ 1) de de a ate'},
             avaliar_com='python3 card_dicas.py --avaliar desafios_semana.json --ate AAAA-MM-DD',
             desafios=[{k: x[k] for k in ('id', 'titulo', 'regra', 'limite', 'pontos', 'status', 'motivo', 'acao', 'dica', 'numeros')} for x in des])
    if not a.sem_json: json.dump(J, open(a.json, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(dict(out=a.out, tamanho=img.size, json=None if a.sem_json else a.json, desafios=J['desafios']), ensure_ascii=False, indent=1))
