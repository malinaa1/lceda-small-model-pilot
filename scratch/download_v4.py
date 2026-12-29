"""下载 Qwen3-VL-4B-Instruct 到本地（走 hf-mirror）。

用法：python scratch/download_v4.py
日志：runs/download_v4.log
"""
import os
import sys
import time

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

TARGET = r"D:\MOD\text\artifacts\base_model_v4"
REPO = "Qwen/Qwen3-VL-4B-Instruct"

# 只要推理必需文件，跳过 .bin/.pt/.gguf 冗余
ALLOW = ["*.json", "*.safetensors", "*.txt", "*.jinja", "*.model", "*.md"]


def main() -> int:
    print(f"[{time.strftime('%H:%M:%S')}] 开始下载 {REPO} → {TARGET}", flush=True)
    print(f"HF_ENDPOINT = {os.environ.get('HF_ENDPOINT')}", flush=True)
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("缺少 huggingface_hub，请先 pip install huggingface_hub", flush=True)
        return 2

    t0 = time.time()
    try:
        path = snapshot_download(
            repo_id=REPO,
            local_dir=TARGET,
            allow_patterns=ALLOW,
            max_workers=4,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"下载失败: {type(exc).__name__}: {exc}", flush=True)
        return 1

    cost = time.time() - t0
    print(f"[{time.strftime('%H:%M:%S')}] 完成，耗时 {cost/60:.1f} 分钟", flush=True)
    print(f"路径: {path}", flush=True)
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    print(f"总大小: {total/1e9:.2f} GB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
