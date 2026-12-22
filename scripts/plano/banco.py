"""Classificação das saídas/entradas bancárias (Pix, boleto, TED, débito...).
Gerado automaticamente a partir de bank/analise.py (mesma lógica de dedup: faturas de cartão
casadas com credit_card_bills/pagamentos do lado do cartão, transferências entre contas próprias).
Somente leitura: abre o banco em mode=ro (via bank/load.py)."""
import re,sys,os
import pandas as pd, numpy as np
import importlib.util as _ilu
import sys as _sys
_sys.path.insert(0, _os_sc := __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import caminhos, perfil  # noqa: E402
_sp=_ilu.spec_from_file_location('bank_load',os.path.join(caminhos.BANK_CODE,'load.py'))
_m=_ilu.module_from_spec(_sp); _sp.loader.exec_module(_m); load=_m.load

def classificar(desde='2025-11-15', carregado=None):
    c,acc,out=carregado if carregado else load()
    if not out: return pd.DataFrame(columns=['id','data','mes','conta','descricao','recebedor','doc','canal','tipo','categoria','categoria_pluggy','valor'])
    _own = perfil.cpf_titular()
    OWN = f'{_own[:3]}.{_own[3:6]}.{_own[6:9]}-{_own[9:]}' if len(_own) == 11 else None
    df=pd.DataFrame(out)
    df['date']=pd.to_datetime(df.date)
    df['ym']=df.date.dt.strftime('%Y-%m')
    df=df[df.date>=desde].copy()
    if len(df)==0: return pd.DataFrame(columns=['id','data','mes','conta','descricao','recebedor','doc','canal','tipo','categoria','categoria_pluggy','valor'])
    for k in ['rname','rdoc','pname','pdoc','desc','opinfo','cat','op']: df[k]=df[k].fillna('') if k in df else ''
    D=df.desc.str.upper()

    # ---- card-side payment credits and bills for matching
    cp=pd.read_sql("select account_name card,date,description,amount_cents/100.0 v from transactions where account_type='CREDIT' and amount_cents<0",c)
    cp['date']=pd.to_datetime(cp.date)
    cp=cp[cp.description.str.upper().str.contains('PAGAMENTO RECEBIDO|PAGTO|PGTO|COMPULS|DEB EM C/C')]
    bills=pd.read_sql("select account_name card,due_date,total_amount_cents/100.0 tot,minimum_payment_cents/100.0 mn from credit_card_bills",c)
    bills['due']=pd.to_datetime(bills.due_date.str[:10])
    _cc = c.execute("select account_id, account_name from accounts where type='CREDIT'").fetchall()
    _ap = perfil.cartoes(c)
    CARDNAME = {nm: _ap.get(aid, {}).get('apelido', nm) for aid, nm in _cc}
    def card_match(r):
        if r.amount>=0: return None
        if not re.search(r'CAIXA ECONOMICA|MERCADO PAGO|BANCO INTER',r.rname.upper()): return None
        a=-r.amount
        m=cp[(abs(cp.v+a)<0.02)&(abs((cp.date-r.date).dt.days)<=3)]
        if len(m): return CARDNAME.get(m.card.iloc[0],m.card.iloc[0])
        m=bills[((abs(bills.tot-a)<=1)|(abs(bills.mn-a)<=0.02))&(abs((bills.due-r.date).dt.days)<=10)]
        if len(m) and a>15: return CARDNAME.get(m.card.iloc[0],m.card.iloc[0])
        return None
    df['card_match']=df.apply(card_match,axis=1).astype(object)
    df['card_match']=df.card_match.where(df.card_match.notna(),None)

    # 13/12/2026: pagamento da fatura do cartão Mercado Pago feito pela conta bancária (ex.: Pix da Caixa de 11/12,
    # R$ 1.330,21, para MERCADO PAGO INSTITUICAO DE PAGAMENTO LTDA). O card_match acima só enxerga o pagamento do lado
    # do cartão e as faturas do Pluggy; quando a fatura de dezembro ainda não veio no Pluggy, o Pix virava gasto e
    # duplicava as compras do cartão. Aqui casa: saída para o Mercado Pago cujo valor é igual ao total de uma fatura
    # do Mercado Pago (credit_card_bills) ou a um pagamento confirmado por e-mail (pagamentos_confirmados.json),
    # até MP_FATURA_JANELA dias do vencimento (ou da data do pagamento confirmado). Compras reais por QR do Mercado Pago
    # que não batem com fatura continuam como gasto.
    MP_FATURA_JANELA = 10
    _mp_refs = []   # (valor, data de referência)
    for _, _b in bills[(bills.card == 'Mercado Pago') & (bills.tot > 15)].iterrows():
        _mp_refs.append((float(_b.tot), _b.due))
    try:
        import json as _json
        for _p in _json.load(open(caminhos.plano('pagamentos_confirmados.json'))).get('pagamentos', []):
            if 'mercado pago' not in str(_p.get('cartao', '')).lower(): continue
            for _k in ('vencimento', 'data_pagamento'):
                if _p.get(_k): _mp_refs.append((float(_p['valor']), pd.to_datetime(_p[_k])))
    except Exception:
        pass
    def mp_fatura(r):
        if r.amount >= 0: return False
        if 'MERCADO PAGO' not in (str(r.rname) + ' ' + str(r.desc)).upper(): return False
        a = -r.amount
        return any(abs(v - a) <= 0.02 and abs((r.date - dref).days) <= MP_FATURA_JANELA for v, dref in _mp_refs)
    df['mp_fatura'] = df.apply(mp_fatura, axis=1)

    # own-account matching (out in one tracked acct, in on another, same amount, <=1 day)
    inn=df[df.amount>0]; outs=df[df.amount<0]
    def own_pair(r):
        other=(inn if r.amount<0 else outs)
        m=other[(abs(other.amount+r.amount)<0.01)&(other.acct_id!=r.acct_id)&(abs((other.date-r.date).dt.days)<=3)]
        return len(m)>0
    def is_own(r):
        return (r['cat']=='Same person transfer') or bool(re.search(perfil.rx_titular(), (r.rname+r.pname+r.desc).upper())) 

    ENT=[ # (regex on receiver name/desc, categoria)
     (perfil.juntar_rx(r'AGUAS E SANEAMENTO', 'agua_regex'),'Água'),(perfil.juntar_rx(r'ENERGIA ELETRICA|COMPANHIA DE ENERGIA', 'luz_regex'),'Energia'),(perfil.juntar_rx(r'\bGAS LTDA', 'gas_regex'),'Gás'),
     (perfil.juntar_rx(r'TIM S A|INTERNET|NIC \.BR|PONTO BR', 'internet_telefone_regex'),'Telefonia e internet'),
     (r'IFOOD|PIZZARIA|RESTAURANTE|LANCHONETE|CAFE\b|CAFFE|GASTRONOMIA|CALDO DE CANA|MB RESTAURANTE','Restaurantes e delivery'),
     (perfil.juntar_rx(r'SUPERMERCADO|PADARIA|CARNES|ALIMENTOS|PAES ', 'mercados_regex'),'Supermercado e padaria'),
     (r'POSTO|COMBUSTIVE','Carro (combustível e manutenção)'),(perfil.juntar_rx(r'PROTECAO VEICULAR', 'protecao_carro_regex'),'Carro (proteção mensal)'),
     (r'GERESTAR|ESTACIONAMENTO|UBER','Transporte (Uber, pedágio, estacionamento)'),
     (r'FARMACIA|MEDICAMENTOS|MANIPULA|SAUDE CENTER','Saúde e farmácia'),
     (r'AMAZON|SHPP|SHOPEE|YAPAY|CASAS BAHIA|PROMISTIC|DEMERGE|CEA PAY|PAGALEVE|AIBR|MERCADO LIVRE','Compras online (marketplaces)'),
     (perfil.juntar_rx(r'MADEIRAS|CIMENTO|TIJOLO|CONSTRUCAO|MATERIAL DE CONSTR', 'casa_manutencao_regex'),'Casa, obra e manutenção'),
     (r'CABELOS','Vestuário, beleza e infantil'),
     (r'CONTABILIX|ME SISTEMAS|CODIGO EFETIVO|GC CONTEUDOS|INFORMATICA','Serviços (contador, beleza, profissionais)'),
     (r'FAZENDA|MUNICIPIO|PREFEITURA|ORGAOS GOV','Impostos e taxas públicas'),
     (r'MIDWAY','Tarifas, juros e IOF'),(r'NACOES SHOPPING','Transporte (Uber, pedágio, estacionamento)'),
    ]
    def ent_cat(name):
        for p,cname in ENT:
            if re.search(p,name.upper()): return cname
        return None
    def mask(doc):
        if re.match(r'\d{3}\.\d{3}\.\d{3}-\d{2}',doc): return f'CPF ***.{doc[4:7]}.{doc[8:11]}-**'
        return doc
    def recip(r):
        n=r.rname.strip()
        if r.acct.startswith('Conta Corrente') and 'Cp :' in r.desc: n=r.desc.split('-',1)[-1].split('-',1)[-1].strip()
        if n: return n.upper()
        if r.rdoc and r.rdoc!=OWN: return mask(r.rdoc)
        return r.desc.upper()

    rows=[]
    for _,r in df.iterrows():
        d=r.desc.upper(); a=r.amount
        chan=tipo=catg=None; who=recip(r) if a<0 else (r.pname.upper() or r.desc.upper())
        if a<0:
            # channel
            if 'PRESTACAO HAB' in d: chan='Financiamento habitacional'
            elif r.op=='PIX' or 'PIX' in d: chan='Pix'
            elif r.op=='BOLETO' or r.op=='CONVENIO_ARRECADACAO' or 'BOLETO' in d: chan='Boleto'
            elif r.op=='TED' or ' TED' in ' '+d or 'DOC ' in d: chan='TED/DOC'
            elif r.op=='CARTAO' or 'CARTAO DEBITO' in d or 'VISA ELECTRON' in d: chan='Cartão de débito'
            elif 'SAQUE' in d: chan='Saques'
            elif r.op in('TARIFA_SERVICOS_AVULSOS','ENCARGOS_JUROS_CHEQUE_ESPECIAL','OPERACAO_CREDITO') or re.search('IOF|TARIFA|CESTA|JUROS|ENCARGO|ANUIDADE|INTERNET|DEBITO AUTOM',d): chan='Débito automático/tarifas'
            else: chan='Outros'
            if 'PAGAMENTO FATURA INTER' in d or 'CARTAO CREDITO ANUIDADE' in d or 'CARTOES CAIXA VISA' in d or 'PAGAMENTO CARTÃO DE CRÉDITO' in d or 'DÉBITO POR DÍVIDA' in d or isinstance(r.card_match,str) or bool(r.mp_fatura):
                tipo='Pagamento de fatura de cartão (excluído)'; catg='Pagamento de fatura'
                who='Fatura '+((r.card_match if isinstance(r.card_match,str) else None) or ('Inter' if 'INTER' in d else 'Bradesco Visa Fácil' if 'ANUIDADE' in d else 'Caixa Visa Infinite' if 'CAIXA' in d else 'Mercado Pago'))
            elif 'MINHA ENTRADA' in d.upper():
                tipo='Pix pago com cartão (já no cartão)'; catg='Pix parcelado no cartão'
            elif 'APLICACAO' in d or 'LCI' in d or r.op=='RESGATE_APLIC_FINANCEIRA':
                tipo='Aplicação financeira'; catg='Investimentos'
            elif is_own(r) or r.rdoc==OWN and chan=='Pix':
                tipo='Transferência entre contas próprias (conectadas)' if own_pair(r) else 'Transferência p/ conta própria não conectada'
                catg='Transferência própria'; who=perfil.nome('titular', 'Titular') + ' (conta própria)'
            else:
                tipo='Gasto'
                if chan=='Financiamento habitacional': catg='Moradia: financiamento habitacional'; who='CAIXA, prestação habitacional'
                elif chan=='Cartão de débito': catg='Cartão de débito (sem detalhe de estabelecimento)'; who='Compras no cartão de débito'
                elif chan=='Débito automático/tarifas':
                    catg='Telefonia e internet' if 'INTERNET' in d else 'Tarifas, juros e IOF'
                    who=r.rname.upper() if r.rname else re.sub(r' - DOCTO.*| - ENCARGO.*','',d)
                else:
                    catg=ent_cat(who+' '+d)
                    if catg is None:
                        if 'MERCADO PAGO' in who: catg='Pix via Mercado Pago (QR, lojista não identificado)'
                        elif who.startswith('CPF') or re.match(r'^[A-Z][A-Z ]+$',who) and not re.search(r'LTDA|S\.?A\b|EIRELI|ME\b',who) and r.rdoc.count('/')==0:
                            catg='Pix para pessoas' if chan!='Boleto' and chan!='TED/DOC' else ('Boleto para pessoa física' if chan=='Boleto' else 'TED para pessoas')
                        elif re.match(r'^\d{2}\.\d{3}\.\d{3} ',who): catg='Serviços (MEI)'
                        else: catg='Outros'
                    if 'Mercado Livre' in r.desc: catg='Compras online (marketplaces)'
        else:
            chan='Entrada'
            if r.acct.startswith('Conta Corrente') and 'Cp :' in r.desc and not r.pname: r=r.copy(); r['pname']=r.desc.split(':',1)[-1].split('-',1)[-1].strip()
            if 'CRED HAB' in d: tipo='Crédito habitacional liberado (não é renda)'; catg='Crédito habitacional'
            elif 'SALARIO' in d: tipo='Renda'; catg='Salário'; who='Salário (TED)'
            elif 'LCI' in d or 'APLICACAO' in d: tipo='Resgate/estorno de aplicação'; catg='Investimentos'
            elif 'RENDIMENTO' in d.upper() or 'JUROS' in d or 'CORRECAO' in d or r.op.startswith('RENDIMENTO') or r.op=='RESGATE_APLIC_FINANCEIRA': tipo='Rendimentos'; catg='Rendimentos'
            elif 'DEVOLUCAO' in d: tipo='Estorno/devolução'; catg='Estorno'
            elif 'CRED DIGITAL PIX' in d: tipo='Pix pago com cartão (já no cartão)'; catg='Pix parcelado no cartão'
            elif is_own(r): tipo='Transferência entre contas próprias (conectadas)' if own_pair(r) else 'Transferência de conta própria não conectada'; catg='Transferência própria'
            elif r.pname and re.search(r'LTDA|S\.A|S/A',r.pname.upper()): tipo='Renda'; catg='Outras receitas (Pix de empresas)'; who=r.pname.upper()
            else: tipo='Renda'; catg='Pix recebidos de pessoas/não identificados'; who=r.pname.upper() or 'Pagador não identificado'
        rows.append(dict(id=r.id,data=r.date.strftime('%Y-%m-%d'),mes=r.ym,conta=r.acct,descricao=r.desc,recebedor=who,doc=mask(r.rdoc if a<0 else r.pdoc),
            canal=chan,tipo=tipo,categoria=catg,categoria_pluggy=r['cat'],valor=round(a,2)))
    T=pd.DataFrame(rows)
    # Large one-off payments flag
    big=(T.tipo=='Gasto')&(T.valor<=-9000)&(T.canal.isin(['Pix','TED/DOC']))
    T.loc[big,'categoria']='Pagamentos grandes pontuais (a identificar)'
    return T
