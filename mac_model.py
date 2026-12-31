"""Local Apple Silicon inference with the unmodified AMIN PEFT adapter."""
import hashlib
import json
import os
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", USE_TF="0",
                  USE_TORCH="0", USE_FLAX="0", TOKENIZERS_PARALLELISM="false")
from amin_runtime import messages

ADAPTER = Path(__file__).parent / "artifacts/selected_adapter"
BASE = Path.home() / ".cache/huggingface/hub/models--mlx-community--Qwen2.5-1.5B-Instruct-4bit/snapshots/8b403126fc14f14cfc99bb4cfa72ecbc129ea677"
CHECKSUM = "ea9b592abc0e5dfc9f0d12b40e7fb60b4eb37d89eaf56b639194400fcd8b7e0d"


def load_mac():
    import mlx.core as mx
    from mlx_lm.utils import load_model
    from mlx_lm.tuner.lora import LoRALinear
    from mlx_lm.generate import generate_step
    from transformers import AutoTokenizer

    path = ADAPTER / "adapter_model.safetensors"
    if hashlib.sha256(path.read_bytes()).hexdigest() != CHECKSUM:
        raise ValueError("Unexpected AMIN adapter checksum")
    config = json.loads((ADAPTER / "adapter_config.json").read_text())
    model, base_config = load_model(Path(os.environ.get("AMIN_MLX_BASE", BASE)))
    if (base_config["model_type"] != "qwen2" or len(model.layers) != 28
            or base_config["quantization"]["bits"] != 4):
        raise ValueError("Expected MLX Qwen2.5 1.5B 4-bit")
    weights = mx.load(str(path))
    rank = config["r"]
    for index, layer in enumerate(model.layers):
        for name in config["target_modules"]:
            prefix = f"base_model.model.model.layers.{index}.self_attn.{name}."
            projection = getattr(layer.self_attn, name)
            updated = LoRALinear.from_base(projection, r=rank, scale=config["lora_alpha"]/rank)
            # PEFT uses B @ A applied to column vectors. MLX applies x @ A.T @ B.T.
            a = weights.pop(prefix + "lora_A.weight").T
            b = weights.pop(prefix + "lora_B.weight").T
            if a.shape != updated.lora_a.shape or b.shape != updated.lora_b.shape:
                raise ValueError("Adapter shape mismatch")
            updated.lora_a, updated.lora_b = a, b
            setattr(layer.self_attn, name, updated)
    if weights:
        raise ValueError("Unused adapter tensors")
    model.eval()
    mx.eval(model.parameters())
    tok = AutoTokenizer.from_pretrained(ADAPTER, local_files_only=True, trust_remote_code=False)

    def predict(x):
        ids = tok.apply_chat_template(messages(x), add_generation_prompt=True)
        if len(ids) > 1024:
            raise ValueError("Input over 1024 tokens")
        result = []
        for token, _ in generate_step(mx.array(ids), model, max_tokens=96):
            if token in (tok.eos_token_id, tok.pad_token_id):
                break
            result.append(token)
        return tok.decode(result, skip_special_tokens=True)
    return predict


if __name__ == "__main__":
    from delivery_eval import run
    forecast = load_mac()
    table, stats, _ = run(forecast)
    print(json.dumps(stats, indent=2))
    if not table.raw_intent.notna().any() or stats["confirmed_contract_success"] != 1:
        raise RuntimeError("Local verification failed")
    dest = Path(__file__).parent / "mac_results"
    dest.mkdir(exist_ok=True)
    table.to_csv(dest / "cases.csv", index=False)
    (dest / "summary.json").write_text(json.dumps(stats, indent=2))
