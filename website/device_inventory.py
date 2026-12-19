"""List visible accelerators without importing PyTorch in the web server."""
import csv
import json
import os
import subprocess
import sys


def _visible(cards, mask):
    # Workers use CUDA_DEVICE_ORDER=PCI_BUS_ID before applying the same mask.
    cards.sort(key=lambda row: row[0])
    if mask is None:
        return cards
    selected = []
    for item in mask.split(","):
        token = item.strip()
        if token in ("", "-1"):
            break
        if token.isdecimal() and int(token) < len(cards):
            card = cards[int(token)]
        elif token.startswith("GPU-"):
            matches = [row for row in cards if row[1].startswith(token)]
            if len(matches) != 1:
                raise ValueError("Unknown or ambiguous GPU UUID")
            card = matches[0]
        else:
            break  # CUDA stops enumerating at an invalid ordinal.
        if card in selected:
            raise ValueError("Duplicate GPU")
        selected.append(card)
    return selected


def detect(torch, cards=None):
    """Probe the worker's own PyTorch build, including Apple MPS."""
    gpus = []
    if torch.cuda.is_available():
        count = torch.cuda.device_count()
        if cards and len(cards) == count:
            # Use the driver statistics without creating a context on each card.
            return {"gpus": cards, "mps": False}
        for index in range(count):
            free, total = torch.cuda.mem_get_info(index)
            gpus.append(dict(index=index, name=torch.cuda.get_device_name(index),
                             memory_free_mb=free // 2**20, memory_total_mb=total // 2**20,
                             memory_used_mb=(total - free) // 2**20))
    if cards and not gpus:
        return {"gpus": [], "mps": False, "warning": "cuda_unavailable"}
    mps = getattr(torch.backends, "mps", None)
    return {"gpus": gpus, "mps": bool(mps and mps.is_available())}


def _torch_inventory(cards=None):
    # Exit after probing so that the dispatcher never holds an accelerator context.
    proc = subprocess.run(
        [sys.executable, __file__], input=json.dumps(cards).encode("ascii"),
        capture_output=True, check=True, timeout=25,
        env={**os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID"},
    )
    return json.loads(proc.stdout)


def inventory():
    try:
        # CUDA masks do not disable Apple GPUs.
        if sys.platform == "darwin":
            return _torch_inventory()
        mask = os.getenv("CUDA_VISIBLE_DEVICES")
        if mask in ("", "-1"):
            return {"gpus": [], "mps": False}
        try:
            cards = _nvidia_inventory(mask)
        except (FileNotFoundError, subprocess.CalledProcessError):
            # A missing nvidia-smi is normal on CPU-only hosts. CUDA may also
            # be available without this utility on PATH (e.g. on Windows).
            cards = None
        return _torch_inventory(cards)
    except (OSError, subprocess.SubprocessError, ValueError, csv.Error, IndexError):
        return {"gpus": [], "mps": False, "warning": "probe_failed"}


def _nvidia_inventory(mask):
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=pci.bus_id,uuid,name,memory.free,memory.total",
         "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=True, timeout=5,
    )
    cards = list(csv.reader(result.stdout.splitlines(), skipinitialspace=True))
    gpus = []
    for index, (_, _, name, free, total) in enumerate(_visible(cards, mask)):
        free = int(free) if free.isdecimal() else None
        total = int(total) if total.isdecimal() else None
        used = total - free if free is not None and total is not None else None
        gpus.append(dict(index=index, name=name, memory_free_mb=free,
                         memory_total_mb=total, memory_used_mb=used))
    return gpus


if __name__ == "__main__":
    import torch

    print(json.dumps(detect(torch, json.load(sys.stdin.buffer))))
