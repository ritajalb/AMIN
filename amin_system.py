"""AMIN V6 system integration. Never pass raw rows to a remote provider."""
from __future__ import annotations
import hashlib, json, math, re, sqlite3, time, uuid
from pathlib import Path
from typing import Any, TypedDict
import pandas as pd
from amin_runtime import SPEC, MODES, POLICY, parse, strict_parse, expected, valid, js

DEFAULT_POLICY = dict(allowed=list(MODES), local=True, min_count=10)
POLICY_VERSION = "demo-v1"
MAX_ROWS = 100_000
MAX_COLS = 40
ROLES = {"value","feature","group","time"}

def profile(df, roles, policy):
    if not isinstance(df,pd.DataFrame) or df.empty or len(df)>MAX_ROWS or not 1<=len(df.columns)<=MAX_COLS:
        raise ValueError("Empty or over-limit CSV")
    if not df.columns.is_unique or not all(isinstance(c,str) for c in df.columns):
        raise ValueError("Unique string headers required")
    if not isinstance(roles,dict) or not set(roles)<=set(df.columns) or not set(roles.values())<=ROLES or len(set(roles.values()))!=len(roles):
        raise ValueError("Confirm unique supported column roles; all others are private")
    if set(policy)!={"allowed","local","min_count"} or not isinstance(policy["allowed"],list) or not set(policy["allowed"])<=set(MODES) or type(policy["local"]) is not bool or type(policy["min_count"]) is not int or policy["min_count"]<1:
        raise ValueError("Invalid trusted policy")
    aliases = {f"c{j}":c for j,c in enumerate(df.columns)}
    for c,r in roles.items():
        s=df[c].dropna()
        if r in {"value","feature"}:
            values=pd.to_numeric(s,errors="raise")
            if not all(math.isfinite(float(v)) for v in values):
                raise ValueError("Non-finite numeric field")
        if r=="time":
            pd.to_datetime(s,errors="raise")
    return aliases,{a:roles.get(c,"private") for a,c in aliases.items()}

def model_input(df, request, roles, policy):
    aliases,cols=profile(df,roles,policy)
    if not isinstance(request,str) or not request.strip() or len(request)>1800:
        raise ValueError("Request must be 1–1800 characters")
    return aliases,dict(request=request,columns=cols,policy=policy,stats_ok=len(df)>=policy["min_count"])

def block(reason):
    return dict(routing="block",abstraction="none",selected_columns=[],safe_prompt=None,reason=reason)

def validated_plan(x,raw,confirmed_intent):
    # The user/operator must confirm intent independently, not accept model's label.
    a=parse(raw)
    if confirmed_intent not in SPEC or not isinstance(a,dict):
        return None
    if a!=expected(x,confirmed_intent) or not valid(x,a):
        return None
    return a

def canonical_prompt(x,a,df,aliases):
    """Closed template compiler. No arbitrary request or model text is copied."""
    if a["routing"]!="external": return None
    ids=a["selected_columns"]
    if any(x["columns"].get(k,"private")=="private" for k in ids):
        raise ValueError("Private alias")
    i=a["intent"]; text=SPEC[i][2]
    if a["abstraction"]=="schema":
        types={"value":"numeric","feature":"numeric","time":"datetime","group":"categorical"}
        text+=" Ordered fields: "+", ".join(k+" "+types[x["columns"][k]] for k in ids)+"."
    elif i=="gap_advice":
        if len(df)<x["policy"]["min_count"]: raise ValueError("Small group")
        r=df[aliases[ids[0]]].isna().mean()
        text+=" Missing rate: "+("under 10%" if r<.1 else "10 to under 30%" if r<.3 else "at least 30%")
    elif i=="fixture":
        text+=" "+js({ids[0]:["2000-01-02","2000-01-01"],ids[1]:[None,42.0]})
    return text

def local_value(df,aliases,a):
    s=df[aliases[a["selected_columns"][0]]]
    if a["intent"]=="missing": return int(s.isna().sum())
    if a["intent"]=="mean":
        v=pd.to_numeric(s,errors="raise").mean()
        return float(v) if pd.notna(v) and math.isfinite(float(v)) else None
    raise ValueError("Operation is not approved")

def digest(prompt,policy):
    return hashlib.sha256(js({"prompt":prompt,"policy":policy,"version":POLICY_VERSION}).encode()).hexdigest()

def gate(df,req,roles,policy,predict,confirmed_intent):
    """Independent plan check; fixed templates and no external send."""
    started=time.perf_counter()
    try:
        aliases,x=model_input(df,req,roles,policy)
        raw=predict(x)
        a=validated_plan(x,raw,confirmed_intent)
        if a is None:
            result=block("Invalid plan, missing intent confirmation, or policy mismatch")
        elif a["routing"]=="block": result=dict(a,safe_prompt=None,reason="Policy or task blocked")
        else:
            result=dict(a,excluded_columns=[k for k in x["columns"] if k not in a["selected_columns"]],safe_prompt=None)
            if a["routing"]=="local":
                result.update(operation=a["intent"],local_result=local_value(df,aliases,a))
            else:
                prompt=canonical_prompt(x,a,df,aliases)
                # Only exact locally compiled text; never use generated prompt/raw user text.
                if prompt!=canonical_prompt(x,a,df,aliases) or not prompt: raise ValueError("Invalid prompt")
                result.update(safe_prompt=prompt,approval_token=digest(prompt,policy),operation=None)
        return dict(result,elapsed_ms=round((time.perf_counter()-started)*1000,2))
    except Exception as e:
        return dict(block("Validation or inference failed: "+type(e).__name__),elapsed_ms=round((time.perf_counter()-started)*1000,2))

class GraphState(TypedDict,total=False):
    df: Any
    request: str
    roles: dict
    policy: dict
    confirmed_intent: str
    approval: str
    result: dict
    raw: str
    plan: dict
    x: dict
    aliases: dict
    trace: list[str]
    remote_calls: int

def build_graph(predict,transport=None):
    from langgraph.graph import START,END,StateGraph
    def advance(s, label, **kw): return dict(trace=s.get("trace",[])+[label],**kw)
    def profiling(s):
        try:
            profile(s["df"],s["roles"],s["policy"])
            return advance(s,"profile")
        except Exception:
            return advance(s,"profile_rejected",result=block("Invalid input or roles"))
    def model_plan(s):
        try:
            aliases,x=model_input(s["df"],s["request"],s["roles"],s["policy"])
            raw=predict(x)
            return advance(s,"model_proposal",raw=raw,x=x,aliases=aliases)
        except Exception:
            return advance(s,"model_error",result=block("Model or input failed"))
    def validator(s):
        if s.get("result",{}).get("routing")=="block":return advance(s,"validation_failed")
        a=validated_plan(s["x"],s.get("raw"),s.get("confirmed_intent"))
        if a is None: return advance(s,"validation_failed",result=block("Invalid or unconfirmed plan"))
        out=dict(a,excluded_columns=[k for k in s["x"]["columns"] if k not in a["selected_columns"]],safe_prompt=None,operation=None)
        return advance(s,"independent_validator",plan=a,result=out)
    def choose(s): return s["result"]["routing"]
    def local(s):
        try:
            out=dict(s["result"],operation=s["plan"]["intent"],local_result=local_value(s["df"],s["aliases"],s["plan"]))
            return advance(s,"local_execution",result=out)
        except Exception:return advance(s,"local_error",result=block("Local execution failed"))
    def denied(s): return advance(s,"block")
    def abstraction(s):
        try:
            p=canonical_prompt(s["x"],s["plan"],s["df"],s["aliases"])
            if not p:raise ValueError("Empty outbound prompt")
            return advance(s,"compile_"+s["plan"]["abstraction"],result=dict(s["result"],safe_prompt=p,approval_token=digest(p,s["policy"])))
        except Exception:return advance(s,"compile_rejected",result=block("Prompt compilation failed"))
    def approval(s):
        r=dict(s["result"])
        if not s.get("approval") or s["approval"]!=r.get("approval_token"):
            r.update(status="awaiting_approval",external_response=None)
        elif transport is None:
            r.update(status="external_disabled",external_response=None)
        else:
            r.update(status="approved")
        return advance(s,"approval",result=r)
    def external(s):
        r=dict(s["result"]); p=r["safe_prompt"]
        # Recheck before egress, including exact canonical prompt and policy.
        aliases,x=model_input(s["df"],s["request"],s["roles"],s["policy"])
        a=expected(x,s["confirmed_intent"])
        if a["routing"]!="external" or p!=canonical_prompt(x,a,s["df"],aliases) or digest(p,s["policy"])!=s.get("approval"):
            return advance(s,"egress_rejected",result=block("Egress validation failed"))
        try:
            response=transport(p)
            if not isinstance(response,str) or not response.strip():
                raise ValueError("Empty response")
            r.update(external_response=response[:16000],status="review_required")
        except Exception:
            r.update(status="external_error",external_response=None)
        return advance(s,"external_llm",remote_calls=s.get("remote_calls",0)+1,result=r)
    def review(s):
        # No exec/eval/subprocess; show untrusted response as text only.
        return advance(s,"local_review",result=dict(s["result"],code_executed=False))
    g=StateGraph(GraphState)
    for k,n in [("profile",profiling),("plan",model_plan),("validate",validator),("local",local),("abstraction",abstraction),("blocked",denied),("approval",approval),("external",external),("review",review)]: g.add_node(k,n)
    g.add_edge(START,"profile")
    g.add_conditional_edges("profile",lambda s:"blocked" if s.get("result",{}).get("routing")=="block" else "plan",{"blocked":"blocked","plan":"plan"})
    g.add_edge("plan","validate")
    g.add_conditional_edges("validate",choose,{"local":"local","block":"blocked","external":"abstraction"})
    g.add_conditional_edges("abstraction",lambda s:"blocked" if s["result"]["routing"]=="block" else "approval",{"blocked":"blocked","approval":"approval"})
    g.add_conditional_edges("approval",lambda s:"external" if s["result"].get("status")=="approved" else "end",{"external":"external","end":END})
    g.add_edge("external","review")
    for name in ("local","blocked","review"): g.add_edge(name,END)
    return g.compile()

def run_graph(graph,df,req,roles,confirmed_intent,policy=None,approval=None):
    t=time.perf_counter()
    end=graph.invoke(dict(df=df,request=req,roles=roles,policy=policy or DEFAULT_POLICY,confirmed_intent=confirmed_intent,approval=approval,trace=[],remote_calls=0))
    return dict(end["result"],trace=end["trace"],remote_calls=end.get("remote_calls",0),end_to_end_ms=round((time.perf_counter()-t)*1000,2))

class WorkflowRegistry:
    """Persist reviewed allowlisted operations and schema only; never store raw rows."""
    def __init__(self,path):
        self.path=str(path)
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TABLE IF NOT EXISTS workflows (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    def save(self,name,df,roles,operations,policy,approved=False):
        if not approved or not policy["local"] or not operations or not set(operations)<={"mean","missing","audit"}:
            raise ValueError("Reviewed local operation required")
        profile(df,roles,policy)
        required={"value"}|({"time"} if "audit" in operations else set())
        if not required<=set(roles.values()):raise ValueError("Required roles missing")
        selected={c:r for c,r in roles.items() if r in required}
        wid=uuid.uuid4().hex
        item=dict(name=str(name)[:100],roles=selected,operations=list(operations),policy_version=POLICY_VERSION,version=1)
        with sqlite3.connect(self.path) as c:c.execute("INSERT INTO workflows VALUES (?,?)",(wid,js(item)))
        return wid
    def run(self,wid,df,policy,confirmed_mapping=None):
        with sqlite3.connect(self.path) as c: row=c.execute("SELECT payload FROM workflows WHERE id=?",(wid,)).fetchone()
        if not row: return block("Workflow not found")
        w=json.loads(row[0]); roles=w["roles"] if confirmed_mapping is None else confirmed_mapping
        if set(roles.values())!=set(w["roles"].values()) or not policy["local"] or w["policy_version"]!=POLICY_VERSION:
            return block("Policy or confirmed mapping mismatch")
        if not set(roles)<=set(df.columns):
            return dict(block("Schema changed; confirm new column mapping"),status="schema_drift")
        try:
            profile(df,roles,policy)
            col=next(c for c,r in roles.items() if r=="value")
            s=df[col]; v=pd.to_numeric(s,errors="raise")
            out={}
            for op in w["operations"]:
                if op=="mean":
                    m=v.mean();out["mean"]=float(m) if pd.notna(m) and math.isfinite(float(m)) else None
                if op=="missing":out["missing"]=int(s.isna().sum())
                if op=="audit":
                    timecol=next(c for c,r in roles.items() if r=="time")
                    dates=pd.to_datetime(df[timecol],errors="raise")
                    out["audit"]={"missing_value":int(s.isna().sum()),"missing_time":int(dates.isna().sum()),"rows":len(df)}
            return dict(routing="local",workflow_id=wid,local_result=out,remote_calls=0,status="reused")
        except Exception:
            return dict(block("Schema or type incompatible"),status="schema_drift")
