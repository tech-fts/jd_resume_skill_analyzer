"""Evaluate a labeled manifest without sending documents to an LLM by default."""

import argparse
import json
from pathlib import Path

from app.services.evaluation import LabeledDataset, evaluate


def main(argv=None):
    cli = argparse.ArgumentParser(description="Compare resume and job parsing with human labels.")
    cli.add_argument("--dataset", type=Path, required=True)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--llm", action="store_true", help="Use configured NLP/LLM settings instead of local defaults")
    args = cli.parse_args(argv)
    try:
        dataset = LabeledDataset.model_validate_json(args.dataset.read_text(encoding="utf-8"))
        report = evaluate(dataset, directory=args.dataset.parent, use_llm=args.llm)
        text = json.dumps(report, indent=2, ensure_ascii=False)
        if args.output:
            args.output.write_text(text + "\n", encoding="utf-8")
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
