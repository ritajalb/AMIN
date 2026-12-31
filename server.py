import os,json
from pathlib import Path
from amin_model import load_predictor
from api_v8 import make_app
root=Path(__file__).resolve().parent
art=root/'artifacts'
predict,_,_=load_predictor(art,json.loads((art/'training_config.json').read_text()),use_nf4=os.environ.get('AMIN_NF4','1')=='1')
# Default: no external provider. An organization-approved transport may be supplied
# to make_app by the integrator after security review. Do not expose this demo publicly.
app=make_app(predict,root/'local_workflows.sqlite',transport=None)
