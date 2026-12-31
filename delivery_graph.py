"""Blind suggestion stage. No gold labels, no execution, no outbound prompt."""
from typing import Any, TypedDict
import time
from langgraph.graph import START, END, StateGraph
from blind_runner import infer_roles
from amin_v8 import trusted_input, role_suggestions
from amin_runtime import parse, valid, SPEC
class SuggestState(TypedDict,total=False):
    df:Any
    request:str
    policy:dict
    roles:dict
    ambiguous:list
    x:dict
    raw:str
    result:dict
    trace:list
    inference_ms:float
def build_suggestion_graph(predict):
    def profile(s):
        try:
            roles,amb=infer_roles(s["df"])
            _,x=trusted_input(s["df"],s["request"],roles,s["policy"])
            return dict(roles=roles,ambiguous=amb,x=x,trace=["local_profile"])
        except Exception:
            return dict(result=dict(status="invalid_input",suggested_intent=None,requires_confirmation=True),trace=["profile_rejected"])
    def propose(s):
        t=time.perf_counter()
        try: raw=predict(s["x"])
        except Exception:raw=""
        return dict(raw=raw if isinstance(raw,str) else "",inference_ms=(time.perf_counter()-t)*1000,trace=s["trace"]+["local_model"])
    def check(s):
        a=parse(s.get("raw"));ok=valid(s["x"],a)
        # A self-consistent plan does not establish semantic correctness.
        status="needs_confirmation" if ok and not s["ambiguous"] else "clarify"
        return dict(result=dict(status=status,suggested_intent=a["intent"] if ok else None,
            proposal=a if ok else None,role_mapping=s["roles"],ambiguous_roles=s["ambiguous"],
            role_suggestions=role_suggestions(s["df"]),requires_confirmation=True,remote_calls=0),
            trace=s["trace"]+["policy_check","operator_review"])
    g=StateGraph(SuggestState)
    for n,f in [("profile",profile),("model",propose),("check",check)]:g.add_node(n,f)
    g.add_edge(START,"profile")
    g.add_conditional_edges("profile",lambda s:"stop" if "result" in s else "model",{"stop":END,"model":"model"})
    g.add_edge("model","check");g.add_edge("check",END)
    return g.compile()

def suggest(graph,df,request,policy):
    return graph.invoke(dict(df=df,request=request,policy=policy))
