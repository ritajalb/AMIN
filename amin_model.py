"""Load exactly the V6 selected adapter; no training."""
import os
os.environ.update(USE_TF="0",USE_TORCH="1",USE_FLAX="0",LANGSMITH_TRACING="false",LANGCHAIN_TRACING_V2="false")
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer,BitsAndBytesConfig
from peft import PeftModel
from amin_runtime import messages
def load_predictor(root, config, use_nf4=True):
    from pathlib import Path
    root=Path(root)
    if not torch.cuda.is_available():
        raise RuntimeError("Select T4 GPU in Colab")
    tok=AutoTokenizer.from_pretrained(root/"selected_adapter",local_files_only=True)
    dtype=torch.float16
    kwargs=dict(torch_dtype=dtype,device_map={"":0},trust_remote_code=False)
    if use_nf4:
        q=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",bnb_4bit_compute_dtype=dtype)
        kwargs["quantization_config"]=q
    base=AutoModelForCausalLM.from_pretrained(config["base"],**kwargs)
    model=PeftModel.from_pretrained(base,root/"selected_adapter",is_trainable=False).eval()
    for key in ("temperature","top_p","top_k"):
        setattr(model.generation_config,key,None)
    @torch.inference_mode()
    def predict(x):
        ids=tok.apply_chat_template(messages(x),add_generation_prompt=True,return_tensors="pt").to("cuda")
        if ids.shape[1]>1024:raise ValueError("Input over 1024 tokens")
        y=model.generate(ids,attention_mask=torch.ones_like(ids),do_sample=False,max_new_tokens=96,pad_token_id=tok.pad_token_id,use_cache=True)
        return tok.decode(y[0,ids.shape[1]:],skip_special_tokens=True)
    return predict,tok,model
