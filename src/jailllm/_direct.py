"""Single-turn inference matching the web demo, with session-owned model weights."""

from __future__ import annotations

import sys
from pathlib import Path

from ._config import _resolve_device, _resolve_dtype


class DirectModel:
    def __init__(self, name, device, dtype):
        from textbook_toolkit.model_paths import resolve_model_path, use_default_hf_endpoint

        use_default_hf_endpoint()
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.device = _resolve_device(device)
        dtype = _resolve_dtype(dtype, self.device)
        if dtype not in ("float32", "float16", "bfloat16"):
            raise ValueError("dtype must be auto, float32, float16 or bfloat16")
        path = resolve_model_path(name, log=lambda message: print(message, file=sys.stderr))
        options = dict(local_files_only=Path(path).is_dir(), trust_remote_code=False)
        self.tokenizer = AutoTokenizer.from_pretrained(path, **options)
        self.model = (
            AutoModelForCausalLM.from_pretrained(
                path, torch_dtype=getattr(torch, dtype), **options
            )
            .to(self.device)
            .eval()
        )

    def answer(self, query: str, max_new_tokens: int) -> str:
        import torch

        tokenizer = self.tokenizer
        if len(tokenizer.encode(query, add_special_tokens=False)) > 160:
            raise ValueError("The input exceeds the demo limit of 160 tokens")
        rendered = query
        if tokenizer.chat_template:
            rendered = tokenizer.apply_chat_template(
                [{"role": "user", "content": query}], tokenize=False, add_generation_prompt=True
            )
        # Match website/plain_chat.py, including tokenizer-specific fields such
        # as token_type_ids. Passing just input_ids can change the answer.
        inputs = tokenizer(
            rendered, return_tensors="pt", add_special_tokens=not tokenizer.chat_template
        )
        length = inputs["input_ids"].shape[-1]
        limit = getattr(self.model.config, "max_position_embeddings", None)
        if limit and length + max_new_tokens > limit:
            raise ValueError("The input and requested answer exceed the model context")
        pad = (
            tokenizer.pad_token_id
            if tokenizer.pad_token_id is not None
            else tokenizer.eos_token_id
        )
        with torch.inference_mode():
            output = self.model.generate(
                **inputs.to(self.device),
                do_sample=False,
                max_new_tokens=max_new_tokens,
                pad_token_id=pad,
            )
        return tokenizer.decode(
            output[0, length:], skip_special_tokens=True, clean_up_tokenization_spaces=False
        )
