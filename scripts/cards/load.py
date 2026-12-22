import sqlite3,json,collections
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
import caminhos
DB = caminhos.DB
def load():
    c=sqlite3.connect(f'file:{DB}?mode=ro',uri=True)
    acc={a:(n,t) for a,n,t in c.execute("select account_id,account_name,type from accounts")}
    credit={a for a,(n,t) in acc.items() if t=='CREDIT'}
    txs={}
    for run,path,js in c.execute("select run_id,relative_path,json_text from raw_documents where document_type='transactions' order by run_id"):
        d=json.loads(js); r=d if isinstance(d,list) else d.get('results',[])
        for t in r:
            if t.get('accountId') in credit:
                t['_run']=run; txs[t['id']]=t
    bills={}
    for run,js in c.execute("select run_id,json_text from raw_documents where document_type='bills' order by run_id"):
        d=json.loads(js); r=d if isinstance(d,list) else d.get('results',[d]) if isinstance(d,dict) else []
        if isinstance(d,dict) and 'dueDate' in d: r=[d]
        for b in r:
            if isinstance(b,dict) and 'dueDate' in b: bills[b['id']]=b
    dbt={r[0]:r for r in c.execute("select transaction_id,account_id,date,description,amount_cents,category,last_seen_run_id from transactions where account_type='CREDIT'")}
    return c,acc,txs,bills,dbt
