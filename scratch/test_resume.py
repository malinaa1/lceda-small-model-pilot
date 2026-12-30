# 复现续训路径显存占用：load_model -> load_adapter -> 一步 forward/backward 看显存
import os, sys, json
sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
os.environ.setdefault("LCEDA_ADAPTER", r"D:\MOD\LCEDA-PILOT\artifacts\lceda_adapter_v9")
import torch
import train_lceda_v4 as T

def mem(tag):
    torch.cuda.synchronize()
    print(f"{tag}: alloc={torch.cuda.memory_allocated()/2**30:.2f}G reserved={torch.cuda.memory_reserved()/2**30:.2f}G", flush=True)

model, proc = T.load_model(); mem("after load_model")
from safetensors.torch import load_file
from peft import set_peft_model_state_dict
sd = load_file(str(T.ADAPTER_DIR / "adapter_model.safetensors"))
res = set_peft_model_state_dict(model, sd)
print("set_peft_model_state_dict:", res, flush=True)
torch.cuda.empty_cache(); mem("after load_sd")
model.train()
rows = T.load_samples()
enc, _, _ = T.encode(proc, rows[50]); mem("after encode")
out = model(**enc); loss = out.loss
loss.backward(); mem("after backward")
print("loss", float(loss)); 
