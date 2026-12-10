"""Measure parser output against explicit dataset labels."""

from pathlib import Path
from typing import Literal

from pydantic import Field

from app.core.config import ParsingSettings
from app.schemas.common import NonEmptyText, SchemaModel
from app.services.file_extractor import extract_text
from app.services.jd_parser import JDParser
from app.services.parser_factory import create_resume_parser
from app.utils.text_cleaner import comparison_key


class LabeledDocument(SchemaModel):
    id: NonEmptyText
    kind: Literal["resume", "job"]
    text: NonEmptyText | None = None
    path: NonEmptyText | None = None
    skills: list[NonEmptyText]
    fields: dict[str, str | int | None] = Field(default_factory=dict)
    priorities: dict[str, str] = Field(default_factory=dict)


class LabeledDataset(SchemaModel):
    source: Literal["synthetic", "real"]
    documents: list[LabeledDocument] = Field(min_length=1)


def evaluate(dataset: LabeledDataset, *, directory: Path = Path("."), use_llm: bool = False) -> dict:
    ids = [document.id for document in dataset.documents]
    if len(ids) != len(set(ids)):
        raise ValueError("Document ids must be unique")
    parser = create_resume_parser(None if use_llm else ParsingSettings())
    job_parser = JDParser(parser.skills)
    true_positive = false_positive = false_negative = 0
    correct_fields = total_fields = correct_priorities = total_priorities = 0
    results = []
    for document in dataset.documents:
        if (document.text is None) == (document.path is None):
            raise ValueError("Each document needs exactly one of text or path")
        if document.path:
            path = directory / document.path
            text = path.read_text(encoding="utf-8") if path.suffix.casefold() == ".txt" else extract_text(path)
        else:
            text = document.text
        output = parser.parse(text) if document.kind == "resume" else job_parser.parse(text)
        predicted = {comparison_key(skill.normalized_name) for skill in output.normalized_skills}
        expected = {comparison_key(skill) for skill in document.skills}
        tp, fp, fn = len(predicted & expected), len(predicted - expected), len(expected - predicted)
        true_positive += tp
        false_positive += fp
        false_negative += fn
        wrong_fields = []
        data = output.model_dump(mode="json")
        for name, value in document.fields.items():
            current = data
            for part in name.split("."):
                if not isinstance(current, dict) or part not in current:
                    raise ValueError(f"Unknown label field: {name}")
                current = current[part]
            total_fields += 1
            matched = comparison_key(current) == comparison_key(value) if isinstance(current, str) and isinstance(value, str) else current == value
            correct_fields += matched
            if not matched:
                wrong_fields.append(name)
        priorities = {comparison_key(skill.normalized_name): skill.requirement_level
                      for skill in output.normalized_skills} if document.kind == "job" else {}
        for skill, priority in document.priorities.items():
            if document.kind != "job" or priority not in {"required", "preferred", "unspecified", "not_required"}:
                raise ValueError("Priorities must label job skills using supported priority names")
            total_priorities += 1
            correct_priorities += priorities.get(comparison_key(skill)) == priority
        results.append({"id": document.id, "missing_skills": sorted(expected - predicted),
                        "extra_skills": sorted(predicted - expected), "wrong_fields": wrong_fields})
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else None
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else None
    f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else 0 if precision == 0 or recall == 0 else None
    return {"source": dataset.source, "document_count": len(dataset.documents), "llm_enabled": use_llm,
            "skills": {"true_positive": true_positive, "false_positive": false_positive,
                       "false_negative": false_negative, "precision": precision, "recall": recall, "f1": f1},
            "fields": {"correct": correct_fields, "total": total_fields,
                       "accuracy": correct_fields / total_fields if total_fields else None},
            "priorities": {"correct": correct_priorities, "total": total_priorities,
                           "accuracy": correct_priorities / total_priorities if total_priorities else None},
            "documents": results,
            "note": "Synthetic samples are regression examples, not evidence of accuracy on real documents. Labels are supplied by the dataset author."}
