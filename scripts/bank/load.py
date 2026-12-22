import sqlite3,json
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import caminhos
DB = caminhos.DB
def load():
    c=sqlite3.connect(f'file:{DB}?mode=ro',uri=True)
    acc={a:(n,t,s,num) for a,n,t,s,num in c.execute("select account_id,account_name,type,subtype,number from accounts")}
    bank={a for a,v in acc.items() if v[1]=='BANK'}
    txs={}
    for run,js in c.execute("select run_id,json_text from raw_documents where document_type='transactions' order by run_id"):
        d=json.loads(js); r=d if isinstance(d,list) else d.get('results',[])
        for t in r:
            if t.get('accountId') in bank: t['_run']=run; txs[t['id']]=t
    dbids={r[0]:r for r in c.execute("select transaction_id,last_seen_run_id from transactions where account_type='BANK'")}
    maxrun=c.execute("select max(id) from sync_runs").fetchone()[0]
    out=[]
    for i,t in txs.items():
        pd=t.get('paymentData') or {}
        def nm(x):
            x=pd.get(x) or {}
            doc=(x.get('documentNumber') or {})
            return x.get('name'),doc.get('value') if doc else None
        rn,rd=nm('receiver'); pn,pdoc=nm('payer')
        a=acc[t['accountId']]
        out.append(dict(id=i,date=t['date'][:10],acct=f"{a[0]} {a[2][:4]} {a[3]}",acct_id=t['accountId'],desc=t['description'],amount=t['amount'],
            cat=t.get('category'),op=t.get('operationType'),opinfo=t.get('operationTypeAdditionalInfo'),method=pd.get('paymentMethod'),
            rname=rn,rdoc=rd,pname=pn,pdoc=pdoc,boleto=pd.get('boletoMetadata'),status=t.get('status'),run=t['_run'],indb=i in dbids,
            dbrun=dbids.get(i,(0,0))[1]))
    return c,acc,out
