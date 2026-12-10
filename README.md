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
and rejected matches are handled by the shared normalizer. Certification text remains
in `certifications`; an enriched certification match can separately carry
`skill_type="certification"`.

Run this stage's tests:

```bash
.venv/bin/python -m pytest tests/test_resume_schema.py -v
```

Skill extraction and normalization are now implemented independently of the
resume parser, as described below. Shared text cleaning is implemented; resume
parsing remains to be implemented. Raw-text, unusual-formatting, and date-conversion tests
will go in `tests/test_resume_parser.py` with that implementation.

## Occupation-independent skill extraction and normalization

The same matcher operates across occupations. It does not select a vocabulary
based on job title, so a nurse can also have project management or data skills.
The starter taxonomy contains **131 canonical skills across 18 categories**,
including programming, engineering, healthcare, accounting, marketing, human
resources, education, logistics, hospitality, agriculture, legal, and manufacturing.
It is a manually authored starting vocabulary, not an exhaustive skill database
or an ESCO/O*NET import. Initial terms and aliases are primarily English; other
languages require additional taxonomy labels.

| File | Responsibility |
| --- | --- |
| `data/skills/skill_taxonomy.json` | Canonical names, aliases, categories, types, ambiguity context |
| `app/services/skill_normalizer.py` | Validate/load taxonomy; exact, alias, and controlled fuzzy matching |
| `app/services/skill_extractor.py` | Find complete labels in text, preserve first-mention order, deduplicate canonical skills |

```python
from app.schemas.resume import ResumeData
from app.services.skill_extractor import extract_skills
from app.services.skill_normalizer import SkillNormalizer

skills = extract_skills(
    "Nurse: Patient Assessment, Wound Care, EHR, BLS, and Leadership."
)
resume = ResumeData(normalized_skills=skills)
print(resume.model_dump_json(indent=2))

normalizer = SkillNormalizer()  # Reuse for batches.
print(normalizer.normalize("Solid Works").model_dump())
print(normalizer.normalize("PostgreSQ").model_dump())  # Fuzzy spelling match.
assert normalizer.normalize("unknown skill") is None
```

Example matches use the same code:

| Resume mentions | Canonical names |
| --- | --- |
| Python, FastAPI, Postgre SQL | Python, FastAPI, PostgreSQL |
| Solid Works, Auto CAD, FEA | SOLIDWORKS, AutoCAD, Finite Element Analysis |
| MS Excel, Auditing, IFRS | Microsoft Excel, Auditing, IFRS |
| Wound Care, EHR, BLS | Wound Care, Electronic Health Records, Basic Life Support |
| SEO, Google AdWords, Market Research | SEO, Google Ads, Market Research |

Matching proceeds as follows:

1. Normalize case, Unicode typography, and whitespace for label comparison,
   preserving distinctions such as C, C++, and C#.
2. Try the canonical name and configured aliases. These matches receive 1.0
   confidence as dictionary matches, not as proof of candidate competence.
3. For isolated labels, optionally try RapidFuzz full-string similarity. The
   default threshold is 90/100, and the winning canonical skill must beat the
   runner-up by more than five points. Both input and target require at least
   five alphanumeric characters and the same token count. Short acronyms,
   low scores, and close ties are rejected. Synonyms belonging to one canonical
   skill do not compete as separate runner-up skills.
4. Return a validated `NormalizedSkill`, or `None` if no match is accepted.

Whole-resume extraction uses canonical names and aliases only. Fuzzy matching
arbitrary prose is deliberately disabled. Complete-label boundaries prevent
matches such as Java within JavaScript or Python within Pythonic, and longer
labels take priority over their shorter prefixes. The extractor preserves the
original matched text and returns one record per canonical skill, in first
accepted mention order.

Ambiguous aliases such as `C`, `R`, `Go`, `Node`, and `Excel` need a configured
context term. During extraction, that evidence must be on the same line within
120 characters of the mention. For example, `Go to the next page` is ignored,
while `Go backend programming` is accepted. `MS Excel` is an explicit alias;
plain `Excel` requires spreadsheet, analysis, or another configured cue. Callers
can supply `context=` and `category=` directly to the normalizer. Exact alias
collisions remain unmatched unless the supplied category/context resolves them.
These are lexical heuristics, not semantic understanding.

To add another industry, append a record to the JSON `skills` list:

```json
{
  "name": "Marine Navigation",
  "aliases": ["Ship Navigation"],
  "category": "Maritime",
  "subcategory": "Operations",
  "skill_type": "technical"
}
```

No Python change is needed. New `SkillNormalizer` instances load the updated
file; already constructed instances retain their loaded vocabulary. For an
alternative vocabulary, pass `SkillNormalizer("path/to/taxonomy.json")` to
`SkillExtractor(normalizer)` or `extract_skills(text, normalizer=normalizer)`.
Taxonomies reject unknown fields, duplicate canonical names, invalid skill types,
and ambiguity rules without supporting context terms.

The extractor recognizes explicit mentions only. It does not infer unmentioned
skills from an occupation, distinguish claimed proficiency from negated mentions
or learning interests, verify certifications, or fill the remaining resume
fields. Those behaviors require additional parsing and evaluation. Returned
confidence measures matching strength, not experience level or a calibrated
probability. Skills absent from the taxonomy require vocabulary expansion.

```bash
.venv/bin/python -m pytest tests/test_skill_extractor.py tests/test_skill_normalizer.py -v
.venv/bin/python -m pytest -q
```

## Step 4: normalize extracted skill lists

Use the same normalizer for skills extracted from resumes and job descriptions.
`JS` maps to `JavaScript`, and `Postgres` maps to `PostgreSQL`, using aliases
already defined in the universal taxonomy. No second alias dictionary is needed.

```python
from app.services.skill_normalizer import SkillNormalizer, normalize_skills

normalizer = SkillNormalizer()  # Load once and reuse for batches.
result = normalizer.normalize_many([
    "JS", "Postgres", "JavaScript", "Solid Works", "Unlisted Practice"
])

print([skill.normalized_name for skill in result.normalized_skills])
# ['JavaScript', 'PostgreSQL', 'SOLIDWORKS']
print(result.unmatched_skills)
# ['Unlisted Practice']
print(result.model_dump_json(indent=2))

# Convenience API for a single batch:
result = normalize_skills(["JS", "Postgres"], allow_fuzzy=False)
```

The validated `SkillNormalizationResult` separates accepted records from
unresolved labels. Each accepted record retains the original spelling, canonical
name, category, type, confidence, and match method. Duplicate canonical names
keep their first accepted occurrence; unmatched labels are deduplicated ignoring
case, equivalent Unicode typography, and whitespace. Blank labels are ignored.
Unknown or ambiguous labels remain visible for review and vocabulary expansion.

Batch normalization delegates to the existing single-skill `normalize()` method.
It accepts the same `category`, `context`, and `allow_fuzzy` options, applying them
to the whole batch. For per-mention context, continue using the shared text
extractor, which already calls `normalize()` for each mention. Existing resume
and JD schemas and the JD parser's requirement levels are unchanged. Batch
normalization takes individual labels rather than an entire resume paragraph.

The result's `normalized_skills` can populate `ResumeData.normalized_skills`.
JD skills also retain requirement levels and evidence, so pass JD text through
`JDParser` instead of replacing its records with plain batch results. Downstream
matching can compare the common `normalized_name` field.

## Job description schema and parser

`app/schemas/job.py` defines:

| Model | Purpose |
| --- | --- |
| `JobInfo` | Optional title, company, location, employment type, and work mode |
| `JobSkillRequirement` | Shared normalized skill fields plus requirement level and evidence |
| `ExperienceRequirement` | Minimum/maximum years, requirement level, and source clause |
| `JobData` | Metadata, summary, responsibilities, qualifications, skills, and links |

`app/services/jd_parser.py` accepts raw text from the existing file extractor and
returns `JobData`. It uses deterministic section and phrase rules and requires
no downloaded spaCy model. The parser does not write files or contact services.

```python
from app.services.file_extractor import extract_text
from app.services.jd_parser import JDParser
from app.services.skill_extractor import SkillExtractor
from app.services.skill_normalizer import SkillNormalizer

# Both inputs share one loaded vocabulary and one matching implementation.
normalizer = SkillNormalizer()
shared_skills = SkillExtractor(normalizer)
resume_skills = shared_skills.extract("Solid Works and Auto CAD")

parser = JDParser(skill_extractor=shared_skills)
job = parser.parse("""Job Title: Mechanical Engineer
Company: Example Engineering
Location: Yangon
Requirements:
- SOLIDWORKS and AutoCAD
- 3-5 years of mechanical engineering experience
Preferred Qualifications:
- Project Mgmt
""")
print(job.model_dump_json(indent=2))

# For PDF/DOCX job descriptions:
# job = parser.parse(extract_text("data/uploads/job_descriptions/job.pdf"))
```

`parse_job_description(text)` is a convenience function for one document. Reuse
`JDParser` for batches to avoid repeatedly loading the taxonomy and compiling
skill patterns. A custom taxonomy is supplied through the existing normalizer
and extractor, as above; the JD parser contains no separate skill vocabulary.

The processing flow is:

1. `clean_text` normalizes Unicode, spaces, and line endings while preserving
   section boundaries and punctuation such as C++ and C#.
2. The parser reads labeled metadata and recognizes common English section
   headings, Markdown headings, bullets, and inline sections such as
   `Requirements: Python, SQL`.
3. It delegates all skill identification and normalization to the shared
   extractor. Job skill records inherit the same `NormalizedSkill` contract
   used by resumes, adding only JD-specific information.
4. It assigns requirement levels and retains the cleaned clause with its
   canonical section label in each skill's `evidence`.
5. Pydantic validates the completed `JobData`, which supports
   `model_dump(mode="json")` and `model_dump_json(indent=2)`.

Requirement levels are `required`, `preferred`, `unspecified`, and `not_required`.
Recognized required/preferred headings establish the default for their section;
explicit clause wording overrides it. Skills mentioned in responsibilities or a
generic skills section remain `unspecified` unless the text says otherwise.
Common negations and optional wording produce `not_required`; a prohibition such
as `must not use Python` remains `unspecified`, not a positive requirement.
Mixed clauses such as `Python required; Docker preferred` are handled separately.

Repeated canonical skills are merged, keeping first-mention order and distinct
evidence. Required plus preferred mentions resolve to required. Contradictory
required/not-required evidence resolves to `unspecified` for later review, with
both section contexts retained. The future matching engine must use requirement levels;
it must not count every extracted mention as mandatory.

Experience parsing handles numeric year expressions such as `3+ years`,
`2-5 years`, `2 to 4 yrs`, and `up to 5 years`, when the clause also mentions
experience. It preserves each range separately rather than summing it into a
candidate's required career length. Unclear or reversed ranges are not repaired.
Degree and certification requirements retain source text; certifications are
also identified through the shared skill taxonomy. Language requirements are
retained from an explicit language section, without assuming every programming
language is a spoken language.

Missing metadata remains `null` and missing collections remain empty lists.
Empty source text raises `ValueError`. An unlabeled short first line may be used
as a title; explicit title metadata takes precedence. Unknown headings end the
previous requirement section, and benefits/company sections are excluded from
skill requirements. The parser is an English, rule-based first implementation:
it does not fully understand complex sentence scope, word-number/month-based
experience expressions, every heading convention, or multilingual requirements.
Incomplete source information is not filled with invented facts.

For DRY and separation of responsibilities, shared validation primitives now
live in `app/schemas/common.py`, and the common skill model lives in
`app/schemas/skill.py`. Existing imports of `NormalizedSkill`, `SkillType`,
`NonEmptyText`, and `ResumeModel` from `schemas/resume.py` remain valid; resume
JSON fields retain their structure. The parser depends on a small injectable
`extract(text)` interface, so tests or future extractors can be supplied without
changing its orchestration. API, repositories, scoring, and ranking remain
separate from parsing.

```bash
.venv/bin/python -m pytest tests/test_job_schema.py tests/test_jd_parser.py tests/test_text_cleaner.py -v
.venv/bin/python -m pytest -q
```
