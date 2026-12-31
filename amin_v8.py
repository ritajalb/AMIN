"""AMIN V8: confirmed intent + independent policy + bounded repair.
The V6 model proposes, but does not authorize egress. No generated code executes.
"""
from __future__ import annotations
import copy, hashlib, json, re, secrets, threading, time
from typing import Any, TypedDict
import pandas as pd
from amin_runtime import SPEC, expected, parse, js
from amin_system import DEFAULT_POLICY, profile, model_input, canonical_prompt, local_value, block, WorkflowRegistry, MAX_ROWS, MAX_COLS
from langgraph.graph import START, END, StateGraph

POLICY_VERSION="v8-demo-1"
IDENTIFIER=re.compile(r"(^|[^a-z0-9])(id|name|email|phone|mobile|ssn|passport|password|secret|token|iban|account|address|nationalid)([^a-z0-9]|$)|هوية|هويه|الاسم|اسم|جوال|هاتف|بريد|سر[ىي]|كلمة.?مرور",re.I)

def role_suggestions(df):
    """Non-authoritative suggestions. Never apply without confirmation."""
    out={}
    for c in df.columns:
        label=str(c)
        if IDENTIFIER.search(label):out[label]={"suggestion":"private","reason":"identifier-like header"}
        elif re.search(r"date|timestamp|time|تاريخ|وقت",label,re.I):out[label]={"suggestion":"time","reason":"header hint"}
        elif pd.api.types.is_numeric_dtype(df[c]):out[label]={"suggestion":"value_or_feature","reason":"numeric dtype; operator chooses"}
        else:out[label]={"suggestion":"private","reason":"not independently classified"}
    return out

def trusted_input(df,req,roles,policy):
    a,x=model_input(df,req,roles,policy)
    if any(IDENTIFIER.search(c) for c in roles):
        raise ValueError("Identifier-like header cannot be mapped to an exposed role in this demo")
    return a,x

def policy_key(policy):
    return hashlib.sha256(js({"policy":policy,"version":POLICY_VERSION}).encode()).hexdigest()

def no_send(reason, route="block", **extra):
    return dict(routing=route,abstraction="none",selected_columns=[],safe_prompt=None,reason=reason,**extra)

class State(TypedDict,total=False):
    df: Any
    request:str
    roles:dict
    policy:dict
    intent:Any
    result:dict
    aliases:dict
    x:dict
    plan:dict
    raw:Any
    trace:list[str]
    model_calls:int

def make_preview_graph(predict=None, repair=True):
    """predict=None is the rule-only baseline using identical confirmed intent."""
    def step(s,name,**kw):return dict(trace=s.get("trace",[])+[name],**kw)
    def prof(s):
        try:
            aliases,x=trusted_input(s["df"],s["request"],s["roles"],s["policy"])
            return step(s,"profile",aliases=aliases,x=x)
        except Exception:
            return step(s,"profile_rejected",result=no_send("Invalid input, policy or sensitive role mapping"))
    def confirm(s):
        if s.get("intent") not in SPEC:
            return step(s,"clarification",result=no_send("Confirm the intended supported task and column roles",route="clarify",status="needs_confirmation",supported_intents=list(SPEC)))
        a=expected(s["x"],s["intent"])
        if a["routing"]=="block":
            return step(s,"policy_denied",result=dict(a,safe_prompt=None,reason="Trusted policy or required roles prohibit this task",plan_source="policy"))
        return step(s,"confirmed",plan=a)
    def propose(s):
        if predict is None:return step(s,"rules_only")
        try:
            raw=predict(s["x"])
            return step(s,"model_proposal",raw=raw,model_calls=1)
        except Exception:
            return step(s,"model_failed",raw=None,model_calls=1)
    def validate(s):
        a=s["plan"]; raw=parse(s.get("raw"))
        if predict is None: source="rules_only"
        elif raw==a:source="model"
        elif repair:source="rule_recovery"
        else:return step(s,"validation_failed",result=no_send("Model proposal not authorized",plan_source="rejected"))
        # Even recovered plans follow only the confirmed request and policy, never model-supplied text.
        if a!=expected(s["x"],s["intent"]):return step(s,"policy_failed",result=no_send("Policy mismatch"))
        out=dict(a,excluded_columns=[k for k in s["x"]["columns"] if k not in a["selected_columns"]],
                safe_prompt=None,plan_source=source)
        return step(s,"independent_validator:"+source,result=out)
    def local(s):
        try:return step(s,"local_execution",result=dict(s["result"],operation=s["intent"],local_result=local_value(s["df"],s["aliases"],s["plan"])))
        except Exception:return step(s,"local_failed",result=no_send("Local execution failed"))
    def compile_(s):
        try:
            p=canonical_prompt(s["x"],s["plan"],s["df"],s["aliases"])
            if not p or s["plan"]!=expected(s["x"],s["intent"]):raise ValueError("Rejected")
            return step(s,"compile:"+s["plan"]["abstraction"],result=dict(s["result"],safe_prompt=p,status="awaiting_approval"))
        except Exception:return step(s,"compile_failed",result=no_send("Prompt compilation failed"))
    g=StateGraph(State)
    for name,fn in [("profile",prof),("confirm",confirm),("propose",propose),("validate",validate),("local",local),("compile",compile_)]:g.add_node(name,fn)
    g.add_edge(START,"profile")
    g.add_conditional_edges("profile",lambda s:"end" if "result" in s else "confirm",{"end":END,"confirm":"confirm"})
    g.add_conditional_edges("confirm",lambda s:"end" if "result" in s else "propose",{"end":END,"propose":"propose"})
    g.add_edge("propose","validate")
    g.add_conditional_edges("validate",lambda s:s["result"]["routing"],{"block":END,"local":"local","external":"compile"})
    g.add_edge("local",END);g.add_edge("compile",END)
    return g.compile()

class ApprovalState(TypedDict,total=False):
    record:dict
    policy:dict
    result:dict
    trace:list[str]
    calls:int

def make_egress_graph(transport=None):
    def verify(s):
        r=s["record"]; out=copy.deepcopy(r["out"])
        try:
            if policy_key(s["policy"])!=r["policy_key"]:raise ValueError("Policy changed")
            aliases,x=trusted_input(r["df"],r["request"],r["roles"],s["policy"])
            a=expected(x,r["intent"])
            if a["routing"]!="external" or any(out.get(k)!=a[k] for k in a):raise ValueError("Plan changed")
            prompt=canonical_prompt(x,a,r["df"],aliases)
            if not prompt or prompt!=out.get("safe_prompt"):raise ValueError("Payload changed")
            return {"result":dict(out,status="approved"),"trace":["revalidate_approved_payload"]}
        except Exception:
            return {"result":no_send("Approval invalid after policy or payload change"),"trace":["egress_rejected"]}
    def send(s):
        out=dict(s["result"])
        if transport is None:return {"result":dict(out,status="external_disabled",external_response=None),"calls":0,"trace":s["trace"]+["provider_disabled"]}
        try:
            answer=transport(out["safe_prompt"])
            if isinstance(answer,str):answer={"text":answer}
            if not isinstance(answer,dict) or not isinstance(answer.get("text"),str) or not answer["text"].strip():raise ValueError("Bad response")
            usage=answer.get("usage",{})
            usage={k:usage[k] for k in ("prompt_tokens","completion_tokens","total_tokens") if type(usage.get(k)) is int} if isinstance(usage,dict) else {}
            out.update(status="review_required",external_response=answer["text"][:16000],provider_usage=usage,code_executed=False)
        except Exception:
            out.update(status="external_error",external_response=None,code_executed=False)
        return {"result":out,"calls":1,"trace":s["trace"]+["provider","local_review_no_execution"]}
    g=StateGraph(ApprovalState)
    g.add_node("verify",verify);g.add_node("send",send);g.add_edge(START,"verify")
    g.add_conditional_edges("verify",lambda s:"send" if s["result"].get("status")=="approved" else "end",{"send":"send","end":END})
    g.add_edge("send",END)
    return g.compile()

class Session:
    """Private demo, in-memory one-time approvals. Never export pending data."""
    def __init__(self,predict=None,transport=None,repair=True,ttl=300,max_pending=10):
        self.preview_graph=make_preview_graph(predict,repair)
        self.egress_graph=make_egress_graph(transport)
        self.pending={};self.lock=threading.RLock();self.ttl=ttl;self.max_pending=max_pending
    def preview(self,df,request,roles,intent,policy=None):
        p=copy.deepcopy(DEFAULT_POLICY if policy is None else policy)
        t=time.perf_counter()
        # Snapshot inputs so mutable caller state cannot alter approval later.
        d=df.copy(deep=True) if isinstance(df,pd.DataFrame) else df
        r=copy.deepcopy(roles)
        s=self.preview_graph.invoke(dict(df=d,request=request,roles=r,intent=intent,policy=p,trace=[],model_calls=0))
        out=dict(s["result"],trace=s["trace"],model_calls=s.get("model_calls",0),remote_calls=0,preview_ms=(time.perf_counter()-t)*1000)
        if out["routing"]=="external":
            with self.lock:
                now=time.monotonic()
                for k in list(self.pending):
                    if self.pending[k]["expires"]<=now:self.pending.pop(k)
                if len(self.pending)>=self.max_pending:return no_send("Pending review queue full")
                token=secrets.token_urlsafe(24)
                self.pending[token]=dict(out=copy.deepcopy(out),policy_key=policy_key(p),expires=now+self.ttl,df=d,request=request,roles=r,intent=intent)
                out["preview_id"]=token
        return out
    def approve(self,preview_id,policy=None):
        t=time.perf_counter()
        p=copy.deepcopy(DEFAULT_POLICY if policy is None else policy)
        with self.lock:r=self.pending.pop(preview_id,None)
        if not r or r["expires"]<=time.monotonic():return no_send("Expired, invalid or already used approval",remote_calls=0)
        s=self.egress_graph.invoke(dict(record=r,policy=p,trace=[],calls=0))
        return dict(s["result"],trace=r["out"]["trace"]+s["trace"],model_calls=0,remote_calls=s["calls"],approval_ms=(time.perf_counter()-t)*1000)
    def cancel(self,preview_id):
        with self.lock:return self.pending.pop(preview_id,None) is not None
