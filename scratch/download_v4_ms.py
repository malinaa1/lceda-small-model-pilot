"""从 ModelScope 下载 Qwen3-VL-4B-Instruct（国内速度明显优于 hf-mirror）。

用法：python scratch/download_v4_ms.py
日志：runs/download_v4_ms.log
"""
import os
import sys
import time

TARGET = r"D:\MOD\text\artifacts\base_model_v4"
REPO = "Qwen/Qwen3-VL-4B-Instruct"

# 只下推理必需件，跳过 onnx / gguf / 原始 bin 等冗余
ALLOW = [
    "*.json", "*.safetensors", "*.txt", "*.jinja", "*.model", "*.md",
    "*.py", "*.yaml",
]


def main() -> int:
    print(f"[{time.strftime('%H:%M:%S')}] ModelScope 下载 {REPO} → {TARGET}", flush=True)
    try:
        from modelscope import snapshot_download
    except ImportError:
        print("缺少 modelscope", flush=True)
        return 2

    t0 = time.time()
    try:
        path = snapshot_download(
            REPO,
            local_dir=TARGET,
            allow_patterns=ALLOW,
            revision="master",
        )
    except Exception as exc:  # noqa: BLE001
        print(f"下载失败: {type(exc).__name__}: {exc}", flush=True)
        return 1

    print(f"[{time.strftime('%H:%M:%S')}] 完成，耗时 {(time.time()-t0)/60:.1f} 分钟", flush=True)
    print(f"路径: {path}", flush=True)
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            total += os.path.getsize(os.path.join(root, f))
    print(f"总大小: {total/1e9:.2f} GB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
