"""Backend CLI for parsing documents and running the existing skill analysis."""

import argparse
import json
from pathlib import Path

from app.services.analysis_service import analyze_skills
from app.services.file_extractor import extract_text
from app.services.jd_parser import JDParser
from app.services.parser_factory import create_resume_parser


def _read_document(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.suffix.casefold() == ".txt" else extract_text(path)


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description="Parse resumes and calculate skill matches and gaps.")
    cli.add_argument("--resume", type=Path, required=True, help="Resume PDF, DOCX, or UTF-8 TXT")
    cli.add_argument("--job", type=Path, help="Optional job description PDF, DOCX, or UTF-8 TXT")
    args = cli.parse_args(argv)
    try:
        parser = create_resume_parser()
        report = parser.parse_with_report(_read_document(args.resume))
        output = {"parsing": report.model_dump(mode="json")}
        if args.job:
            job = JDParser().parse(_read_document(args.job))
            output["analysis"] = analyze_skills(report.resume, job).model_dump(mode="json")
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
