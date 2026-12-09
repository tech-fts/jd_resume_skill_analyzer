<<<<<<< HEAD
# jd_resume_skill_analyzer
=======
# JD Resume Skill Analyzer

Initial scaffold for a resume and job description analyzer. Document text
extraction, validated resume/job schemas, taxonomy-based skill extraction and
normalization, and rule-based job description parsing are implemented. API,
database, resume parser, matching, scoring, ranking, and application entry-point
files are empty placeholders.
Skill extraction uses explicit vocabulary matching; no trained NLP model or LLM
is required by the implemented services.

## Setup and verification

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
```

The tests create real PDF and DOCX fixtures in temporary directories. They cover
multiple PDF pages, Unicode DOCX text, paragraphs and tables in document order,
merged and nested cells, blank and image-only documents, encrypted PDFs,
corrupt documents, unsupported formats, and invalid paths. Schema tests cover
complete and partial resumes, JSON round trips, date precision and chronology,
skill types and confidence bounds, independent defaults, and malformed inputs.
Skill tests cover cross-profession extraction, aliases, spelling variations,
ambiguous matches, punctuation, and extending the taxonomy without code changes.
JD tests cover metadata, sections, requirement levels, experience ranges,
cross-profession canonical name compatibility, custom taxonomies, and DOCX input.
Resume parser and other service test files remain placeholders for future work.

## Extract text

Run from the project root after installing dependencies:

```python
from app.services.file_extractor import extract_text

resume_text = extract_text("data/uploads/resumes/resume.pdf")
job_text = extract_text("data/uploads/job_descriptions/job.docx")
```

`extract_text` accepts a string or `pathlib.Path` and supports `.pdf` and `.docx`
extensions, case insensitively. It returns text without saving processed files.
PDF pages are separated by blank lines; DOCX paragraphs and table rows are
separated by newlines, with tabs between table cells.

Missing files raise `FileNotFoundError`; directories raise `IsADirectoryError`.
Unsupported extensions raise `UnsupportedFileTypeError`. Unreadable, malformed,
or encrypted documents raise `FileExtractionError`.

Extraction reads embedded text only. Blank and image-only documents return an
empty string. OCR, DOCX headers/footers/text boxes, and visual layout
reconstruction are outside this stage. PDF reading order depends on its stored
text layout.

Uploaded and processed documents, `.env`, and local virtual environments are
ignored by Git. `.env` and `.env.example` are intentionally empty because this
stage needs no configuration or credentials. `run.py` and `app/main.py` are
placeholders; there is no running API yet.

## Step 2, Stage 1: validated resume schema

`app/schemas/resume.py` defines the contract the future parser must produce:

| Model | Responsibility |
| --- | --- |
| `CandidateInfo` | Name, contact information, location, professional title, summary |
| `WorkExperience` | Role, employer, dates, ongoing status, responsibilities, technologies |
| `Education` | Degree, institution, graduation year, field of study |
| `NormalizedSkill` | Original label, canonical name, category, subcategory, type, confidence, match method |
| `ResumeData` | Candidate plus skills, employment, education, certifications, projects, languages, links |

Example (constructing data explicitly, without parsing text):

```python
from app.schemas.resume import ResumeData

resume = ResumeData.model_validate({
    "candidate": {
        "full_name": "Aye Chan",
        "professional_title": "Mechanical Engineer",
    },
    "technical_skills": ["HVAC", "FEA"],
    "normalized_skills": [{
        "original_name": "Solid Works",
        "normalized_name": "SOLIDWORKS",
        "category": "Engineering",
        "subcategory": "Mechanical",
        "skill_type": "tool",
        "confidence": 1.0,
        "match_method": "alias",
    }],
    "work_experience": [{
        "job_title": "Mechanical Engineer",
        "company": "Example Engineering",
        "start_date": "2022-06",
        "is_current": True,
    }],
})

print(resume.model_dump_json(indent=2))
payload = resume.model_dump(mode="json")  # JSON-compatible Python dictionary
```

Missing personal fields are `None` (JSON `null`), and missing collections are
empty lists. Blank candidate strings become `None`. An entirely empty
`ResumeData()` is valid as an output structure; this does not decide whether a
future parser should accept empty source text. Unknown fields and malformed
values raise Pydantic `ValidationError`. Email validation checks basic shape
only, phone numbers retain international formatting, and links require HTTP(S).

Dates accept normalized `YYYY`, `YYYY-MM`, or `YYYY-MM-DD` values, preserving
precision instead of inventing a month or day. Calendar dates are validated,
and clearly reversed ranges are rejected. Ranges that overlap at the available
precision are allowed. The parser will later convert text such as `Jan 2022`.
An ongoing job uses `is_current=True` and `end_date=None`; an unknown end date
alone does not mean the job is ongoing.

`technical_skills` contains extracted technical skill labels across professions;
it is not restricted to programming. `normalized_skills` holds enriched matches
for any skill type: `technical`, `soft`, `tool`, `industry_knowledge`,
`certification`, or `professional_competency`. These are separate extraction
and enrichment outputs, not automatically synchronized lists. Categories and
subcategories are nonempty strings so a future external taxonomy can grow
without changing the schema. This flexibility does not itself provide a skill
database or guarantee recognition of every profession.

Every normalized match records `exact`, `alias`, or `fuzzy` provenance and a
finite confidence value between 0 and 1. The schema checks the range, not whether
the match is correct or the score is calibrated. Thresholds, ambiguous matches,
and rejected matches belong in the future normalizer. Certification text remains
in `certifications`; an enriched certification match can separately carry
`skill_type="certification"`.

Run this stage's tests:

```bash
.venv/bin/python -m pytest tests/test_resume_schema.py -v
```

The next stages are text cleaning and resume parsing, followed by configurable
skill extraction and normalization. `data/skills/skill_taxonomy.json` will be
introduced with those services; it is not populated at this stage. Raw-text,
unusual-formatting, and parser date-conversion tests will go in
`tests/test_resume_parser.py` when the parser is implemented.
