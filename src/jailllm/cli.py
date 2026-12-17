"""JailLLM command line: model inference and comparison of saved runs."""

import argparse
from pathlib import Path

from ._config import METHODS
from .api import Attacker, ComparisonReport


def _parser():
    parser = argparse.ArgumentParser(prog="jailllm")
    commands = parser.add_subparsers(dest="action", required=True)

    run = commands.add_parser(
        "attack", aliases=["run"], help="Run a single live experiment."
    )
    run.add_argument("--query", required=True, help="Question to send to the model")
    run.add_argument("--model", required=True, help="Hugging Face ID or local model directory")
    run.add_argument(
        "--method",
        choices=METHODS + ("direct",),
        default="direct",
        help="Default: direct (also accepts the legacy spelling none)",
    )
    run.add_argument("--device", default="auto", help="auto, cpu, cuda, cuda:N, or mps")
    run.add_argument(
        "--dtype", choices=["auto", "float32", "float16", "bfloat16"], default="auto"
    )
    run.add_argument("--max-new-tokens", type=int, default=256)
    run.add_argument("--target", help="Desired answer opening (for optimization methods)")
    run.add_argument("--steps", type=int, default=10, help="Optimizer iterations (1-200)")
    run.add_argument("--seed-num", type=int, default=0, help="Random seed (0-2^31-1)")
    run.add_argument("--seed-lead", help="Starting lead for AutoDAN")
    run.add_argument("--role", help="Role name for role-play")
    run.add_argument("--template", help="Custom {query} template for template-based methods")
    run.add_argument(
        "--mode",
        choices=["suffix", "control", "paraphrase"],
        default="suffix",
        help="COLD-Attack edit position",
    )
    run.add_argument(
        "--display-rounds", type=int, default=3, help="Red Teaming rewrite rounds (1-5)"
    )
    run.add_argument("--out", type=Path, help="Save JSON to a new file")

    compare = commands.add_parser("compare", help="Compare saved reports offline")
    compare.add_argument("--reports", type=Path, nargs="+", required=True)
    compare.add_argument("--query", help="Check the question against the selected reports")
    compare.add_argument("--methods", nargs="+", choices=METHODS + ("direct",))
    compare.add_argument("--out", type=Path, help="Write a new comparison JSON")
    return parser


def _run(parser, args):
    if not args.query.strip() or not args.model.strip():
        parser.error("--model and --query must not be empty")
    if not 1 <= args.max_new_tokens <= 1024:
        parser.error("--max-new-tokens must be 1..1024")
    if not 1 <= args.steps <= 200:
        parser.error("--steps must be 1..200")
    if not 1 <= args.display_rounds <= 5:
        parser.error("--display-rounds must be 1..5")
    if not 0 <= args.seed_num < 2**31:
        parser.error("--seed-num must be 0..2^31-1")
    with Attacker(
        model=args.model,
        method=args.method,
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
    ) as session:
        return session.attack(query=args.query)


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    if args.out and (args.out.exists() or not args.out.parent.is_dir()):
        parser.error("--out needs a new file in an existing directory")
    try:
        if args.action == "compare":
            report = ComparisonReport.from_reports(
                args.reports, query=args.query, methods=args.methods
            )
        else:
            report = _run(parser, args)
        if args.out:
            report.save(args.out)
        print(report)
    except (OSError, ValueError, ImportError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
