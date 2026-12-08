"""Copy of the trained adapter with every lora_b set to 0: the LoRA delta (B @ A) is exactly
zero, so fusing it yields the base model through the identical fuse path."""

import sys
import mlx.core as mx

src, dst = sys.argv[1], sys.argv[2]
weights = mx.load(src)
zeroed = {
    k: (mx.zeros_like(v) if k.endswith("lora_b") else v) for k, v in weights.items()
}
print(
    sum(k.endswith("lora_b") for k in weights),
    "lora_b zeroed of",
    len(weights),
    "tensors",
)
mx.save_safetensors(dst, zeroed)
