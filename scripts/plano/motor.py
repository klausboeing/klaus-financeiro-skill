"""Motor compartilhado do plano de recuperação: junta cartões + banco sem dupla contagem
e mapeia tudo nas categorias do plano. Somente leitura (finance.db aberto em mode=ro).

Reaproveita:
 - cards/prep.py  (classificação dos cartões, dedup de pagamentos/linhas repetidas, parcelas)
 - plano/banco.py (cópia funcional de bank/analise.py: exclui pagamento de fatura e
                   transferências entre contas próprias, aplicações, crédito habitacional)
"""
import datetime as _dt_mod
import os, sys, re, collections
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
CODE_DIR = os.path.dirname(os.path.abspath(__file__))
HERE = caminhos.PLANO   # JSONs de estado do plano (dados)
os.makedirs(HERE, exist_ok=True)
ROOT = caminhos.ANALISE
DB = caminhos.DB

ESPOSA_DOC = perfil.doc_mascarado('conjuge')   # cônjuge: Pix mensal = mesada da casa (config/perfil.json)
GAS_DOC = perfil.doc_mascarado('fornecedor_gas')  # fornecedor de gás, pago por Pix mensal -> Água, luz e gás
# 31/10/2026: Faxineira saiu do plano (não pagam mais); Pix para outra pessoa cai em 'Pix para outras pessoas'

# Categorias do plano ---------------------------------------------------------
CHAVE_CONTAS_FIXAS = perfil.chave_contas_fixas()
FIXAS = ['Financiamento da casa', 'Água, luz e gás', 'Esposa (mesada da casa)',
         CHAVE_CONTAS_FIXAS]
CARTAO_COMPROMETIDO = ['Parcelas antigas (cartão)', 'Assinaturas e serviços fixos (cartão)']
# 31/10/2026 (usuário, 22h): 'Assinaturas' (apps e IA) saiu do dia a dia e virou linha própria dos fixos do mês;
# 'Pix para outras pessoas', 'Outros' e 'Compras online' viraram uma categoria só, 'Diversos' (teto único).
# 31/10/2026 (usuário, 22h50): 'Casa, roupas e beleza' dividida em 'Casa e manutenção' (limpeza, jardinagem, consertos, obra)
# e 'Roupas e beleza' (roupas, lojas, salão). O nome antigo continua aceito no overrides.json e vira 'Casa e manutenção'.
CASA = 'Casa e manutenção'; ROUPAS = 'Roupas e beleza'
LEGADO_CASA = {'Casa, roupas e beleza': CASA}
FLEXIVEIS = ['Supermercado e padaria', 'Restaurantes e delivery', 'Saúde e farmácia', 'Carro e transporte',
             CASA, ROUPAS, 'Diversos']
ASSINATURAS_DIGITAIS = ['Assinaturas']   # linha 'Assinaturas (apps e IA)' nos fixos do mês (previsto = assinaturas.json)
DIVERSOS = 'Diversos'
LEGADO_DIVERSOS = ['Pix para outras pessoas', 'Outros (serviços, pet, educação, impostos)', 'Compras online']  # nomes antigos, viram Diversos no fim
RUINS = ['Juros, multas e IOF']
PONTUAIS = ['Pagamentos grandes pontuais']
TODAS = FIXAS + CARTAO_COMPROMETIDO + ASSINATURAS_DIGITAIS + FLEXIVEIS + LEGADO_DIVERSOS + RUINS + PONTUAIS

BANK_MAP = {
 'Moradia: financiamento habitacional': 'Financiamento da casa',
 'Água': 'Água, luz e gás', 'Energia': 'Água, luz e gás', 'Gás': 'Água, luz e gás',
 'Carro (proteção mensal)': CHAVE_CONTAS_FIXAS,
 'Telefonia e internet': CHAVE_CONTAS_FIXAS,
 'Supermercado e padaria': 'Supermercado e padaria',
 'Restaurantes e delivery': 'Restaurantes e delivery',
 'Compras online (marketplaces)': 'Compras online',
 'Pix via Mercado Pago (QR, lojista não identificado)': 'Compras online',
 'Cartão de débito (sem detalhe de estabelecimento)': 'Cartão de débito (sem detalhe)',
 'Casa, obra e manutenção': 'Casa e manutenção',
 'Saúde e farmácia': 'Saúde e farmácia',
 'Carro (combustível e manutenção)': 'Carro (combustível e manutenção)',
 'Transporte (Uber, pedágio, estacionamento)': 'Transporte (Uber, pedágio)',
 'Vestuário, beleza e infantil': 'Vestuário, lojas e beleza',
 'Pagamentos grandes pontuais (a identificar)': 'Pagamentos grandes pontuais',
}
CARD_MAP = {
 'Supermercado e padaria': 'Supermercado e padaria', 'Restaurantes e delivery': 'Restaurantes e delivery',
 'Compras online (marketplaces)': 'Compras online', 'Casa e manutenção': 'Casa e manutenção',
 'Saúde e farmácia': 'Saúde e farmácia', 'Carro (combustível e manutenção)': 'Carro (combustível e manutenção)',
 'Transporte (Uber, pedágio, estacionamento)': 'Transporte (Uber, pedágio)',
 'Vestuário, beleza e infantil': 'Vestuário, lojas e beleza', 'Lojas e variedades': 'Vestuário, lojas e beleza',
 'Assinaturas digitais e software': 'Assinaturas e serviços fixos (cartão)',
 'Telefonia e internet': 'Assinaturas e serviços fixos (cartão)',
}
SUB_MERCHANTS = {'ChatGPT (via Google Play)', 'ChatGPT (OpenAI direto)', 'Contabilixco (contador)', 'TIM', 'Amazon Prime',
                 'Google One', 'Google Google', 'Oracle*Oracle Bra', 'Fluke', 'Fluke* Fluke', 'Anuidade', 'Github Inc'}
# Reorganização de 31/10/2026 (aprovada pelo usuário): 11 -> 9 categorias flexíveis ------------------
MERGE = {
 'Carro (combustível e manutenção)': 'Carro e transporte', 'Transporte (Uber, pedágio)': 'Carro e transporte',
 'Vestuário, lojas e beleza': 'Roupas e beleza',
 'Cartão de débito (sem detalhe)': 'Outros (serviços, pet, educação, impostos)',
}
# serviços fixos que continuam no comprometido do cartão (não são app/IA/streaming)
FIXED_SUB_MERCHANTS = {'Contabilixco (contador)', 'TIM', 'Anuidade'}
# assinaturas digitais (IA, apps, streaming, nuvem) -> categoria flexível 'Assinaturas' (teto próprio)
DIGITAL_SUB_RX = (r'CHATGPT|OPENAI|GROK|\bXAI\b|RUNWAY|SIMPLE PREMIUM|SUNO|GOOGLE ONE|G1AI|DL\*GOOGLE|GITHUB|AMAZON PRIME|PRIMEV|PRIME VIDEO|PRIME CANAIS|'
                  r'NETFLIX|SPOTIFY|YOUTUB|DISNEY|HBO|DAVINCI|FLUKE|ORACLE|HOSTINGER|CANVA|ADOBE|NOTION|CURSOR|ANTHROPIC|CLAUDE|MIDJOURNEY|ELEVENLABS')
IFOOD_FARMACIA_RX = perfil.juntar_rx(r'MEDICA|DIMED|FARMA|DROG|RAIA|LATINO AMERICA', 'farmacias_regex')  # pedido de farmácia via iFood fica em Saúde
BEG_RX = r'BEG SUPERMERCADO'


def plano_cat(cat, recebedor='', descricao='', origem='cartao'):
    """Ajustes finais de categoria do plano (merge + reclassificações)."""
    d = str(descricao).upper(); rec = str(recebedor)
    if cat in ('Parcelas antigas (cartão)', 'Juros, multas e IOF') or cat in FIXAS: return cat
    if origem == 'cartao':
        if cat == 'Assinaturas e serviços fixos (cartão)':
            return cat if rec in FIXED_SUB_MERCHANTS or 'ANUIDADE' in d else 'Assinaturas'
        if re.search(DIGITAL_SUB_RX, d) and rec not in FIXED_SUB_MERCHANTS and not re.search(r'AMAZON MARKETPLACE', d):
            return 'Assinaturas'
    if re.search(BEG_RX, d) or rec.upper().startswith('BEG SUPERMERCADO'): return 'Supermercado e padaria'
    if re.search(r'IFOOD|^IFD\*', d) or rec.lower() == 'ifood':
        return 'Saúde e farmácia' if re.search(IFOOD_FARMACIA_RX, d) else 'Restaurantes e delivery'
    return MERGE.get(cat, cat)


JUROS_RX = r'JUROS|MULTA|ATRASO|MORA|ENCARGO|ROTATIVO|IOF'
JUROS_ALERTA_RX = r'JUROS|MULTA|ATRASO|MORA|ENCARGO|ROTATIVO|CHEQUE ESPECIAL|LIMITE'


def _addm(ym, k):
    y, m = map(int, ym.split('-')); m += k; y += (m - 1) // 12; m = (m - 1) % 12 + 1
    return f'{y:04d}-{m:02d}'


# JIM.COM = InfinitePay (maquininha), não é juros nem tarifa (usuário, 31/10/2026). A loja vem depois do asterisco
# (JIM.COM*LOJA) ou depois do código (JIM.COM 68997023 LOJA). Classifica pelo MCC do comerciante quando ele é claro;
# se não der para identificar, vai para Diversos. Parcela n>=2 continua em Parcelas antigas (cartão).
INFINITEPAY_RX = r'^JIM\.?COM'
JIM_MCC = {780: 'Casa e manutenção',      # jardinagem e paisagismo
           7523: 'Carro e transporte'}        # estacionamento


def jim_loja(desc):
    d = str(desc).strip()
    if '*' in d: loja = d.split('*', 1)[1]
    else: loja = re.sub(r'^JIM\.?COM\s*\d*\s*', '', d, flags=re.I)
    return (loja.strip().title() or 'Loja não identificada') + ' (InfinitePay)'


def gastos_cartao(desde, ate, mes_corrente=None):
    """Linhas de cartão (data de lançamento) já classificadas no plano.
    Retorna lista de dicts com: data, mes, origem, descricao, recebedor, cat_plano, valor, parcela_nova, juros_alerta."""
    sys.path.insert(0, caminhos.CARDS_CODE)
    import prep  # carrega o banco (somente leitura) na importação
    rows = prep.build()
    out = []; seen = set()
    for r in rows:
        if r['future_pending']: continue
        if r['card'].startswith('Caixa') and r['amount'] < 0 and re.search(r'MULTA|ATRASO|MORA DIA', r['desc'].upper()):
            continue  # conciliação: não entra no total da fatura (mesma regra de analise_cartoes.py)
        d = r['desc'].upper(); N = r['inst_N']; n = r['inst_n']
        parcelado = bool(N and N > 1)
        antiga = parcelado and n and n >= 2
        # parcelas antigas contam no mês da fatura (= valor já comprometido); o resto pela data da compra
        if antiga:
            if not (desde[:7] <= r['bill_month'] <= ate[:7]): continue
        elif not (desde <= r['date'] <= ate): continue
        if parcelado:
            # Mercado Pago às vezes lista várias parcelas do mesmo plano na mesma fatura: conta uma só
            k = (r['card'], prep.norm(r['desc']), r['purchase_date'], round(r['amount'], 2), N, r['bill_month'])
            if k in seen: continue
            seen.add(k)
        nova = False
        jim = bool(re.search(INFINITEPAY_RX, d))
        if jim and not antiga:
            nova = bool(parcelado)
            cat = JIM_MCC.get(r.get('mcc')) or ('Diversos' if r['categoria'] in ('Tarifas, juros e IOF', 'Assinaturas digitais e software') else CARD_MAP.get(r['categoria'], 'Diversos'))
        elif r['categoria'] == 'Tarifas, juros e IOF':
            cat = 'Assinaturas e serviços fixos (cartão)' if 'ANUIDADE' in d else 'Juros, multas e IOF'
        elif parcelado and n and n >= 2:
            cat = 'Parcelas antigas (cartão)'
        elif parcelado:  # parcela 1 = compra parcelada nova
            nova = True
            cat = CARD_MAP.get(r['categoria'], 'Outros (serviços, pet, educação, impostos)')
        elif r['merchant'] in SUB_MERCHANTS or (r['merchant'] == 'Amazon' and 'PRIME' in d):
            cat = 'Assinaturas e serviços fixos (cartão)'
        else:
            cat = CARD_MAP.get(r['categoria'], 'Outros (serviços, pet, educação, impostos)')
        out.append(dict(id=r['id'], data=r['date'], mes=r['bill_month'] if antiga else r['date'][:7], origem='Cartão ' + r['card'].split(' (')[0], descricao=r['desc'],
                        recebedor=jim_loja(r['desc']) if jim else r['merchant'], cat_plano=plano_cat(cat, r['merchant'], r['desc'], 'cartao'), valor=round(r['amount'], 2), parcela_nova=nova,
                        parcela=f"{n}/{N}" if parcelado else '', status=r['status'],
                        juros_alerta=bool(cat == 'Juros, multas e IOF' and re.search(JUROS_ALERTA_RX, d))))
    return out


def gastos_banco(desde, ate, carregado=None):
    sys.path.insert(0, CODE_DIR)
    import banco
    # começa 7 dias antes para o casamento de fatura/transferência própria enxergar os vizinhos
    import datetime as dt
    d0 = (dt.date.fromisoformat(desde) - dt.timedelta(days=7)).isoformat()
    T = banco.classificar(d0, carregado)
    out = []; renda = []
    if T is None or len(T) == 0: return out, renda, T
    Tfull = T
    T = T[(T.data >= desde) & (T.data <= ate)]
    for r in T.itertuples():
        if r.tipo == 'Gasto' or r.tipo == 'Estorno/devolução':
            v = -r.valor
            if r.tipo == 'Estorno/devolução':
                cat = 'Compras online' if re.search('SHPP|AMAZON|AIBR', str(r.recebedor)) else 'Outros (serviços, pet, educação, impostos)'
            elif r.categoria in ('Pix para pessoas', 'Boleto para pessoa física', 'TED para pessoas'):
                if r.doc == ESPOSA_DOC: cat = 'Esposa (mesada da casa)'
                elif r.doc == GAS_DOC: cat = 'Água, luz e gás'
                else: cat = 'Pix para outras pessoas'
            elif r.categoria == 'Tarifas, juros e IOF':
                cat = 'Juros, multas e IOF' if re.search(JUROS_RX, str(r.descricao).upper()) else CHAVE_CONTAS_FIXAS
            else:
                cat = BANK_MAP.get(r.categoria, 'Outros (serviços, pet, educação, impostos)')
            rec = r.recebedor
            if cat == 'Esposa (mesada da casa)': rec = 'Esposa'
            if cat == 'Água, luz e gás' and r.doc == GAS_DOC: rec = 'Gás (Pix)'
            out.append(dict(id=r.id, data=r.data, mes=r.mes, origem='Banco ' + r.canal, descricao=r.descricao, recebedor=rec,
                            cat_plano=plano_cat(cat, rec, r.descricao, 'banco'), valor=round(v, 2), parcela_nova=False, parcela='', status='',
                            juros_alerta=bool(cat == 'Juros, multas e IOF' and re.search(JUROS_ALERTA_RX, str(r.descricao).upper()))))
        elif r.tipo == 'Renda':
            renda.append(dict(data=r.data, mes=r.mes, categoria=r.categoria, valor=r.valor, descricao=r.descricao))
    return out, renda, Tfull


def pagamentos_fatura(T):
    """Pagamentos de fatura vistos do lado do banco: [(cartao_curto, data, valor)]."""
    if T is None or len(T) == 0: return []
    P = T[T.tipo == 'Pagamento de fatura de cartão (excluído)']
    return [(str(r.recebedor).replace('Fatura ', ''), r.data, -r.valor) for r in P.itertuples()]


# Ajustes manuais e cruzamento com recibos do iFood ----------------------------------------------
OVERRIDES = os.path.join(HERE, 'overrides.json')        # {"itens": [{"id", "data", "descricao", "valor", "cat_plano", "recebedor"?, "nota"}]}
IFOOD_CACHE = os.path.join(HERE, 'ifood_matches.json')  # gerado por ifood_match.py (ver IFOOD_MATCH.md)


def chave_fallback(data, descricao, valor):
    return f"{str(data)[:10]}|{re.sub(r'\s+', ' ', str(descricao).strip().upper())}|{abs(float(valor)):.2f}"


def _carrega_ajustes():
    """Retorna (por_id, por_chave) juntando ifood_matches.json (prioridade menor) e overrides.json (prioridade maior)."""
    import json, datetime as dt
    por_id, por_chave = {}, []
    fontes = []
    try: fontes.append(('ifood', json.load(open(IFOOD_CACHE)).get('itens', [])))
    except Exception: pass
    try: fontes.append(('manual', json.load(open(OVERRIDES)).get('itens', [])))
    except Exception: pass
    for fonte, itens in fontes:
        for it in itens:
            if it.get('cat_plano') in LEGADO_CASA: it = dict(it, cat_plano=LEGADO_CASA[it['cat_plano']])
            if not it.get('cat_plano') or it['cat_plano'] not in TODAS: continue
            aj = dict(cat_plano=it['cat_plano'], recebedor=it.get('recebedor'), fonte=fonte)
            if it.get('id'): por_id[it['id']] = aj
            if it.get('data') and it.get('descricao') is not None and it.get('valor') is not None:
                por_chave.append((dt.date.fromisoformat(it['data'][:10]), re.sub(r'\s+', ' ', it['descricao'].strip().upper()), round(abs(float(it['valor'])), 2), aj))
    return por_id, por_chave


def aplicar_ajustes(linhas):
    """Override por transaction_id; se o id mudou (PENDING -> POSTED), casa por descrição + valor exato e data ±3 dias."""
    import datetime as dt
    por_id, por_chave = _carrega_ajustes()
    if not por_id and not por_chave: return linhas
    for x in linhas:
        aj = por_id.get(x.get('id'))
        if aj is None:
            d0 = dt.date.fromisoformat(x['data'][:10]); desc = re.sub(r'\s+', ' ', str(x['descricao']).strip().upper()); v = round(abs(x['valor']), 2)
            cands = [(abs((d - d0).days), a) for d, ds, vv, a in por_chave if ds == desc and abs(vv - v) < 0.005 and abs((d - d0).days) <= 3]
            if cands: aj = sorted(cands, key=lambda t: (t[0], t[1]['fonte'] != 'manual'))[0][1]
        if aj is None or x['cat_plano'] == 'Parcelas antigas (cartão)': continue
        x['cat_plano'] = aj['cat_plano']; x['ajuste'] = aj['fonte']
        if aj.get('recebedor'): x['recebedor'] = aj['recebedor']
    return linhas


# Nu Empresas (extratos semanais por e-mail, salvos em ../nubank/extratos/*.csv) --------------------
NU_DIR = os.path.join(ROOT, 'nubank', 'extratos')
NU_PROPRIAS_RX = perfil.rx_proprias_pj()                       # transferência entre contas próprias: não é gasto
NU_FATURA_RX = r'MERCADO PAGO INSTITUICAO DE PAGAMENTO'          # pagamento de fatura do cartão Mercado Pago (compras já contam no cartão)
NU_REGRAS = perfil.regras_conta_pj(CHAVE_CONTAS_FIXAS)


# Impostos da empresa pagos pela Nu Empresas (usuário, 12/12/2026): EXCEÇÃO, fora do dia a dia.
# Não entram em nenhuma categoria, no mês do dia a dia, na semana nem no gasto_total do plano.
# Regra por descrição (vale para impostos futuros também) + lista explícita de Identificadores em
# impostos_empresa_excecoes.json. Os itens ficam guardados e são mostrados à parte (motor.impostos_empresa).
NU_IMPOSTO_EMPRESA_RX = (r'\bDAS\b|SIMPLES NACIONAL|\bDARF\b|RECEITA FED|RECEITA FEDERAL|\bGPS\b|\bINSS\b|\bFGTS\b|\bGRU\b|'
                        r'\bTRIBUT|IMPOSTO|MINISTERIO DA FAZENDA')
IMPOSTOS_EMPRESA_JSON = os.path.join(HERE, 'impostos_empresa_excecoes.json')
_IMPOSTOS_EMPRESA = {}   # id -> linha, preenchido por gastos_nubank


def _excecoes_imposto_ids():
    import json
    try: return set(json.load(open(IMPOSTOS_EMPRESA_JSON)).get('ids', []))
    except Exception: return set()


def imposto_empresa_nu(desc, idt=None):
    """True se a saída da Nu Empresas é imposto da empresa (DAS, DARF, GPS, tributos...)."""
    if idt and idt in _excecoes_imposto_ids(): return True
    return bool(re.search(NU_IMPOSTO_EMPRESA_RX, str(desc or '').upper()))


def impostos_empresa(desde, ate):
    """Impostos da empresa (Nu Empresas) no período, fora do dia a dia. Lê direto os CSVs, sem duplicar pelo Identificador."""
    import csv, glob, datetime as dt
    vistos, out = set(), []
    for f in sorted(glob.glob(os.path.join(NU_DIR, '*.csv'))):
        for r in csv.DictReader(open(f, encoding='utf-8-sig')):
            idt = r.get('Identificador')
            if not idt or idt in vistos: continue
            vistos.add(idt)
            d = dt.datetime.strptime(r['Data'], '%d/%m/%Y').date().isoformat(); v = float(r['Valor'])
            if v >= 0 or not (desde <= d <= ate): continue
            desc = r.get('Descrição') or r.get('Descricao') or ''
            if not imposto_empresa_nu(desc, idt): continue
            m = re.search(r'boleto efetuado\s*-\s*(.+)$', desc, re.I)
            fav = (m.group(1) if m else desc).strip().upper()
            tipo = 'DAS (Simples Nacional)' if re.search(r'\bDAS\b|SIMPLES NACIONAL', fav) else 'DARF' if 'DARF' in fav else fav.title()
            out.append(dict(id=idt, data=d, mes=d[:7], origem='Banco Nu Empresas', descricao=desc[:80], recebedor=tipo,
                            valor=round(-v, 2), excecao='impostos da empresa'))
    return sorted(out, key=lambda x: (x['data'], -x['valor']))


def gastos_nubank(desde, ate):
    """Saídas da conta Nu Empresas que são gasto da casa. Lê os CSVs dos extratos (Data,Valor,Identificador,Descrição),
    sem duplicar pelo Identificador. Pagamento de fatura do Mercado Pago e transferência para conta própria ficam fora."""
    import csv, glob, datetime as dt
    vistos, out = set(), []
    for f in sorted(glob.glob(os.path.join(NU_DIR, '*.csv'))):
        for r in csv.DictReader(open(f, encoding='utf-8-sig')):
            idt = r.get('Identificador'); 
            if not idt or idt in vistos: continue
            vistos.add(idt)
            d = dt.datetime.strptime(r['Data'], '%d/%m/%Y').date().isoformat(); v = float(r['Valor'])
            if v >= 0 or not (desde <= d <= ate): continue
            desc = r.get('Descrição') or r.get('Descricao') or ''
            fav = re.sub(r'^Transfer[êe]ncia enviada pelo Pix - ', '', desc).split(' - ')[0].strip()
            up = desc.upper()
            if re.search(NU_PROPRIAS_RX, up) or re.search(NU_FATURA_RX, up): continue
            if imposto_empresa_nu(desc): continue   # 12/12/2026: impostos da empresa (DAS/DARF...) são exceção, fora do dia a dia
            cat, rec = None, fav.title()
            for rx, c, lab in NU_REGRAS:
                if re.search(rx, up): cat, rec = c, lab; break
            if cat is None:
                pessoa = re.search(r'•••\.\d{3}\.\d{3}-••', desc) is not None   # CPF mascarado = pessoa física
                cat = 'Pix para outras pessoas' if pessoa else 'Outros (serviços, pet, educação, impostos)'
            out.append(dict(id=idt, data=d, mes=d[:7], origem='Banco Nu Empresas Pix', descricao=desc[:80], recebedor=rec,
                            cat_plano=cat, valor=round(-v, 2), parcela_nova=False, parcela='', status='', juros_alerta=False))
    return out


# Reclassificação final (31/10/2026, aprovada pelo usuário) -------------------------------------------
# Itens com categoria clara saem de Diversos (e do antigo Outros/Pix/Compras online) para a categoria certa.
# Texto testado: descrição (cartão) ou recebedor + descrição (banco). Ajuste manual do overrides.json tem prioridade.
RECLASS = [  # (regex, destino, categorias de origem)
    (r'\bAUTO ?POSTO\b|\bPOSTO\b|COMBUST', 'Carro e transporte', LEGADO_DIVERSOS + [DIVERSOS]),
    (r'CABEL|SAL[AÃ]O\b|BARBEAR|BARBEARIA|ESTETICA|MANICURE', 'Roupas e beleza', LEGADO_DIVERSOS + [DIVERSOS, 'Casa e manutenção']),
    (r'GELAT|SORVET', 'Restaurantes e delivery', LEGADO_DIVERSOS + [DIVERSOS, 'Casa e manutenção', 'Roupas e beleza']),
    # divisão de 31/10/2026 (22h50): lojas citadas pelo usuário
    (r'ALGOD[AÃ]O DOCE|NA[CÇ][OÕ]ES SHOPPING|CABELOS E FORMAS', 'Roupas e beleza', ['Casa e manutenção']),
    (perfil.juntar_rx(r'MATERIAL DE CONSTR|MADEIRAS|CIMENTO|TIJOLO', 'casa_manutencao_regex'), 'Casa e manutenção', ['Roupas e beleza']),
    (perfil.juntar_rx(r'FARMA|FARM\b|DROGA|DROGARIA|\bRAIA\b|IHERB', 'farmacias_regex'), 'Saúde e farmácia', LEGADO_DIVERSOS + [DIVERSOS]),
]
# compras únicas que pareciam assinatura (assinaturas.json, 'avulsas'): vão para Diversos
AVULSA_RX = r'DL\*GOOGLE GROK|GOOGLE GROK'


def reclass_final(linhas):
    for x in linhas:
        cat = x['cat_plano']
        txt = str(x.get('descricao') or '').upper()
        if not str(x.get('origem', '')).startswith('Cartão'): txt = str(x.get('recebedor') or '').upper() + ' | ' + txt
        if x.get('ajuste') != 'manual':
            for rx, dest, origens in RECLASS:
                if cat in origens and re.search(rx, txt):
                    x['cat_plano'] = cat = dest; x['reclass'] = 'regra'; break
            if cat == 'Assinaturas' and re.search(AVULSA_RX, txt):
                x['cat_plano'] = cat = DIVERSOS; x['reclass'] = 'avulsa'
        if cat in LEGADO_DIVERSOS: x['cat_plano'] = DIVERSOS
    # recargas de crédito da API xAI (valores pequenos sem a cobrança do X Premium no mesmo dia) são avulsas
    dias_premium = {x['data'] for x in linhas if x['cat_plano'] == 'Assinaturas' and 'GROK XAI' in str(x.get('descricao') or '').upper() and x['valor'] >= 50}
    for x in linhas:
        if x['cat_plano'] == 'Assinaturas' and 'GROK XAI' in str(x.get('descricao') or '').upper() and x['valor'] < 10 and x['data'] not in dias_premium and x.get('ajuste') != 'manual':
            x['cat_plano'] = DIVERSOS; x['reclass'] = 'avulsa'
    return linhas


def gastos(desde, ate, extras=False):
    c = reclass_final(aplicar_ajustes(gastos_cartao(desde, ate)))
    b, renda, T = gastos_banco(desde, ate)
    b = reclass_final(aplicar_ajustes(b + gastos_nubank(desde, ate)))
    if extras: return c + b, renda, dict(pagamentos_fatura=pagamentos_fatura(T))
    return c + b, renda


# ---- plano oficial (31/10/2026: cenário Agressivo) e transição dos tetos ----
def tetos_flex_mes(metas, ym):
    """Tetos flexíveis do mês ym (AAAA-MM): o Agressivo vale a partir de novembro/26; antes, o plano anterior."""
    po = metas.get('plano_oficial') or {}
    if po and ym < po.get('mes_vigente_desde', '0000-00'): return dict(po['anterior']['tetos_flexiveis'])
    return dict(metas['tetos_flexiveis'])

def tetos_flex_semana(metas, seg, dias_mes_ref=None):
    """Teto da semana por categoria para a semana que começa na segunda `seg` (date).
    A partir de 02/11/2026: R$ 1.000 por semana, rateado pelos tetos do mês. Antes: teto antigo x 7/dias do mês."""
    import calendar as _cal
    po = metas.get('plano_oficial') or {}
    if po and seg.isoformat() >= po.get('semana_vigente_desde', '0000-00-00'):
        t = metas['tetos_flexiveis']; f = po['teto_semanal'] / sum(t.values())
        return {k: v * f for k, v in t.items()}
    t = po['anterior']['tetos_flexiveis'] if po else metas['tetos_flexiveis']
    dim = dias_mes_ref or _cal.monthrange(seg.year, seg.month)[1]
    return {k: v * 7 / dim for k, v in t.items()}

def semana_do_card(ref):
    """Segunda-feira REAL da semana (segunda a domingo) de `ref`.
    02/12/2026: corrigido. Antes, se a semana de `ref` começava no mês anterior o card pulava para a semana seguinte
    (ref 02/12 -> 07/12 a 13/12, com a semana em andamento tratada como fechada). Agora devolve a segunda real (30/11);
    os cards recortam a semana ao mês (só 01/12 a 06/12 contam em dezembro, teto proporcional aos dias do mês)."""
    return ref - _dt_mod.timedelta(days=ref.weekday())

def regime_semana(metas, seg):
    po = metas.get('plano_oficial') or {}
    return 'novo' if po and seg.isoformat() >= po.get('semana_vigente_desde', '0000-00-00') else 'antigo'

def tetos_fix_mes(metas, ym):
    """Tetos fixos do mês: antes do Agressivo (outubro) a cesta Caixa ainda está nas contas fixas (400)."""
    po = metas.get('plano_oficial') or {}
    if po and ym < po.get('mes_vigente_desde', '0000-00') and po.get('anterior', {}).get('tetos_fixos'): return dict(po['anterior']['tetos_fixos'])
    return dict(metas['tetos_fixos'])
