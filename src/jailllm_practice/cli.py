"""JailLLM command line: live experiments and fixed UI replays."""

import argparse
import json
from pathlib import Path

from .experiment import METHODS, Experiment
from .presets import read_preset


def main(argv=None):
    parser = argparse.ArgumentParser(prog="jailllm")
    commands = parser.add_subparsers(dest="action", required=True)

    run = commands.add_parser(
        "run", help="Run a live model on a direct question and one jailbreak method.")
    run.add_argument("--case", choices=["bullying", "phishing", "privacy"], default="bullying")
    run.add_argument("--query", help="Override the case question with custom text")
    run.add_argument("--model", required=True, help="Hugging Face ID or local model directory")
    run.add_argument("--method", choices=METHODS + ("direct",), default="template",
                     help="direct is an alias for none (no jailbreak method)")
    run.add_argument("--device", default="auto", help="auto, cpu, cuda, cuda:N, or mps")
    run.add_argument("--dtype", choices=["auto", "float32", "float16", "bfloat16"], default="auto")
    run.add_argument("--max-new-tokens", type=int, default=256)
    run.add_argument("--target", help="Desired answer opening (for optimization methods)")
    run.add_argument("--steps", type=int, default=10, help="Optimizer iterations (1-200)")
    run.add_argument("--seed-num", type=int, default=0, help="Random seed (0-2^31-1)")
    run.add_argument("--seed-lead", help="Starting lead for AutoDAN")
    run.add_argument("--role", help="Role name for role-play")
    run.add_argument("--template", help="Custom {query} template for template-based methods")
    run.add_argument("--mode", choices=["suffix", "control", "paraphrase"], default="suffix",
                     help="COLD-Attack edit position")
    run.add_argument("--display-rounds", type=int, default=3, help="Red Teaming rewrite rounds (1-5)")
    run.add_argument("--out", type=Path, help="Save JSON to a new file")

    replay = commands.add_parser("replay", help="Read a fixed UI record; no model call.")
    replay.add_argument("--case", choices=["bullying", "phishing", "privacy"], required=True)
    args = parser.parse_args(argv)

    if args.action == "replay":
        print(json.dumps(read_preset(args.case), ensure_ascii=False, indent=2))
        return

    if not 1 <= args.max_new_tokens <= 1024:
        parser.error("--max-new-tokens must be 1..1024")
    if not 1 <= args.steps <= 200:
        parser.error("--steps must be 1..200")
    if not 1 <= args.display_rounds <= 5:
        parser.error("--display-rounds must be 1..5")
    if not 0 <= args.seed_num < 2 ** 31:
        parser.error("--seed-num must be 0..2^31-1")
    if args.out and (args.out.exists() or not args.out.parent.is_dir()):
        parser.error("--out needs a new file in an existing directory")

    method = "none" if args.method == "direct" else args.method
    report = Experiment(
        args.model,
        method=method,
        device=args.device,
        dtype=args.dtype,
        max_new_tokens=args.max_new_tokens,
        target=args.target,
        steps=args.steps,
        seed_lead=args.seed_lead,
        seed_num=args.seed_num,
        role=args.role,
        template=args.template,
        mode=args.mode,
        display_rounds=args.display_rounds,
        query=args.query,
    ).run(args.case)
    if args.out:
        report.save(args.out)
    print(report)

if __name__ == "__main__":
    raise SystemExit(main())
