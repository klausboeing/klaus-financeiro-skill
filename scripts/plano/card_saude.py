"""Card 'Saúde financeira': próximas faturas, colchão e dívida do cartão (só leitura).
Uso: python3 card_saude.py [--ref AAAA-MM-DD] [--out arquivo.png]"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil, fontes  # noqa: E402
import argparse, datetime as dt, os, sys, json
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras_card, extras_novos
ap = argparse.ArgumentParser(); ap.add_argument('--ref'); ap.add_argument('--out', default=caminhos.saida('card_saude_financeira.png'))
ap.add_argument('--mobile', action='store_true', help='também gera a versão celular (1080 px, uma imagem por seção)')
ap.add_argument('--mobile-dir', default=caminhos.saida('cards_mobile'))
a = ap.parse_args()
ref = dt.date.fromisoformat(a.ref) if a.ref else dt.date.today()
W = 1830; X0 = 80
F = lambda s, b=False: ImageFont.truetype(fontes.caminho(b), s)
def brl(v): s = f"{abs(round(v)):,.0f}".replace(',', '.'); return ("−" if round(v) < 0 else "") + s
D = extras_card.dados(ref)
C = extras_novos.compromissos_dados(ref, D)
G = extras_novos.placar_dados()
def ddmm(x): return f'{x.day:02d}/{x.month:02d}'
def rodape():
    col = {c['nome']: c['nota'] for c in D['colchao']}
    return ['Fontes: saldos e faturas do Open Finance (Pluggy, sinc. ' + ddmm(dt.date.fromisoformat(str(D['divida']['sinc']))) + '), extrato Nu Empresas ('
            + col.get(perfil.nome('conta_pj', 'Conta PJ'), '') + '), parcelas lidas das faturas dos cartões.',
            'Fatura informada: ' + D['fi_fonte'] + '.',
            'Lacunas: conta Caixa com lançamentos só até ' + next((v for k, v in col.items() if 'corrente' in k.lower()), '').split('último lançamento ')[-1]
            + '; cartões marcados como parados no perfil não têm dado novo; projeção da dívida não inclui compras novas.']
def render(H):
    img = Image.new('RGB', (W, H), '#0f172a'); d = ImageDraw.Draw(img)
    d.rounded_rectangle((30, 30, W-30, H-30), 36, fill='#1e293b')
    d.text((80, 70), 'Saúde financeira', font=F(60, True), fill='white')
    d.text((80, 145), f'Compromissos, faturas, dinheiro em conta, dívida e placar · valores em R$ · atualizado em {ddmm(ref)}', font=F(28), fill='#94a3b8')
    d.line((60, 220, W-60, 220), fill='#334155', width=2)
    y = extras_novos.desenhar_compromissos(d, 240, C, D, W, X0, F, brl)
    y = extras_card.desenhar(d, y, D, W, X0, F, brl)
    if G: y = extras_novos.desenhar_placar(d, y, G, W, X0, F, brl)
    y -= 40
    d.line((60, y, W-60, y), fill='#334155', width=2); y += 22
    for t in rodape():
        d.text((X0, y), t, font=F(22), fill='#94a3b8'); y += 34
    return img, y + 50
_, h = render(4000)
img, _ = render(h)
img.save(a.out)
mob = None
if a.mobile:
    import mobile
    mob = mobile.saude(ref, D, C, G, rodape(), a.mobile_dir)
print(json.dumps(dict(out=a.out, mobile=mob, size=img.size, fatura_caixa_fonte=D['fi_fonte'], total_faturas=round(sum(f['valor'] for f in D['faturas'] if f['conta']), 2),
      colchao=round(extras_card.soma_grupo(D, 'colchao'), 2), dia_a_dia=round(extras_card.soma_grupo(D, 'dia'), 2), em_contas=round(sum(c['valor'] for c in D['colchao']), 2), divida=D['divida']['total'],
      comprometido=round(C['comprometido'], 2), livre=round(C['livre'], 2), renda_nov=C['renda'], parcelas_nov=C['parcelas'], pontos=G and G['pontos_total']), ensure_ascii=False))
