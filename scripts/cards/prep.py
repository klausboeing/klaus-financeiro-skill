import re,collections,datetime as dt
from load import load
c,acc,txs,bills,dbt=load()
LATEST=max(t['_run'] for t in txs.values())
BILLDUE={k:v['dueDate'][:10] for k,v in bills.items()}
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
import sqlite3 as _sq
_pc = _sq.connect(f'file:{caminhos.DB}?mode=ro', uri=True)
_REGRAS_CARTAO = perfil.cartoes(_pc); _pc.close()
CARD = {a: r['apelido'] for a, r in _REGRAS_CARTAO.items()}
CICLO = {a: r['ciclo'] for a, r in _REGRAS_CARTAO.items()}
class _CardPadrao(dict):
    def __missing__(self, k): return str((acc.get(k) or ('Cartão',))[0])
CARD = _CardPadrao(CARD)
PAYMENT=('PAGAMENTO RECEBIDO','PAGTO.BOLETO','PGTO.BOLETO','AUT. PGTO. BOLETO','PAGTO. POR DEB EM C/C','DEB AUT PARCIAL',
 'TOTAL DA FATURA ANTERIOR','PAGTO DEBITO AUTOMATICO','PAGAMENTO ON LINE','DÉBITO COMPULSÓRIO','DEBITO COMPULSORIO','SALDO CREDITO ROTATIVO')
NOISE=('AJUSTE CRED PARC S/ JUROS','AJUSTE CREDITO PARC. LOJISTA')
def addm(ym,k):
    y,m=map(int,ym.split('-')); m+=k; y+=(m-1)//12; m=(m-1)%12+1; return f'{y:04d}-{m:02d}'
def due_month(t):
    md=t.get('creditCardMetadata') or {}
    b=md.get('billId')
    if b in BILLDUE: return BILLDUE[b][:7]
    d=t['date'][:10]; y,m,day=int(d[:4]),int(d[5:7]),int(d[8:10]); ym=d[:7]
    ciclo=CICLO.get(t['accountId'], 'padrao')
    if ciclo == 'principal': return addm(ym,1) if day>=2 else ym
    if ciclo == 'mercado_pago': return addm(ym,1) if day>9 else ym
    if ciclo == 'bradesco': return addm(ym,2) if day>28 else addm(ym,1)
    return addm(ym,1)
def norm(d):
    d=d.upper().replace('?','')
    d=re.sub(r'\s{3,}.*$','',d.strip())
    d=re.sub(r'\bPARC\s*\d+/\d+','',d); d=re.sub(r'\b\d{1,2}/\d{1,2}\b','',d)
    d=re.sub(r'^\d+\.\d+\.\d+\s*','',d)
    d=re.sub(r'[^A-Z0-9* =]',' ',d); d=re.sub(r'\s+',' ',d).strip()
    d=re.sub(r'\s+\d{1,3}$','',d)
    return d
def merchant(d):
    n=norm(d)
    rules=[(r'UBER|^DL ?\*?UBER|^DL$','Uber'),(r'GOOGLE CHATGP|DL\*GOOGLE CHATGP','ChatGPT (via Google Play)'),(r'OPENAI','ChatGPT (OpenAI direto)'),
      (r'MERCADOLIVRE|^MP\*MERCADOLIVRE|^MERCADOPAGO\*2?PROD|^MP\*2?PRODUTOS|^MERCADOPAGO\*PRODUTOS','Mercado Livre / Mercado Pago (marketplace)'),
      (r'SHOPEE','Shopee'),(r'SHEIN','Shein'),(r'AMAZON AD FREE|PRIME VIDEO|AMAZONPRIME','Amazon Prime'),(r'AMAZON','Amazon'),
      *perfil.padroes_lojas_cartao(),(r'IFD\*|IFOOD','iFood'),
      (r'FORTEDOSAQUEC|MERCADOPAGO\*FORTE','Forte do Aquecedor (MP)'),(r'TIM\*|^TIM ','TIM'),(r'CONTABILIX','Contabilixco (contador)'),
      (r'ASAAS','Asaas'),
      (r'ANIMAL CENTER','Animal Center (pet)'),(r'MILIUM','Milium'),(r'HAVAN','Havan'),(r'VALE REDE DE POSTOS','Vale Rede de Postos'),
      (r'RAIA','Droga Raia'),(r'AIRBNB','Airbnb'),(r'BOTICARIO','O Boticário'),
      (r'PIX CRED PARCELADO','Pix parcelado no cartão (Inter)'),(r'EDZCLUBEFIT','EDZ Clube Fit'),(r'ANUIDADE','Anuidade'),(r'MAMIBRINQUEDOS','Mami Brinquedos (MP)')]
    for p,name in rules:
        if re.search(p,n): return name
    n=re.sub(r'^(MP|EC|HNA|DL|IG|PG|EBN|DM|B) ?\*\s*','',n)
    return n.title()[:40]
ONLINE=r'MERCADOLIVRE|MERCADOPAGO\*2?PROD|^MP\*2?PRODUTOS|^MP\*MERCADOLIVRE|SHOPEE|SHEIN|AMAZONMKTPLC|AMAZON\.COM|ALIEXPRESS|TEMU|MAMIBRINQUEDOS|^EC \*PRODUTOS|^EC \*FILIAL'
SUBS=r'CHATGPT|CHATGP|OPENAI|GOOGLE ONE|YOUTUB|NETFLIX|SPOTIFY|DEEZER|DISNEY|HBO|MAX\.COM|PRIME|FIGMA|GITHUB|AWS|ORACLE|HOSTINGER|CANVA|ADOBE|MICROSOFT|APPLE\.COM|ICLOUD|NOTION|CURSOR|ANTHROPIC|CLAUDE|DL\*GOOGLE|GOOGLE|FLUKE|DAVINCI|^DM$|MUSIC'
def classify(t):
    d=t['description'].upper(); n=norm(d); cat=t.get('category') or ''; mcc=(t.get('creditCardMetadata') or {}).get('payeeMCC')
    mcc=int(mcc) if mcc else None
    if re.search(r'IOF|JUROS|MULTA|ATRASO|MORA DIA|ANUIDADE|TARIFA|ENCARGO',d) or cat in('Interests charged','Tax on financial operations','Late payment and overdraft costs','Credit card fees'):
        return 'Tarifas, juros e IOF'
    if 'PIX CRED PARCELADO' in d: return 'Pix parcelado no cartão'
    if re.search(SUBS,n) or cat in('Digital services','Music streaming','Video streaming') and mcc!=7311: 
        if not re.search(r'JIMCOM',n): return 'Assinaturas digitais e software'
    if re.search(r'FORTEDOSAQUEC|MERCADOPAGO\*FORTE',n): return 'Casa e manutenção'
    if re.search(ONLINE,n): return 'Compras online (marketplaces)'
    if re.search(r'UBER|99APP|99 TAXI|PEDAGIO|VIACOSTEIRA|AUTOPISTA|METROPARK|ESTACION|PARK|ZONA AZUL',n) or cat in('Taxi and ride-hailing','Tolls and in vehicle payment','Parking','Transportation','Public transportation') : 
        if not re.search(r'PIZZA|STREET PARK',n): return 'Transporte (Uber, pedágio, estacionamento)'
    if cat=='Food delivery' or n.startswith('IFD') and cat not in('Pharmacy',) or 'DELIVERY' in n: return 'Restaurantes e delivery'
    if cat=='Pharmacy' or mcc in(5912,): return 'Saúde e farmácia'
    if cat in('Gas stations','Vehicle maintenance','Automotive','Vehicle insurance') or mcc in(5541,5542,5533,7538,7542): return 'Carro (combustível e manutenção)'
    if cat in('Eating out','Food and drinks','Bars') or mcc in(5812,5813,5814): return 'Restaurantes e delivery'
    if cat in('Groceries',) or mcc in(5411,5422,5462,5499,5451): return 'Supermercado e padaria'
    if cat in('Healthcare','Hospital clinics and labs','Dentist','Wellness and fitness','Gyms and fitness centers','Optometry') or mcc in(8011,8021,8062,8071,8099,7997) or 'UNIMED' in n or 'EDZCLUBEFIT' in n: return 'Saúde, bem-estar e farmácia' if False else 'Saúde e farmácia'
    if cat in('Pet supplies and vet',) or 'ANIMAL CENTER' in n or 'PET' in n.split(): return 'Pet'
    if cat in('School','Education','Bookstore','University') or mcc in(8299,8211,8220,5942,5943,5994): return 'Educação e livros'
    if cat in('Accomodation','Airport and airlines','Travel','Hotels') or mcc in(4722,7011,3000,4511): return 'Viagem e hospedagem'
    if cat in('Telecommunications','Internet','Mobile') and not re.search('SHOPEE',n): return 'Telefonia e internet'
    if cat in('Clothing','Kids and toys') or mcc in(5611,5621,5631,5641,5651,5655,5661,5681,5691,5699,5945,5977) or re.search('BOTICARIO|RENNER|CALCAD',n): return 'Vestuário, beleza e infantil'
    if cat in('Houseware','Housing','Rent','Office supplies') or mcc in(5021,5039,5200,5211,5231,5251,5712,5719,5722,1520,1731,1799): return 'Casa e manutenção'
    if cat in('Services','Insurance') or mcc in(7230,7298,8931,8999,7392,7311,7379,6513): return 'Serviços (contador, beleza, profissionais)'
    if cat in('Shopping','Electronics','Online shopping','Sports goods') or mcc in(5300,5310,5311,5331,5399,5732,5734,5944,5947,5949,5099,5199): return 'Lojas e variedades'
    return 'Outros'
def build():
    rows=[];seen=set()
    for t in sorted(txs.values(),key=lambda t:-t['_run']):
        if t['status']=='PENDING' and t['_run']!=LATEST: continue   # stale pending
        d=t['description'].upper().strip()
        if d.startswith(PAYMENT): continue
        if d.startswith(NOISE): continue
        md=t.get('creditCardMetadata') or {}
        ik=(t['accountId'],t['date'][:10],d,round(t['amount'],2),md.get('installmentNumber'),md.get('totalInstallments'))
        # Caixa duplicates credits across two bills; MP older runs repeat posted rows
        if ik in seen and (t['amount']<0 or t['_run']!=LATEST): continue
        seen.add(ik)
        future = (t['status']=='PENDING' and md.get('installmentNumber') and CICLO.get(t['accountId']) == 'mercado_pago')
        inst_n,inst_N=md.get('installmentNumber'),md.get('totalInstallments')
        if not inst_N:
            m=re.search(r'PARC\s*(\d{1,2})/(\d{1,2})',d)
            if m: inst_n,inst_N=int(m.group(1)),int(m.group(2))
        if inst_N==12 and not inst_n and 'ANUIDADE' in d: inst_N=None  # anuidade mensal
        rows.append(dict(id=t['id'],run=t['_run'],card=CARD[t['accountId']],cardno=md.get('cardNumber'),date=t['date'][:10],desc=t['description'].strip(),
            amount=round(t['amount'],2),status=t['status'],pluggy_cat=t.get('category'),mcc=md.get('payeeMCC'),bill_month=due_month(t),
            inst_n=inst_n,inst_N=inst_N,purchase_date=(md.get('purchaseDate') or '')[:10],future_pending=bool(future),
            categoria=classify(t),merchant=merchant(d)))
    return rows
