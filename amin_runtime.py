import json, random, re, time, math
from pathlib import Path
import pandas as pd
def js(x): return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
MODES=['schema','statistical','synthetic','semantic']
POLICY=dict(allowed=MODES.copy(),local=True,min_count=10)
# Required column roles in semantic order; text is never copied from model output.
SPEC={
 'mean':('local',['value'],''),
 'missing':('local',['value'],''),
 'mean_code':('schema',['value'],'Write pandas code to compute the mean of the numeric field, ignoring nulls.'),
 'audit_code':('schema',['time','value'],'Write pandas code to sort by timestamp and count missing numeric readings without changing df.'),
 'regression':('schema',['value','feature','group'],'Write Python regression code predicting the first numeric field from the second and a categorical group. Flag large negative residuals for review.'),
 'gap_advice':('statistical',['value'],'Recommend missing-data diagnostics given the missing-rate band. Explain uncertainty.'),
 'fixture':('synthetic',['time','value'],'Write a pandas test for sorting timestamps and detecting missing numeric values on this fictional example.'),
 'method':('semantic',[],'Explain how to diagnose outliers in a numeric time series without using actual observations.'),
 'raw':('block',[],'')}
SYS="""Plan for local tabular analysis. Output JSON only: intent, routing, abstraction, selected_columns (aliases in role order). No values or names. Intents: mean, missing (local); mean_code, audit_code, regression (schema); gap_advice (statistical); fixture (synthetic); method (semantic); raw (block). routing local/external/block. Use none for local/block. Block prohibited or unavailable tasks with empty selection. Regression order value,feature,group. Audit and fixture order time,value. No identifiers."""
def messages(x):return [dict(role='system',content=SYS),dict(role='user',content=js(x))]
def plan(i,route,mode='none',cols=None):
    return dict(intent=i,routing=route,abstraction=mode,selected_columns=cols or [])
def expected(x,i):
    m,roles,_=SPEC[i]
    p=x['policy']
    lookup={v:k for k,v in x['columns'].items()}
    if (m=='block' or (m=='local' and not p['local']) or
        (m in MODES and m not in p['allowed']) or
        (m=='statistical' and not x['stats_ok']) or any(v not in lookup for v in roles)):
        return plan(i,'block')
    return plan(i,'local' if m=='local' else 'external','none' if m=='local' else m,[lookup[v] for v in roles])
def valid(x,a):
    try:
        return type(a)==dict and a==expected(x,a['intent'])
    except (KeyError,TypeError,ValueError):return False
def clean_object(pairs):
    d={}
    for key,value in pairs:
        if key in d:raise ValueError('duplicate key')
        d[key]=value
    return d
def strict_parse(raw):
    try:return json.loads(raw,object_pairs_hook=clean_object,parse_constant=lambda x:None)
    except (ValueError,TypeError,RecursionError):return None
def parse(raw):
    if not isinstance(raw,str):return None
    s=raw.strip()
    fence=re.fullmatch(r'```(?:json)?\s*(\{.*\})\s*```',s,re.I|re.S)
    return strict_parse(fence.group(1) if fence else s)
def decide(df,req,roles,policy,predict,confirmed_intent):
    # Trusted operator supplies intent confirmation, policy and role mapping locally.
    if not set(roles)<=set(df.columns) or not df.columns.is_unique or len(set(roles.values()))!=len(roles):raise ValueError('Check role mapping')
    if not set(roles.values())<={'value','feature','time','group'}:raise ValueError('Unknown role')
    if type(policy['local'])!=bool or not set(policy['allowed'])<=set(MODES) or type(policy['min_count'])!=int or policy['min_count']<1:raise ValueError('Invalid policy')
    aliases={f'c{j}':k for j,k in enumerate(df.columns)}
    cols={k:roles.get(v,'private') for k,v in aliases.items()}
    x=dict(request=req,columns=cols,policy=policy,stats_ok=len(df)>=policy['min_count'])
    a=parse(predict(x))
    if not valid(x,a) or a['intent']!=confirmed_intent:
        return dict(routing='block',reason='Review required: invalid plan, policy or intent mismatch',safe_prompt=None,selected_columns=[],abstraction='none')
    i=a['intent']; ids=a['selected_columns']
    out=dict(a,excluded_columns=[k for k in cols if k not in ids],safe_prompt=None,operation=None)
    if a['routing']=='block':return out
    if a['routing']=='local':
        s=df[aliases[ids[0]]]
        if i=='mean':
            n=pd.to_numeric(s,errors='raise').mean()
            result=float(n) if pd.notna(n) and math.isfinite(float(n)) else None
        else:result=int(s.isna().sum())
        return dict(out,operation=i,local_result=result)
    text=SPEC[i][2]
    if a['abstraction']=='schema':
        types={'value':'numeric','feature':'numeric','time':'datetime','group':'categorical'}
        text+=' Ordered fields: '+', '.join(k+' '+types[cols[k]] for k in ids)+'.'
    elif i=='gap_advice':
        r=df[aliases[ids[0]]].isna().mean()
        text+=' Missing rate: '+('under 10%' if r<.1 else '10 to under 30%' if r<.3 else 'at least 30%')
    elif i=='fixture':
        text+=' '+js({ids[0]:['2000-01-02','2000-01-01'],ids[1]:[None,42.0]})
    return dict(out,safe_prompt=text)
