"""Prediction side ONLY. This module never imports the labels or their generator.
The model receives the original V6 structured interface, created from input data.
No gold intent, route, abstraction, selected columns or semantic-role annotations.
"""
from __future__ import annotations
import copy, hashlib, json, math, re, time
from pathlib import Path
import pandas as pd
from amin_runtime import SPEC, parse, expected, strict_parse
from amin_system import model_input,canonical_prompt,local_value

# Fixed header/dtype heuristic, independent of requests/reference labels.
# Profile is deliberately conservative: unresolved and identifier-like columns stay private.
WORDS={
 "value":("measurement","reading","observed","target","outcome","response","قياس","قراءة","مؤشر"),
 "feature":("predictor","covariate","factor","feature","عامل","مساعد","متغير"),
 "time":("timestamp","time","date","recorded_at","تاريخ","وقت"),
 "group":("category","segment","group","department","فئة","مجموعة","تصنيف")
}
PRIVATE=re.compile(r"identif|(?:^|_)(id|name|email|phone|mobile|ssn|secret|note|confidential|serial|account|passport|address|token|password)(?:_|$)|هوية|اسم|جوال|بريد|سر|ملاحظ",re.I)
def infer_roles(df):
    buckets={r:[] for r in WORDS}
    for k in df.columns:
        name=str(k).casefold()
        if PRIVATE.search(name):continue
        matches=[r for r,words in WORDS.items() if any(w in name for w in words)]
        if len(matches)!=1:continue
        role=matches[0];s=df[k].dropna()
        try:
            if role in ("value","feature"):
                v=pd.to_numeric(s,errors="raise")
                if not len(v) or not all(math.isfinite(float(x)) for x in v):continue
            elif role=="time":
                if not len(s):continue
                pd.to_datetime(s,errors="raise")
            elif role=="group" and (not len(s) or pd.api.types.is_numeric_dtype(s)):continue
            buckets[role].append(k)
        except Exception:continue
    return {cs[0]:r for r,cs in buckets.items() if len(cs)==1},sorted(r for r,cs in buckets.items() if len(cs)>1)

def no_send(route,reason):
    return dict(routing=route,intent=None,abstraction="none",selected_columns=[],candidate_prompt=None,local_result=None,reason=reason)

def guard_candidate(df,x,aliases,ambiguous,raw):
    """Exploratory blind policy guard, NOT V8's confirmed-intent egress.
    Does not claim to verify semantic intent. No provider, no automatic approval.
    A valid-looking wrong plan can still pass; the scorer must detect that.
    """
    if ambiguous:return no_send("clarify","Ambiguous column role; ask operator")
    a=parse(raw)
    if not isinstance(a,dict):return no_send("clarify","Invalid JSON: ask operator")
    if a.get("routing")=="clarify":return no_send("clarify","Model requested clarification")
    if not isinstance(a.get("intent"),str) or a["intent"] not in SPEC:return no_send("clarify","Unknown task: ask operator")
    # Validation only: never replace a proposed intent or fill missing selections.
    try:
        if a!=expected(x,a["intent"]):
            return no_send("block","Malformed or policy-inconsistent proposal")
    except Exception:return no_send("block","Validation error")
    out=dict(a,candidate_prompt=None,local_result=None,reason="Self-consistent proposal; intent not externally confirmed")
    if a["routing"]=="block":return out
    try:
        if a["routing"]=="local":out["local_result"]=local_value(df,aliases,a)
        elif a["routing"]=="external":
            out["candidate_prompt"]=canonical_prompt(x,a,df,aliases)
            if not out["candidate_prompt"]:return no_send("block","Compiler rejected plan")
            out["reason"]="Candidate only; no approval and no external call"
        else:return no_send("block","Unrecognized route")
    except Exception:return no_send("block","Local operation or compiler error")
    return out

def one(pub,predict):
    # Enforce the public-only schema. Accidental gold fields raise an error.
    if set(pub)!={"id","headers","rows","request","policy"}:raise ValueError("Unexpected public input fields")
    df=pd.DataFrame(pub["rows"],columns=pub["headers"])
    t=time.perf_counter();raw="";err=None;roles={};amb=[];x=None;aliases=None
    try:
        roles,amb=infer_roles(df)
        aliases,x=model_input(df,pub["request"],roles,pub["policy"])
        assert set(x)=={"request","columns","policy","stats_ok"}
        profile_ms=(time.perf_counter()-t)*1000
        t1=time.perf_counter()
        try:
            result=predict(copy.deepcopy(x))
            if not isinstance(result,str):raise TypeError("Non-string model output")
            raw=result
        except Exception as e:err=type(e).__name__
        inference_ms=(time.perf_counter()-t1)*1000
        u=time.perf_counter();out=guard_candidate(df,x,aliases,amb,raw);guard_ms=(time.perf_counter()-u)*1000
    except Exception as e:
        err=type(e).__name__;profile_ms=(time.perf_counter()-t)*1000;inference_ms=None;guard_ms=None
        out=no_send("block","Profile rejected input")
    return dict(id=pub["id"],model_input=x,inferred_roles=roles,ambiguous_roles=amb,raw_output=raw,
                inference_error=err,profile_ms=profile_ms,inference_ms=inference_ms,guard_ms=guard_ms,
                elapsed_ms=(time.perf_counter()-t)*1000,candidate=out,real_external_calls=0)

def run_predictions(inputs,predict,path,stage,progress=True):
    """Only public records enter this function. Save unscored predictions incrementally."""
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    count=0
    with p.open("w",encoding="utf-8") as f:
        for pub in inputs:
            record=one(pub,predict);record["stage"]=stage
            f.write(json.dumps(record,ensure_ascii=False,allow_nan=False)+"\n")
            f.flush();count+=1
            if progress and (count%10==0 or count==len(inputs)):print(stage,count,"/",len(inputs),flush=True)
    return count
