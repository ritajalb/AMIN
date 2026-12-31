"""Offline integration checks. No real user files, browser, GPU, or provider needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient

from local_app import build, ROOT
from delivery_cases import cases
from delivery_tests import tests


def check():
    with TemporaryDirectory() as directory:
        db = Path(directory) / "demo.sqlite"
        app = build(lambda x: "malformed", db)
        with TestClient(app,base_url="http://127.0.0.1:8000",headers={"x-amin":"local"}) as c:
            assert c.get("/health").json()["provider_enabled"] is False
            assert c.get("/",headers={"Host":"invalid.example"}).status_code == 403
            assert c.post("/columns",headers={"Origin":"https://other.example"},json={}).status_code == 403
            assert c.post("/approve",json={"preview_id":"invalid"}).status_code==403
            assert not any("connection" in r.path for r in app.routes)
            for text in ("","x,x\n1,2","x,y\n1,2,3",",y\n1,2","x,y\n1","x\n"+"1\n"*100001,
                         ",".join("c"+str(i) for i in range(41))+"\n"+"1,"*40+"1"):
                assert c.post("/columns",json={"csv":text}).status_code == 400
            for case in cases():
                if case["condition"].startswith("no_") and case["condition"]!="no_time":
                    continue  # test-only policy changes are evaluated separately by delivery_eval
                b=dict(csv=case["df"].to_csv(index=False), request=case["request"],
                       roles=case["roles"], confirmed_intent=case["intent"], confirmed=True)
                out=c.post("/preview",json=b).json()
                assert out["routing"]==case["route"] and not out.get("remote_calls")
                assert "preview_id" not in out
                if out["routing"]=="external":
                    assert out["status"]=="external_disabled"
                    assert not any(v in out["safe_prompt"] for v in ("CANARY","person_name","2031-03-"))
            demo=(ROOT/"site/demo.csv").read_text()
            payload=dict(csv=demo,roles={"measurement":"value"},request="average",
                         confirmed_intent="mean")
            assert c.post("/preview",json=payload).json()["routing"]=="clarify"
            assert c.post("/preview",json=dict(payload,confirmed=True)).json()["local_result"]==55
            assert c.post("/preview",json=dict(payload,roles={"person_name":"group"},confirmed=True)).json()["routing"]=="block"
            w=dict(csv=demo,roles=payload["roles"],name="recurring",operations=["mean","missing"])
            assert c.post("/workflows",json=w).status_code==400
            wid=c.post("/workflows",json=dict(w,approved=True)).json()["workflow_id"]
            assert c.get("/workflows").json()[0]["id"]==wid and b"2026-01-01" not in db.read_bytes()
            path=f"/workflows/{wid}/run"
            assert c.post(path,json={"csv":demo}).json()["local_result"]=={"mean":55,"missing":2}
            drift={"csv":"قراءة,اسم\n5,A\n7,B\n"}
            assert c.post(path,json=drift).json()["status"]=="schema_drift"
            assert c.post(path,json=dict(drift,confirmed_mapping={"اسم":"value"})).status_code==400
            assert c.post(path,json=dict(drift,confirmed_mapping={"قراءة":"value"})).json()["local_result"]["mean"]==6
    print("Local checks PASS")


if __name__=="__main__":
    check()
    print(tests())
