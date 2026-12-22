"""Lê config/perfil.json (ou FINANCEIRO_PERFIL) e resolve contas e cartões pelos dados da Pluggy.

Nenhum identificador real fica no código: contas são reconhecidas por nome, subtipo e final do número,
e os IDs internos da Pluggy são descobertos no finance.db em tempo de execução.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import caminhos

_CACHE = {}


def carregar():
    if 'p' in _CACHE: return _CACHE['p']
    cands = [os.environ.get('FINANCEIRO_PERFIL'), os.path.join(caminhos.CONFIG, 'perfil.json'),
             os.path.join(caminhos.PLANO, 'perfil.json')]
    p = {}
    for c in cands:
        if c and os.path.exists(c):
            p = json.load(open(c, encoding='utf-8')); break
    _CACHE['p'] = p
    return p


def get(caminho, padrao=None):
    o = carregar()
    for k in caminho.split('.'):
        if not isinstance(o, dict) or k not in o: return padrao
        o = o[k]
    return o


def nome(chave, padrao):
    return get('nomes.' + chave, padrao) or padrao


def _norm_doc(d):
    return re.sub(r'\D', '', str(d or ''))


def doc_mascarado(chave):
    """Documento no formato que o banco.py grava: 'CPF ***.XXX.XXX-**'. Aceita só o fragmento mascarado."""
    v = str(get('documentos_mascarados.' + chave, '') or '').strip()
    if not v or v.upper().startswith('CPF_'): return None
    m = re.search(r'(\d{3})\.(\d{3})', v)
    return f'CPF ***.{m.group(1)}.{m.group(2)}-**' if m else v


def cpf_titular():
    """CPF do titular, lido SOMENTE da variável de ambiente FINANCEIRO_CPF_TITULAR (opcional).
    Serve para reconhecer transferências para conta própria. Nunca é impresso."""
    return _norm_doc(os.environ.get('FINANCEIRO_CPF_TITULAR', ''))


def rx_titular():
    return get('titular.nomes_regex', '') or r'(?!x)x'


def rx_proprias_pj():
    return get('conta_pj.transferencias_proprias_regex', '') or r'(?!x)x'


def _casa(regra, nome_conta, subtipo, tipo, numero):
    if regra.get('tipo') and regra['tipo'] != tipo: return False
    if regra.get('subtipo') and regra['subtipo'] != subtipo: return False
    if regra.get('nome_contem') and regra['nome_contem'].upper() not in str(nome_conta or '').upper(): return False
    if regra.get('numero_termina_em') and not str(numero or '').replace(' ', '').endswith(str(regra['numero_termina_em'])): return False
    return True


def contas_banco(conn):
    """Lista de contas bancárias: dict(id, nome, subtipo, numero, item, regra)."""
    regras = get('contas', []) or []
    out = []
    for aid, nm, tp, sub, num, item in conn.execute("select account_id, account_name, type, subtype, number, item_id from accounts"):
        if tp != 'BANK': continue
        regra = next((r for r in regras if _casa(r, nm, sub, tp, num)), None)
        if regra is None:
            regra = dict(apelido=nm, grupo='dia_a_dia')
        out.append(dict(id=aid, nome=nm, subtipo=sub, numero=num, item=item, regra=regra,
                        apelido=regra.get('apelido') or nm, grupo=regra.get('grupo', 'dia_a_dia')))
    return out


def cartoes(conn):
    """dict account_id -> regra do cartão (apelido, ciclo, parado). Cartões sem regra usam o nome da Pluggy."""
    regras = get('cartoes', []) or []
    out = {}
    for aid, nm, tp, sub, num in conn.execute("select account_id, account_name, type, subtype, number from accounts"):
        if tp != 'CREDIT': continue
        regra = next((r for r in regras if _casa(r, nm, sub, tp, num)), None) or {}
        out[aid] = dict(apelido=regra.get('apelido') or nm, ciclo=regra.get('ciclo', 'padrao'),
                        parado=bool(regra.get('parado')), nome=nm, numero=num)
    return out


def ids_cartao_principal(conn):
    return [a for a, r in cartoes(conn).items() if r.get('ciclo') == 'principal'] or \
           [a for a, r in cartoes(conn).items() if str(r['apelido']).lower().startswith(('caixa', 'principal'))]


def id_conta_corrente_principal(conn):
    for c in contas_banco(conn):
        if c['regra'].get('principal'): return c['id']
    for c in contas_banco(conn):
        if c['subtipo'] == 'CHECKING_ACCOUNT' and c['grupo'] == 'dia_a_dia': return c['id']
    return None


def chave_contas_fixas(metas=None):
    """Chave de 'Contas fixas' usada em metas.json, sem chumbar nome de fornecedor no código."""
    c = get('regras_categorizacao.chave_contas_fixas', '')
    if c:
        return c
    if metas is None:
        mp = caminhos.plano('metas.json')
        if os.path.exists(mp):
            try:
                metas = json.load(open(mp, encoding='utf-8'))
            except Exception:
                metas = {}
    if isinstance(metas, dict):
        for k in (metas.get('tetos_fixos') or {}).keys():
            if str(k).startswith('Contas fixas'):
                return k
    return 'Contas fixas (internet, telefone, carro, tarifas)'


def rotulo(chave, padrao):
    return get('regras_categorizacao.' + chave, padrao) or padrao


def juntar_rx(base_rx, chave_perfil):
    """Mescla uma regex genérica com padrões regionais/pessoais de config/perfil.json."""
    extra = str(get('regras_categorizacao.' + chave_perfil, '') or '').strip().strip('|')
    if not extra:
        return base_rx
    return f'{base_rx}|{extra}' if base_rx else extra


def regras_conta_pj(chave_fixas=None):
    """Regras (regex, categoria, rótulo) para saídas da conta PJ."""
    cf = chave_fixas or chave_contas_fixas()
    out = []
    for item in (get('regras_categorizacao.regras_conta_pj', []) or []):
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            rx, cat, rot = item[0], item[1], item[2]
            if cat == 'CONTAS_FIXAS':
                cat = cf
            out.append((rx, cat, rot))
    out.extend([
        (r'AGUAS E SANEAMENTO', 'Água, luz e gás', 'Água'),
        (r'STRIPE', 'Diversos', 'Stripe (avulso)'),
    ])
    return out


def nomes_curtos_fixos():
    """Lista (regex, nome curto) para exibir nos cards de fixos."""
    out = []
    for item in (get('regras_categorizacao.nomes_curtos_fixos', []) or []):
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            out.append((item[0], item[1]))
    out.extend([
        (r'AGUAS E SANEAMENTO', 'Água'),
        (r'ENERGIA ELETRICA|COMPANHIA DE ENERGIA', 'Energia'),
        (r'G[ÁA]S \(PIX\)|\bGAS LTDA', 'Gás'),
        (r'PRESTACAO HAB|PRESTAÇÃO HABITACIONAL', 'Financiamento'),
        (r'CESTA', 'tarifa conta'),
        (r'TIM S A|^TIM\b|TIM\*', 'TIM'),
        (r'CONTABILIX', 'contador'),
        (r'ANUIDADE', 'anuidade'),
        (r'MERCADO ?LIVRE|MERCADOPAGO|^MP\*', 'Mercado Livre'),
        (r'COBRANCA DE JUROS', 'juros cheque especial'),
        (r'IOF', 'IOF'),
    ])
    return out


def apelidos_lojas():
    """Dict de apelidos curtos de lojas para os cards."""
    d = get('regras_categorizacao.apelidos_lojas', {})
    return d if isinstance(d, dict) else {}


def padroes_lojas_cartao():
    """Lista (regex, nome limpo) de estabelecimentos regionais/pessoais para scripts/cards/prep.py."""
    out = []
    for item in (get('regras_categorizacao.padroes_lojas_cartao', []) or []):
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            out.append((item[0], item[1]))
    return out
