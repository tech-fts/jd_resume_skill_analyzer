from pathlib import Path

import pytest

from app.services.evaluation import LabeledDataset, evaluate


def test_synthetic_manifest_is_labeled_and_evaluated():
    path = Path(__file__).resolve().parents[1] / "data/evaluation/synthetic.json"
    dataset = LabeledDataset.model_validate_json(path.read_text())
    result = evaluate(dataset)
    assert result["source"] == "synthetic"
    assert result["document_count"] == 8
    assert result["skills"]["false_positive"] == 0
    assert result["skills"]["false_negative"] == 0
    assert result["fields"]["accuracy"] == 1
    assert result["priorities"]["accuracy"] == 1


def test_metrics_report_missed_labels_instead_of_hiding_them():
    dataset = LabeledDataset(source="synthetic", documents=[
        {"id": "a", "kind": "resume", "text": "Name: Jane Doe\nSkills: Python, SQL",
         "skills": ["Python", "Docker"], "fields": {"candidate.full_name": "Other Name"}}])
    result = evaluate(dataset)
    assert result["skills"]["precision"] == 0.5
    assert result["skills"]["recall"] == 0.5
    assert result["skills"]["f1"] == 0.5
    assert result["fields"]["accuracy"] == 0


def test_real_document_manifest_reads_files_from_its_directory(tmp_path):
    (tmp_path / "resume.txt").write_text("Name: Jane Doe\nSkills: Python")
    dataset = LabeledDataset(source="real", documents=[
        {"id": "a", "kind": "resume", "path": "resume.txt", "skills": ["Python"]}])
    assert evaluate(dataset, directory=tmp_path)["source"] == "real"


def test_invalid_annotation_is_rejected():
    dataset = LabeledDataset(source="synthetic", documents=[
        {"id": "a", "kind": "resume", "text": "Name: Jane Doe", "skills": [], "fields": {"typo": "value"}}])
    with pytest.raises(ValueError, match="Unknown label field"):
        evaluate(dataset)
