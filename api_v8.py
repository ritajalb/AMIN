"""Private single-process demo API. No public tunnel, no production auth."""
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field
from io import StringIO
import threading, csv as csvlib, sqlite3, json
import pandas as pd
from amin_runtime import parse,SPEC
from amin_v8 import IDENTIFIER,Session,role_suggestions,trusted_input,DEFAULT_POLICY
from amin_system import WorkflowRegistry,MAX_ROWS,MAX_COLS
from delivery_graph import build_suggestion_graph,suggest

class CSVInput(BaseModel):
    csv:str=Field(max_length=2_000_000)

class Suggest(CSVInput):
    request:str=Field(max_length=1800)

class Preview(CSVInput):
    request:str=Field(max_length=1800)
    roles:dict[str,str]
    confirmed_intent:str|None=None
    confirmed:bool=False

class Approval(BaseModel):
    preview_id:str=Field(max_length=100)

class SaveWorkflow(CSVInput):
    name:str=Field(max_length=100)
    roles:dict[str,str]
    operations:list[str]
    approved:bool=False

class RunWorkflow(CSVInput):
    confirmed_mapping:dict[str,str]|None=None

def make_app(predict,registry_path="workflows.sqlite",policy=None,transport=None,*,preview_only=False):
    app=FastAPI(title="AMIN V8",version="8.0")
    trusted=DEFAULT_POLICY if policy is None else policy
    session=Session(predict,transport);registry=WorkflowRegistry(registry_path)
    mutex=threading.RLock()
    suggestions=build_suggestion_graph(predict)
    def frame(csv):
        try:
            csv=csv.removeprefix("\ufeff")
            header=next(csvlib.reader(StringIO(csv), strict=True))
            if ("\x00" in csv or len(header)>MAX_COLS or len(set(header))!=len(header)
                or not all(h.strip() and len(h)<=250 for h in header)):
                raise ValueError()
            reader=csvlib.reader(StringIO(csv), strict=True)
            for index, row in enumerate(reader):
                if index>MAX_ROWS or (row and len(row)!=len(header)): raise ValueError()
            d=pd.read_csv(StringIO(csv),nrows=MAX_ROWS+1)
            if d.empty or len(d)>MAX_ROWS or len(d.columns)>MAX_COLS:raise ValueError()
            return d
        except Exception:raise HTTPException(400,"Invalid or over-limit CSV")
    @app.post("/columns")
    def columns(b:CSVInput):
        d=frame(b.csv)
        return dict(rows=len(d),columns=[dict(name=c,alias=f"c{i}",protected=bool(IDENTIFIER.search(c)))
                                       for i,c in enumerate(d.columns)])
    @app.get("/workflows")
    def workflows():
        with sqlite3.connect(registry.path) as c:
            return [dict(id=wid,**json.loads(payload)) for wid,payload in
                    c.execute("SELECT id,payload FROM workflows ORDER BY rowid DESC")]
    @app.get("/health")
    def health():return {"status":"ok","mode":"private_demo","provider_enabled":transport is not None}
    @app.post("/roles/suggest")
    def suggest_roles(b:CSVInput):return {"suggestions":role_suggestions(frame(b.csv)),"requires_confirmation":True}
    @app.post("/intent/suggest")
    def suggest_intent(b:Preview):
        # Label proposal only. Never grants authorization; client must separately confirm.
        with mutex:
            try:
                _,x=trusted_input(frame(b.csv),b.request,b.roles,trusted)
                a=parse(predict(x)) if predict else None
                label=a.get("intent") if isinstance(a,dict) else None
                return {"suggested_intent":label if label in SPEC else None,"requires_confirmation":True}
            except Exception:return {"suggested_intent":None,"requires_confirmation":True}
    @app.post("/suggest")
    def propose(b:Suggest):
        with mutex:
            s=suggest(suggestions,frame(b.csv),b.request,trusted)
            return dict(s["result"],trace=s["trace"])
    @app.post("/preview")
    def preview(b:Preview):
        with mutex:
            out=session.preview(frame(b.csv),b.request,b.roles,b.confirmed_intent if b.confirmed else None,trusted)
            if preview_only and "preview_id" in out:
                session.cancel(out.pop("preview_id"))
                out["status"]="external_disabled"
            return out
    @app.post("/approve")
    def approve(b:Approval):
        if preview_only:raise HTTPException(403,"External provider disabled")
        with mutex:
            result=session.approve(b.preview_id,trusted)
            if result["routing"]=="block":raise HTTPException(409,"Approval invalid or policy changed")
            return result
    @app.delete("/preview/{preview_id}")
    def cancel(preview_id:str):
        with mutex:return {"cancelled":session.cancel(preview_id)}
    @app.post("/workflows")
    def save(b:SaveWorkflow):
        with mutex:
            try:
                d=frame(b.csv);trusted_input(d,"save approved workflow",b.roles,trusted)
                return {"workflow_id":registry.save(b.name,d,b.roles,b.operations,trusted,approved=b.approved)}
            except HTTPException:raise
            except Exception:raise HTTPException(400,"Workflow approval, schema or policy invalid")
    @app.post("/workflows/{workflow_id}/run")
    def run(workflow_id:str,b:RunWorkflow):
        with mutex:
            d=frame(b.csv)
            if b.confirmed_mapping is not None:
                try:trusted_input(d,"run approved workflow",b.confirmed_mapping,trusted)
                except Exception:raise HTTPException(400,"Invalid confirmed mapping")
            return registry.run(workflow_id,d,trusted,b.confirmed_mapping)
    return app
