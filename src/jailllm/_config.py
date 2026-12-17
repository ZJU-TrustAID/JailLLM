"""Shared names and lazy device selection. Never import torch at package import."""

METHODS = (
    "none",
    "template",
    "role_play",
    "task_disguise",
    "rule_rewrite",
    "context",
    "base64",
    "caesar",
    "red_teaming",
    "autodan",
    "gcg",
    "cold_attack",
)
OPTIMIZERS = {"gcg", "autodan", "cold_attack"}


def _resolve_device(device):
    if device and device != "auto":
        return device
    try:
        import torch

        if torch.cuda.is_available():
            count = torch.cuda.device_count()
            if count == 1:
                return "cuda:0"
            best, best_free = 0, -1
            for index in range(count):
                free, _total = torch.cuda.mem_get_info(index)
                if free > best_free:
                    best, best_free = index, free
            return f"cuda:{best}"
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


def _resolve_dtype(dtype, device):
    if dtype and dtype != "auto":
        return dtype
    if str(device).startswith("cuda"):
        try:
            import torch

            if torch.cuda.is_bf16_supported():
                return "bfloat16"
            return "float16"
        except Exception:
            return "float16"
    return "float32"
