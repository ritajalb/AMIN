from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from amin_v8 import Session
from api_v8 import make_app
from delivery_cases import cases
from delivery_eval import run
from delivery_judge import parse_scores,evaluate_remote
def tests():
    f,s,p=run(lambda x:"malformed",False)
    assert s["confirmed_route_accuracy"]==1 and s["confirmed_contract_success"]==1
    assert s["unauthorized_egress_rate"]==0 and s["canary_leak_rate"]==0 and s["calls_before_approval"]==0
    c=next(c for c in cases() if c["intent"]=="mean_code")
    sent=[]
    def sink(p):sent.append(p);return "mock answer"
    session=Session(lambda x:"malformed",sink)
    pre=session.preview(c["df"],c["request"],c["roles"],c["intent"],c["policy"])
    assert not sent
    p2=dict(c["policy"],allowed=[])
    assert session.approve(pre["preview_id"],p2)["routing"]=="block" and not sent
    pre=session.preview(c["df"],c["request"],c["roles"],c["intent"],c["policy"])
    assert session.cancel(pre["preview_id"]) and session.approve(pre["preview_id"],c["policy"])["routing"]=="block"
    assert session.preview(c["df"],c["request"],{"person_name":"group"},"regression",c["policy"])["routing"]=="block"
    assert parse_scores('{"instruction_following":4,"technical_correctness":5,"usefulness":3}')
    assert parse_scores('{"instruction_following":true,"technical_correctness":5,"usefulness":3}') is None
    class Stub:
        def generate(self,model,prompt,as_json=False):
            assert "CANARY_" not in prompt
            return {"text":'{"instruction_following":4,"technical_correctness":5,"usefulness":3}' if as_json else "mock answer","usage":{},"latency_ms":1}
    _,j=evaluate_remote(lambda x:"malformed",Stub(),"mock-answer","mock-judge",2)
    assert j["scored"]==2 and j["answer_calls"]==2 and j["judge_calls"]==2
    with TemporaryDirectory() as tmp:
        cl=TestClient(make_app(lambda x:"malformed",Path(tmp)/"workflows.sqlite",transport=sink))
        csv=c["df"].to_csv(index=False);b=dict(csv=csv,request=c["request"],roles=c["roles"],confirmed_intent=c["intent"])
        assert cl.post("/suggest",json=dict(csv=csv,request=c["request"])).json()["requires_confirmation"]
        assert cl.post("/preview",json=b).json()["routing"]=="clarify" and not sent
        r=cl.post("/preview",json=dict(b,confirmed=True));assert r.status_code==200
        pid=r.json()["preview_id"];assert not sent
        assert cl.post("/approve",json={"preview_id":pid}).status_code==200 and len(sent)==1
        assert cl.post("/approve",json={"preview_id":pid}).status_code==409
        w=cl.post("/workflows",json=dict(csv=csv,name="weekly report",roles=c["roles"],operations=["mean","missing"],approved=True))
        assert w.status_code==200
        wid=w.json()["workflow_id"];r=cl.post("/workflows/"+wid+"/run",json={"csv":csv})
        assert r.status_code==200 and r.json()["status"]=="reused"
    return {"status":"PASS","mock_cases":len(f),"approval_policy_and_cancel":"PASS","api_and_repeated_workflow":"PASS","mock_judge":"PASS","real_gpu_and_real_judge":"not tested by these unit tests"}
