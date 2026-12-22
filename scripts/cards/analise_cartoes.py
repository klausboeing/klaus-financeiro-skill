import csv,os,statistics as st,json
from prep import *
import sys as _sys
_sys.path.insert(0, _os_dir := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos
OUT = caminhos.REPORTS
os.makedirs(OUT,exist_ok=True)
rows=build()
# Caixa: linhas negativas de MULTA/ATRASO/MORA não entram no total da fatura (conciliação) -> excluir
rows=[r for r in rows if not (r['card'].startswith('Caixa') and r['amount']<0 and re.search(r'MULTA|ATRASO|MORA DIA',r['desc'].upper()))]
D0,D1='2025-12-01','2026-09-30'; L3='2026-07-01'
NMONTHS=10
hist=[r for r in rows if not r['future_pending']]
W=[r for r in hist if D0<=r['date']<=D1]
W3=[r for r in W if r['date']>=L3]
TOTAL=sum(r['amount'] for r in W)
CARDS=['Caixa Visa Infinite','Mercado Pago',perfil.nome('cartao_parado', 'Cartão parado'),'Bradesco Visa Fácil']
def money(x): 
    s=f"{abs(x):,.2f}".replace(',','X').replace('.',',').replace('X','.'); return ('-' if x<0 else '')+'R$ '+s
def m0(x):
    s=f"{abs(x):,.0f}".replace(',','.'); return ('-' if x<0 else '')+'R$ '+s
def wcsv(name,header,data):
    with open(f'{OUT}/{name}','w',newline='',encoding='utf-8') as f:
        w=csv.writer(f); w.writerow(header); w.writerows(data)
# ---------- 1) categorias
cat=collections.defaultdict(lambda: collections.defaultdict(float))
for r in W: cat[r['categoria']]['total']+=r['amount']; cat[r['categoria']][r['card']]+=r['amount']
for r in W3: cat[r['categoria']]['l3']+=r['amount']
cats=sorted(cat,key=lambda k:-cat[k]['total'])
cat_rows=[]
for k in cats:
    v=cat[k]; cat_rows.append([k,round(v['total'],2),round(100*v['total']/TOTAL,1),round(v['total']/NMONTHS,2),round(v['l3']/3,2)]+[round(v[c],2) for c in CARDS])
wcsv('cartoes_categorias.csv',['categoria','total_periodo','pct','media_mensal','media_ult_3m']+CARDS,cat_rows)
# por mês (data da compra/lançamento)
months=sorted({r['date'][:7] for r in W})
cm=collections.defaultdict(float)
for r in W: cm[(r['categoria'],r['date'][:7])]+=r['amount']
wcsv('cartoes_categorias_por_mes.csv',['categoria']+months,[[k]+[round(cm[(k,m)],2) for m in months] for k in cats])
# compras online por marketplace
def mkt(r):
    n=r['desc'].upper()
    if 'SHOPEE' in n: return 'Shopee'
    if 'SHEIN' in n: return 'Shein'
    if 'AMAZON' in n: return 'Amazon'
    if re.search('MERCADOLIVRE|MERCADOPAGO|^MP',n): return 'Mercado Livre / Mercado Pago'
    return 'Outros marketplaces'
on=collections.Counter(); 
for r in W:
    if r['categoria']=='Compras online (marketplaces)': on[mkt(r)]+=r['amount']
# por cartão
bycard=collections.Counter(); bycard3=collections.Counter()
for r in W: bycard[r['card']]+=r['amount']
for r in W3: bycard3[r['card']]+=r['amount']
byno=collections.defaultdict(collections.Counter)
for r in W:
    if r['card'].startswith('Caixa'): byno[r['cardno'] or '?']['_tot']+=r['amount']; byno[r['cardno'] or '?'][r['categoria']]+=r['amount']
# ---------- top merchants
mer=collections.defaultdict(lambda:{'t':0,'n':0,'cat':collections.Counter(),'cards':set()})
for r in W:
    x=mer[r['merchant']]; x['t']+=r['amount']; x['n']+=1 if r['amount']>0 else 0; x['cat'][r['categoria']]+=abs(r['amount']); x['cards'].add(r['card'].split()[0])
top=sorted(mer.items(),key=lambda kv:-kv[1]['t'])[:15]
wcsv('cartoes_top_estabelecimentos.csv',['estabelecimento','total','qtd_lancamentos','categoria','cartoes'],[[k,round(v['t'],2),v['n'],v['cat'].most_common(1)[0][0],'/'.join(sorted(v['cards']))] for k,v in sorted(mer.items(),key=lambda kv:-kv[1]['t'])])
# ---------- 2) assinaturas
SUB_RULES=[ # (merchant, nome amigável, tipo) - detectados por recorrência mensal e confirmados manualmente
 ('ChatGPT (via Google Play)','ChatGPT (cobrança via Google Play)','assinatura digital'),
 ('Contabilixco (contador)','Contabilixco (contabilidade online)','serviço fixo'),
 ('TIM','TIM (linha celular)','telefonia'),
 ('Amazon','Amazon Prime Canais','assinatura digital'),
 ('Amazon Prime','Amazon Prime Video sem anúncios','assinatura digital'),
 ('Google One','Google One (armazenamento)','assinatura digital'),
 ('Google Google','Google One (armazenamento)','assinatura digital'),
 ('Oracle*Oracle Bra','Oracle Cloud (uso variável)','nuvem/uso'),
 ('Fluke','Fluke','assinatura digital'),
 ('Fluke* Fluke','Fluke','assinatura digital'),
 ('Anuidade','Anuidade Bradesco Visa Fácil','tarifa fixa'),
 ('Github Inc','GitHub','assinatura digital'),
]
subname={m:(n,t) for m,n,t in SUB_RULES}
def is_sub(r):
    if r['inst_N'] or r['merchant'] not in subname: return False
    if r['merchant']=='Amazon' and 'PRIME' not in r['desc'].upper(): return False
    return True
subs=collections.defaultdict(list)
for r in hist:
    if is_sub(r) and r['amount']>0: subs[(subname[r['merchant']][0],r['card'])].append(r)
sub_rows=[]
for (name,card),v in subs.items():
    v.sort(key=lambda r:r['date']); last=v[-1]
    if last['date']<'2026-09-01': continue
    bm=collections.defaultdict(float)
    for r in v: bm[r['bill_month']]+=r['amount']
    if 'Oracle' in name: val=round(st.mean([bm[m] for m in sorted(bm)[-3:]]),2)
    elif 'ChatGPT' in name: val=last['amount']
    else: val=round(bm[last['bill_month']],2)
    first=v[0]['date']
    sub_rows.append(dict(nome=name,card=card,cardno=last['cardno'],tipo=subname[[k for k in subname if subname[k][0]==name][0]][1],valor_mensal=val,ultima=last['date'],primeira=first,meses=len(bm),
        ult_valores=', '.join(f"{m}: {bm[m]:.2f}" for m in sorted(bm)[-4:])))
sub_rows.sort(key=lambda s:-s['valor_mensal'])
SUBTOT=sum(s['valor_mensal'] for s in sub_rows)
wcsv('cartoes_assinaturas.csv',['assinatura','cartao','final_cartao','tipo','valor_mensal_projetado','ultima_cobranca','primeira_cobranca_vista','meses_com_cobranca','ultimos_valores_por_fatura'],
     [[s['nome'],s['card'],s['cardno'],s['tipo'],s['valor_mensal'],s['ultima'],s['primeira'],s['meses'],s['ult_valores']] for s in sub_rows])
# OpenAI direto (fora da lista ativa): histórico
openai=[r for r in hist if r['merchant']=='ChatGPT (OpenAI direto)']
# ---------- 3) parcelamentos
I=[r for r in hist if r['inst_N'] and r['inst_n']]
g=collections.defaultdict(list)
for r in I:
    pdk=r['purchase_date'] or addm(r['date'][:7],-(r['inst_n']-1))
    g[(r['card'],norm(r['desc']),r['inst_N'],pdk[:10],round(r['amount']))].append(r)
plans=[]
for k,v in g.items():
    last=max(v,key=lambda r:(r['inst_n'],r['bill_month']))
    n,N=last['inst_n'],k[2]
    if n>=N: continue
    val=last['amount']; rem=N-n
    sched={addm(last['bill_month'],i):val for i in range(1,rem+1)}
    plans.append(dict(card=k[0],cardno=last['cardno'],merchant=last['merchant'],desc=last['desc'],categoria=last['categoria'],compra=k[3],parcela=val,n=n,N=N,restantes=rem,
        ultima_fatura_vista=last['bill_month'],termina=addm(last['bill_month'],rem),saldo=round(val*rem,2),total_compra=round(val*N,2),sched=sched))
plans.sort(key=lambda p:-p['saldo'])
wcsv('cartoes_parcelamentos_ativos.csv',['cartao','final_cartao','estabelecimento','descricao','categoria','data_compra','valor_parcela','parcela_atual','total_parcelas','parcelas_restantes','ultima_fatura_com_parcela','fatura_da_ultima_parcela','saldo_restante','valor_total_compra'],
     [[p['card'],p['cardno'],p['merchant'],p['desc'],p['categoria'],p['compra'],p['parcela'],p['n'],p['N'],p['restantes'],p['ultima_fatura_vista'],p['termina'],p['saldo'],p['total_compra']] for p in plans])
# cross-check MP: parcelas futuras PENDING listadas pelo próprio Mercado Pago no extrato mais recente
mp_future=sum(r['amount'] for r in rows if r['future_pending'] and r['run']==LATEST)
# ---------- 4) projeção
PM=[addm('2026-10',i) for i in range(1,7)]
BILLS=[r for r in hist]
var3=collections.defaultdict(float); newinst=collections.defaultdict(float)
LB=['2026-08','2026-09','2026-10']
for r in hist:
    if r['bill_month'] in LB:
        if r['inst_N']:
            if r['inst_n']==1: newinst[r['card']]+=r['amount']
            continue
        if is_sub(r): continue
        var3[r['card']]+=r['amount']
var3={c:v/3 for c,v in var3.items()}; newinst={c:v/3 for c,v in newinst.items()}
proj=[]
for cc in CARDS:
    for m in PM:
        inst=sum(p['sched'].get(m,0) for p in plans if p['card']==cc)
        sb=sum(s['valor_mensal'] for s in sub_rows if s['card']==cc)
        com=inst+sb; var=var3.get(cc,0) if cc.startswith(('Caixa','Mercado')) else 0
        proj.append(dict(card=cc,mes=m,parcelas=round(inst,2),assinaturas=round(sb,2),comprometido=round(com,2),variavel=round(var,2),realista=round(com+var,2)))
wcsv('cartoes_projecao_faturas.csv',['cartao','fatura_vencimento_mes','parcelas','assinaturas_e_fixos','comprometido','gasto_variavel_medio_3_faturas','estimativa_realista'],
     [[p['card'],p['mes'],p['parcelas'],p['assinaturas'],p['comprometido'],p['variavel'],p['realista']] for p in proj])
tot={m:{k:sum(p[k] for p in proj if p['mes']==m) for k in ('parcelas','assinaturas','comprometido','variavel','realista')} for m in PM}
# faturas históricas
import sqlite3
bh=list(c.execute("select account_id,substr(due_date,1,10),total_amount_cents/100.0,minimum_payment_cents/100.0 from credit_card_bills order by due_date"))
wcsv('cartoes_faturas_historico.csv',['cartao','vencimento','valor_total','pagamento_minimo'],[[CARD[a],d,t,mn] for a,d,t,mn in bh])
lastbill={}
for a,d,t,mn in bh: lastbill[CARD[a]]=(d,t,mn)
caixa_hist=[t for a,d,t,mn in bh if CARD[a].startswith('Caixa') and d>='2026-01']
open_posted=collections.defaultdict(float)
for r in hist:
    if r['bill_month']=='2026-11': open_posted[r['card']]+=r['amount']
# saldo devedor x parcelas futuras (validação)
futsum={k:sum(p['saldo'] for p in plans if p['card']==k) for k in CARDS}
json.dump(dict(TOTAL=TOTAL,NMONTHS=NMONTHS,SUBTOT=SUBTOT,var3=var3,newinst=newinst,tot=tot,futsum=futsum,open_posted=open_posted,mp_future=mp_future,lastbill=lastbill,
  bycard=bycard,bycard3=bycard3,online=on),open(f'{OUT}/cartoes_resumo.json','w'),ensure_ascii=False,indent=1,default=str)
# classified tx
wcsv('cartoes_transacoes_classificadas.csv',['data','cartao','final','descricao','estabelecimento','categoria','categoria_pluggy','mcc','valor','fatura_mes','parcela','total_parcelas','status'],
     [[r['date'],r['card'],r['cardno'],r['desc'],r['merchant'],r['categoria'],r['pluggy_cat'],r['mcc'],r['amount'],r['bill_month'],r['inst_n'],r['inst_N'],r['status']] for r in sorted([r for r in hist if r['date']>=D0],key=lambda r:r['date'])])
