#!/usr/bin/env python3
"""Cruzamento das linhas genéricas do iFood (cartão 'IFD*BR', Pix 'IFOOD.COM') com os e-mails de pedido do iFood.

O script NÃO acessa o Gmail (não tem MCP). Quem busca os e-mails é o agente da rotina, em modo só leitura,
e grava o resultado aqui. Passos completos em IFOOD_MATCH.md.

  python3 ifood_match.py pendentes [--desde AAAA-MM-DD] [--ate AAAA-MM-DD]
      -> JSON com as linhas genéricas ainda sem resultado no cache, com a busca Gmail sugerida.
  python3 ifood_match.py gravar --id TX --email-id MSG --loja "Droga Raia" --itens "fralda, lenço" [--categoria "..."]
      -> grava um casamento. Sem --categoria, classifica pela loja + itens (farmácia > mercado > restaurante).
  python3 ifood_match.py sem-email --id TX
      -> registra que a busca foi feita e não achou e-mail (não busca de novo depois de 7 dias da compra).
  python3 ifood_match.py status
"""
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
import os, sys, re, json, argparse, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import motor

CACHE = motor.IFOOD_CACHE
GENERICO_RX = re.compile(r'^(IFD\*\s*BR|IFD\*|IFOOD(\.COM)?|IFOOD\.COM AGENCIA DE RESTAURANTES ONLINE S\.?A\.?)\s*$', re.I)
SAUDE_RX = re.compile(perfil.juntar_rx(r'FARM|DROG|RAIA|DROGASIL|PAGUE MENOS|DIMED|MEDICAMENT|REM[EÉ]DIO|FRALDA|POMPOM|PAMPERS|HUGGIES|LEN[CÇ]O UMED|SHAMPOO|SABONETE|ABSORVENTE|PROTETOR|DESODORANTE|ESCOVA DENTAL|CREME DENTAL|HIGIENE|DIPIRONA|PARACETAMOL|IBUPROFENO|VITAMINA', 'farmacias_regex'), re.I)
MERCADO_RX = re.compile(r'MERCADO|SUPERMERC|HORTI|FRUTI|SACOL[AÃ]O|ATACAD|ASSA[IÍ]|CARREFOUR|ZAFFARI|BIG |NACIONAL|CONVENI[EÊ]NCIA|EMP[OÓ]RIO|A[CÇ]OUGUE|PADARIA|IFOOD MERCADO', re.I)
CATS = ('Saúde e farmácia', 'Supermercado e padaria', 'Restaurantes e delivery')


def classificar(loja, itens=''):
    t = f'{loja} {itens}'
    if SAUDE_RX.search(t): return 'Saúde e farmácia'
    if MERCADO_RX.search(t): return 'Supermercado e padaria'
    return 'Restaurantes e delivery'


def ler():
    try: return json.load(open(CACHE))
    except Exception: return {'_sobre': 'Cache do cruzamento iFood x Gmail. Ver IFOOD_MATCH.md. status: casado | sem_email.', 'itens': []}


def salvar(c):
    c['itens'].sort(key=lambda i: i.get('data', ''))
    tmp = CACHE + '.tmp'; json.dump(c, open(tmp, 'w'), ensure_ascii=False, indent=1); os.replace(tmp, CACHE)


def genericas(desde, ate):
    import json as _j
    g, _ = motor.gastos(desde, ate)
    manual = set()
    try: manual = {i.get('id') for i in _j.load(open(motor.OVERRIDES)).get('itens', [])}
    except Exception: pass
    out = []
    for x in g:
        desc = str(x['descricao']).strip(); rec = str(x.get('recebedor') or '').strip()
        alvo = desc if x['origem'].startswith('Cart') else rec
        if not GENERICO_RX.match(alvo): continue
        if x['cat_plano'] not in CATS: continue
        out.append(dict(id=x['id'], data=x['data'][:10], origem='cartao' if x['origem'].startswith('Cart') else 'pix',
                        descricao=desc if x['origem'].startswith('Cart') else rec, valor=round(abs(x['valor']), 2),
                        cat_atual=x['cat_plano'], ajuste_manual=x['id'] in manual))
    return out


def busca_gmail(l):
    d = dt.date.fromisoformat(l['data'])
    v = f"{l['valor']:.2f}".replace('.', ',')
    return dict(query=f"from:ifood.com.br after:{(d - dt.timedelta(days=3)):%Y/%m/%d} before:{(d + dt.timedelta(days=2)):%Y/%m/%d}",
                query_valor=f'"{v}" ifood', janela_dias="data do e-mail entre -2 e +1 dia da data da linha (cartão pode atrasar)",
                valor_aceito=f"{l['valor'] - 0.05:.2f} a {l['valor'] + 0.05:.2f}")


def cmd_pendentes(a):
    c = ler(); hoje = dt.date.today()
    feito = {}
    for i in c['itens']: feito[i['id']] = i
    pend = []
    for l in genericas(a.desde, a.ate):
        i = feito.get(l['id'])
        if l['ajuste_manual'] or (i and i['status'] == 'casado'): continue
        if i and i['status'] == 'sem_email':
            # tenta de novo só enquanto a compra é recente (e-mail pode chegar atrasado / id PENDING muda)
            if (hoje - dt.date.fromisoformat(l['data'])).days > 7: continue
            if i.get('verificado_em') == hoje.isoformat(): continue
        l['gmail'] = busca_gmail(l); pend.append(l)
    print(json.dumps(dict(pendentes=pend, total=len(pend)), ensure_ascii=False, indent=1))


def _linha(id_):
    for l in genericas('2025-01-01', (dt.date.today() + dt.timedelta(days=40)).isoformat()):
        if l['id'] == id_: return l
    sys.exit(f'transaction_id {id_} não é uma linha genérica do iFood')


def _upsert(c, item):
    c['itens'] = [i for i in c['itens'] if i['id'] != item['id']] + [item]


def cmd_gravar(a):
    l = _linha(a.id); c = ler()
    cat = a.categoria or classificar(a.loja, a.itens)
    if cat not in CATS: sys.exit(f'categoria inválida: {cat}')
    loja = re.sub(r'\s+', ' ', a.loja).strip()
    _upsert(c, dict(id=l['id'], data=l['data'], descricao=l['descricao'], valor=l['valor'], origem=l['origem'], status='casado',
                    email_id=a.email_id, loja=loja, itens=a.itens[:120], cat_plano=cat, recebedor=f'iFood {loja}'[:40],
                    verificado_em=dt.date.today().isoformat()))
    salvar(c); print(json.dumps(dict(ok=True, id=l['id'], loja=loja, cat_plano=cat), ensure_ascii=False))


def cmd_sem_email(a):
    l = _linha(a.id); c = ler()
    _upsert(c, dict(id=l['id'], data=l['data'], descricao=l['descricao'], valor=l['valor'], origem=l['origem'], status='sem_email',
                    verificado_em=dt.date.today().isoformat(), nota=a.nota or ''))
    salvar(c); print(json.dumps(dict(ok=True, id=l['id'], status='sem_email'), ensure_ascii=False))


def cmd_status(a):
    c = ler(); print(json.dumps(c, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); s = p.add_subparsers(dest='cmd', required=True)
    x = s.add_parser('pendentes'); x.add_argument('--desde', default=(dt.date.today() - dt.timedelta(days=45)).isoformat()); x.add_argument('--ate', default=dt.date.today().isoformat()); x.set_defaults(f=cmd_pendentes)
    x = s.add_parser('gravar'); x.add_argument('--id', required=True); x.add_argument('--email-id', required=True); x.add_argument('--loja', required=True); x.add_argument('--itens', default=''); x.add_argument('--categoria'); x.set_defaults(f=cmd_gravar)
    x = s.add_parser('sem-email'); x.add_argument('--id', required=True); x.add_argument('--nota'); x.set_defaults(f=cmd_sem_email)
    x = s.add_parser('status'); x.set_defaults(f=cmd_status)
    a = p.parse_args(); a.f(a)
