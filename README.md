# JD Resume Skill Analyzer

Start with the [Simple Project Guide](GUIDE.md) for setup, NLP/LLM explanations,
and worked score calculations. This README contains the full reference.

## Backend API quick start

This project is backend only. It provides JSON endpoints and a CLI.

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
export ANALYZER_API_KEYS="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Keep that key in the same shell for the curl examples. All data endpoints require
`Authorization: Bearer <key>`. `/health`, `/docs`, and `/openapi.json` are public;
they do not return saved documents. `/docs` is the generated API reference.
There is no web frontend. API startup requires at least one key of 24 or more
characters. CLI parsing does not need an API key or database.

```bash
curl http://127.0.0.1:8000/health
curl -H "Authorization: Bearer $ANALYZER_API_KEYS" \
  -F "file=@/path/to/resume.pdf" http://127.0.0.1:8000/resumes/upload
curl -H "Authorization: Bearer $ANALYZER_API_KEYS" \
  -F "file=@/path/to/job.docx" http://127.0.0.1:8000/jobs/upload
```

Copy the returned ids into the next request:

```bash
curl -H "Authorization: Bearer $ANALYZER_API_KEYS" \
  -H 'Content-Type: application/json' \
  -d '{"resume_id":"RESUME_ID","job_id":"JOB_ID"}' \
  http://127.0.0.1:8000/analyses
```

| Endpoint | Purpose |
| --- | --- |
| `POST /resumes`, `POST /jobs` | Parse and save JSON `{"text":"..."}` |
| `POST /resumes/upload`, `POST /jobs/upload` | Parse and save PDF, DOCX, or TXT; multipart field `file` |
| `GET /resumes`, `GET /jobs`, `GET /analyses` | List saved records; `limit=1..100`, `offset>=0` |
| `GET /resumes/{id}`, `GET /jobs/{id}`, `GET /analyses/{id}` | Read a saved record |
| `DELETE /resumes/{id}`, `DELETE /jobs/{id}`, `DELETE /analyses/{id}` | Delete a record |
| `POST /analyses` | Save a candidate report for `resume_id` and `job_id` |
| `POST /analyses/rank` | Rank `resume_ids` against one `job_id`; at most 100 unique ids |
| `GET /dashboard` | Return resume, job, and analysis counts for the key |
| `GET /health` | Health check |

Analysis and ranking requests accept optional `as_of: "YYYY-MM-DD"` to make
current-job calculations repeatable. Ranking returns reports without saving
them; use `POST /analyses` to save an individual report. Equal scores share a
rank; unavailable scores have `rank: null` and appear last. Id order breaks ties
for display only.

SQLite defaults to `data/analyzer.db`. Tables are created on startup; the database
file is ignored by Git. Only parsed JSON is retained, not the original uploads.
Deleting a resume or job also deletes its saved analyses. Restarting the server
preserves records. This initial schema uses `create_all`; future schema changes
will need an explicit migration.

API keys are a simple service-access mechanism, not user accounts or login
sessions. Multiple comma-separated keys in `ANALYZER_API_KEYS` have separate
records. A key's SHA-256 digest identifies its records; the raw key is not stored
in SQLite. Removing or replacing a key removes access to its records unless the
original key is restored. Use a single persistent key for a university demo.

| Environment variable | Default |
| --- | --- |
| `ANALYZER_API_KEYS` | Required; no default |
| `ANALYZER_DATABASE_PATH` | `data/analyzer.db` |
| `ANALYZER_MAX_UPLOAD_BYTES` | `10485760` (10 MiB per file) |
| `ANALYZER_MAX_TEXT_CHARS` | `100000` |
| `ANALYZER_OCR_ENABLED` | `false` |

Requests are bounded before JSON/multipart parsing. Each uploaded file is also
checked against its file limit, and extracted text against its character limit.
Invalid documents return a short error without returning their contents.

## Candidate checks and ranking

`analyze_skills()` retains the existing skill-only result. `analyze_candidate()`
adds experience, education, an overall score, and the effective weights. The API
uses candidate reports. To request them through the CLI:

```bash
python run.py --resume resume.pdf --job job.docx --full
```

The overall weights are skills 70%, experience 20%, education 10%. Only available
dimensions contribute, and their weights are normalized. For example, if no
clear education or experience requirement exists, skills receive 100% weight.
Read the effective weights and unknown checks alongside any ranking: candidates
with missing information may have different available dimensions.

Experience checks use required numeric minimums and dated employment. Overlapping
jobs count once. Partial dates produce lower and upper duration bounds. Missing
dates or an uncertain boundary produce `unknown` unless the known lower bound
already proves the minimum. A specific requirement such as experience with a
tool is not proved by total employment. Upper year bounds are not automatic
rejection rules.

Education checks compare explicit diploma/associate, bachelor, master, and
doctorate levels. A stated field must match exactly after case/spacing cleanup.
Unclear degrees, alternatives, equivalent experience, and missing information
produce `unknown`. These rules do not verify graduation or credentials.
Each dimension scores the percentage of its checks met only when all its checks
are known; otherwise it is unavailable. These are transparent project rules,
not a validated hiring assessment.

Resume skill extraction now excludes common explicit denials such as "no
experience with Python". It does not solve arbitrary English negation. Candidate
name guesses exclude common role words and can use a later contact-header line.
LLM fallback also reviews heuristic names and missing key work/education details.
Only uniquely matching records are enriched; existing explicit local facts stay.
Generic JD `Skills` priorities stay unspecified with a review note. The project
does not silently turn them into mandatory requirements to force a score.
When no required/preferred skills exist, candidate reports may use unweighted
coverage of unspecified skill mentions. `skill_score_basis` explicitly says
`unweighted_mentions`, and `unweighted_skill_coverage` gives the counts. The
original weighted skill score remains unavailable. Conflicting priorities and
complex alternatives block this fallback and need human review.

## Optional scanned-PDF OCR

Python OCR dependencies are included in `requirements.txt`. Install the system
Tesseract engine separately. On Debian/Kali/Ubuntu:

```bash
sudo apt-get install tesseract-ocr
python run.py --resume scan.pdf --job job.docx --ocr
```

For API uploads, set `ANALYZER_OCR_ENABLED=true` before starting the server.
Only PDF pages without embedded text are rendered and OCRed. English OCR uses
144 DPI, at most 30 PDF pages, a 24-megapixel rendered-page limit, and a 30-second
Tesseract timeout per page. Normal extraction allows at most 100 PDF pages.
Poppler is not needed; rendering uses PDFium. Missing Tesseract produces an error
when OCR is needed. OCR does not reconstruct complex layouts or read handwriting
reliably. The OCR flag does not repair a page whose embedded text is present but
garbled.

## Evaluate labeled documents

```bash
python evaluate.py --dataset data/evaluation/synthetic.json
```

The included eight examples are **synthetic regression samples**. They are not
an accuracy benchmark on real resumes. The command reports micro skill precision,
recall, and F1; exact labeled field accuracy; and job-skill priority accuracy.
Undefined metrics are `null`. Failed document ids and skill/field differences
remain visible. Unlabeled fields do not contribute to accuracy.

For real evaluation, create a JSON manifest with `source: "real"` and manually
annotate documents you have permission to use:

```json
{
  "source": "real",
  "documents": [
    {
      "id": "resume-001",
      "kind": "resume",
      "path": "resumes/resume-001.pdf",
      "skills": ["Python", "SQL"],
      "fields": {"candidate.full_name": "Jane Doe"}
    }
  ]
}
```

Paths are relative to the manifest. `kind` is `resume` or `job`; use exactly one
of `path` or inline `text`. Skill labels must use taxonomy canonical names. Job
samples may include `priorities: {"Python": "required"}`. Use a separate held-out
dataset for reporting accuracy rather than the samples used to tune the rules.
The evaluator uses local defaults without an LLM unless `--llm` is supplied;
`--llm` uses the configured shell settings. `--output report.json` also saves the
report. No real labeled dataset is bundled.

## Core parsing reference

A backend for resume and job description analysis. Document text
extraction, validated resume/job schemas, taxonomy-based skill extraction and
normalization, rule-based job description parsing, skill matching, weighted
skill scoring, overall match percentages, and explicit skill-gap reports are implemented.
Local NLP resume parsing and optional Ollama LLM extraction are implemented.
`run.py` provides a backend CLI. A FastAPI backend supports uploads, saved reports,
SQLite storage, bearer API keys, summary counts, and candidate ranking. Optional
experience and education checks use explicit rules and report unknown evidence.
Skill extraction uses explicit vocabulary matching. The default parser runs
without downloading a trained NLP model or contacting an LLM.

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
Matching/scoring tests cover multiple professions, duplicates, missing evidence,
alternative requirements, custom weights, and DOCX-to-skill-analysis flows.
Resume parsing tests cover source precision, employment/education extraction,
injectable spaCy entities, optional LLM fallback, evidence validation, provider
errors, and the document-to-analysis CLI. Model/network calls are mocked.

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

Extraction reads embedded text by default. Blank and image-only documents return
an empty string unless optional PDF OCR is enabled. DOCX headers/footers/text
boxes and visual layout reconstruction are outside this stage. PDF reading order
depends on its stored text layout. PDFs are limited to 100 pages, or 30 with OCR.

Uploaded and processed documents, `.env`, and local virtual environments are
ignored by Git. `.env.example` documents optional parser configuration.
`run.py` provides a document-analysis CLI. See the backend API setup below for
uploads and persistent reports.

## Step 2, Stage 1: validated resume schema

`app/schemas/resume.py` defines the contract produced by the resume parser:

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
`ResumeData()` is valid as an output structure; the parser rejects empty source
text. Unknown fields and malformed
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

Skill extraction and normalization remain independent services shared by the
resume and JD parsers. Local resume parsing and optional LLM extraction are
described below and covered in `tests/test_resume_parser.py`.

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
| `SkillRequirementGroup` | One requirement satisfied by any canonical option; supports a singleton too |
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
Mixed clauses such as `Python required; Docker preferred` and
`Python required, Docker would be a plus` are handled separately.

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
Incomplete source information is not filled with invented facts. Simple OR
lists such as `AutoCAD or Revit` and `AutoCAD, Revit, or SOLIDWORKS` produce
`skill_requirement_groups`; either option satisfies one requirement. When these
groups are present, separate single-skill clauses are preserved as singleton
groups too. Complex or partially unknown alternatives such as `AutoCAD or Revit
and HVAC` or `AutoCAD or equivalent` become unspecified with `parsing_notes`
for review, rather than being scored as independent mandatory skills.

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

## Step 5: occupation-independent skill matching and scoring

The matching engine compares canonical names across all skill types and
professions. It does not infer skills from job titles, substitute related skills,
or repeat alias/fuzzy matching. Normalize individual labels or extract skills
through the shared taxonomy first.

| File | Responsibility |
| --- | --- |
| `app/schemas/analysis.py` | Validated match records, coverage, score weights, and combined result |
| `app/services/skill_matcher.py` | Matched/missing requirements, unscored mentions, extra skills |
| `app/services/scoring_engine.py` | Coverage and configurable weighted skill score |
| `app/services/analysis_service.py` | Compose matching and scoring through injectable interfaces |
| `app/services/requirement_rules.py` | One priority-conflict policy shared by the parser and matcher |

Example using nursing skills:

```python
from app.schemas.resume import ResumeData
from app.services.analysis_service import analyze_skills
from app.services.jd_parser import JDParser
from app.services.skill_extractor import SkillExtractor

shared = SkillExtractor()
resume = ResumeData(normalized_skills=shared.extract(
    "Patient Assessment, Wound Care, EHR, Leadership, Patient Education"
))
job = JDParser(shared).parse("""Job Title: Nurse
Requirements:
- Patient Assessment, Wound Care, EHR, Infection Control
Preferred:
- Leadership, BLS
""")
analysis = analyze_skills(resume, job)
print(analysis.scores.required.percentage)    # 75.0
print(analysis.scores.preferred.percentage)   # 50.0
print(analysis.scores.overall_skill_score)    # 70.0
print(analysis.model_dump_json(indent=2))
```

Here, the candidate matches three of four required skills and one of two
preferred skills. Patient Education is extra and earns no score. The same
interfaces work for financial reporting, mechanical design, marketing,
teaching, programming, and other configured skills. Building this `ResumeData`
supplies only its skill records; use `ResumeParser` to parse personal details,
work history, and education from document text.

`SkillMatchResult` exposes `matched_required`, `missing_required`,
`matched_preferred`, `missing_preferred`, `unspecified`, `not_required`,
`extra_skills`, and `review_notes`. Each requirement record contains its JD
`options`, corresponding candidate `matched_skills`, and JD `evidence`, preserving
categories, skill types, original aliases, and confidence. A missing record means
the supplied resume has no matching evidence, not that the person lacks the skill.

Matching preserves first-mention order, deduplicates canonical names, and merges
duplicate requirement evidence. Required plus preferred mentions resolve to
required. Conflicting positive and not-required priorities become unspecified
and are reported for review. Inputs are copied/revalidated, not modified.
`technical_skills` alone is not sufficient: attempting to match a resume with
raw technical labels but no normalized skills raises a clear error.

Alternative groups count once: `AutoCAD or Revit` is satisfied by either or both,
and missing only when neither is evidenced. Group options must reference the
job's normalized skills. Explicit groups replace their members' flat records;
an independently mandatory option can be represented by an additional singleton
group. Identical groups are merged, while distinct overlapping groups remain
separate requirements. Ungrouped flat skills are evaluated as singletons.

Required and preferred coverage each use matched requirement count divided by
total requirement count. The default skill score is 80% required and 20%
preferred. Both weights must be finite, nonnegative, and sum to one:

```python
from app.schemas.analysis import SkillScoreWeights
from app.services.analysis_service import analyze_skills
from app.services.scoring_engine import ScoringEngine

analysis = analyze_skills(
    resume, job,
    scorer=ScoringEngine(SkillScoreWeights(required=0.7, preferred=0.3)),
)
```

If one group is absent, the other receives all available weight. An absent
group's percentage is `None`/JSON `null`, not 0 or 100. If neither group exists,
the overall score is unavailable with an explanation. If all present groups have
zero configured weight, the score is also unavailable. The output records both
configured and effective weights. An empty candidate skill list yields zero
coverage when scorable requirements exist. Percentages are displayed to two
decimals; weighting uses unrounded ratios.

Unspecified and explicitly not-required mentions remain visible but are excluded
from scoring. A candidate skill mentioned in either of those JD categories is
not called extra; extra means absent from all normalized JD mentions. Matching
confidence is metadata, not a proficiency multiplier. Scores measure only the
normalized requirements supplied: missing vocabulary, incorrect extraction,
negated resume mentions, and unresolved clauses require review. They are not an
overall candidate suitability score, verification of credentials, or an
evaluation of work experience/education. Separate candidate checks are available
through `analyze_candidate()` and CLI `--full`.

The matcher and scorer can also be called separately through `match_skills()`
and `score_skills()`. The analysis service depends on small `match()` and
`score()` interfaces, so either implementation can be substituted without
changing the other. There are no new dependencies, database writes, API calls,
or ranking rules in this step.

```bash
.venv/bin/python -m pytest tests/test_skill_matcher.py tests/test_scoring_engine.py tests/test_analysis_schema.py -v
.venv/bin/python -m pytest -q
```

## Step 6: match percentages and skill gaps

Step 6 extends the existing scoring engine rather than introducing another
matching or scoring implementation. `analyze_skills(resume, job)` now returns:

| Output | Meaning |
| --- | --- |
| `scores.required` / `scores.preferred` | Coverage for each priority |
| `scores.overall_coverage` | Combined required and preferred coverage, without priority weighting |
| `scores.overall_skill_score` | Configurable weighted score (80% required, 20% preferred by default) |
| `skill_gaps.required` / `skill_gaps.preferred` | Unmet requirements, including canonical skill options and JD evidence |

Each coverage object contains `matched_count`, `total_count`, `missing_count`,
`percentage`, and `gap_percentage`. Match percentage is `100 * matched / total`;
gap percentage is `100 * missing / total`. Percentages round independently to
two decimals. With no requirements, both percentages are `None`, and both counts
are zero. Coverage remains available when configured weights make the weighted
score unavailable.

For example, one matched required skill and three missing preferred skills
produce 25% overall coverage, 75% overall gap, and an 80 weighted skill score
with the default weights:

```python
from app.schemas.resume import ResumeData
from app.services.analysis_service import analyze_skills
from app.services.jd_parser import JDParser
from app.services.skill_extractor import SkillExtractor

shared = SkillExtractor()
resume = ResumeData(normalized_skills=shared.extract("Python"))
job = JDParser(shared).parse("Required: Python\nPreferred: SQL, Docker, Leadership")
result = analyze_skills(resume, job)
print(result.scores.overall_coverage.percentage)      # 25.0
print(result.scores.overall_coverage.gap_percentage)  # 75.0
print(result.scores.overall_skill_score)              # 80.0
print(result.model_dump_json(indent=2))
```

An unmet “AutoCAD or Revit” requirement remains one gap with two options.
Matching either option removes that gap. Unspecified, explicitly not-required,
and extra candidate skills do not contribute to scored coverage or gap reports.
Required and preferred gaps remain separate so callers can prioritize required
gaps without presenting every alternative option as independently mandatory.

Responsibilities follow SOLID and DRY: the matcher owns requirement resolution;
`ScoringEngine` owns weighted scoring; `SkillCoverage.from_counts()` and its
validation own coverage calculations; and `SkillGapAnalyzer` projects existing
missing requirements into an independent report without rematching skills.
`analyze_skills()` composes the matcher, scorer, and gap analyzer through small
protocols. Callers can inject `gap_analyzer=` as well as `matcher=` and `scorer=`.
The standalone `analyze_skill_gaps(matches)` helper is available from
`app.services.skill_gap_analyzer`.

Serialized coverage and gap reports are validated, round-trip through JSON, and
do not share mutable skill records with the matcher input. Gap reports describe
missing normalized evidence, not verified lack of ability. Separate experience/
education checks and candidate ranking are described below.

```bash
.venv/bin/python -m pytest tests/test_scoring_engine.py tests/test_skill_gap_analyzer.py tests/test_analysis_schema.py -q
```

## NLP resume parsing and optional LLM extraction

The backend now supports this flow:

```text
PDF/DOCX/TXT -> text cleanup -> local NLP resume extraction
                               -> optional LLM extraction for unresolved fields
                               -> source evidence and schema validation
                               -> shared taxonomy skill extraction
                               -> existing matching, scoring, and gap reporting
```

Run locally with no model downloads or LLM server:

```bash
source .venv/bin/activate
python run.py --resume /path/to/resume.pdf --job /path/to/job.docx
```

The CLI accepts PDF, DOCX, and UTF-8 TXT files. It prints JSON with `parsing`
(structured resume, warnings, unresolved fields, LLM status and evidence) and,
when `--job` is supplied, `analysis`. Omit `--job` to parse a resume only.
Use `--ocr` for optional scanned-PDF extraction and `--full` for experience and
education checks. The backend API supports the same parsers with saved reports.

For Python callers:

```python
from app.services.file_extractor import extract_text
from app.services.parser_factory import create_resume_parser
from app.services.jd_parser import JDParser
from app.services.analysis_service import analyze_skills

parser = create_resume_parser()  # Reads environment configuration once.
report = parser.parse_with_report(extract_text("data/uploads/resumes/resume.pdf"))
job = JDParser().parse(extract_text("data/uploads/job_descriptions/job.docx"))
analysis = analyze_skills(report.resume, job)
print(report.model_dump_json(indent=2))
print(analysis.model_dump_json(indent=2))
```

`ResumeParser.parse(text)` returns the existing `ResumeData` contract.
`parse_with_report(text)` returns provenance and diagnostics as well. Constructing
`ResumeParser()` directly always uses its explicit constructor arguments; use
`create_resume_parser()` when you want environment settings applied.

The local extractor recognizes English section headings; labeled candidate
details; contact-header email/phone; explicit `role at employer | date - date`
and multiline role/employer/date entries; degrees; certifications; projects;
languages; and links. Dates preserve year, month, or day precision. Relative and
ambiguous numeric dates are rejected rather than assigned an arbitrary date.
Current jobs use `is_current=true` and no end date. The shared skill extractor
populates canonical skills and per-role technologies.

By default spaCy uses a blank English pipeline, so trained NER is **not active**.
Explicit name labels are preferred, and a first-line name heuristic is flagged
for review. To enable a trained English NER pipeline, install and configure it:

```bash
python -m spacy download en_core_web_sm
export SPACY_MODEL=en_core_web_sm
```

An explicitly configured missing model causes a startup error. Nothing silently
downloads models. spaCy entities are used for names in the contact header, not
to assign employer or reference names to the candidate. See the official
[spaCy model setup](https://spacy.io/usage/models/).

### Ollama installation and small-model setup

Ollama is optional. The project works with local NLP rules when LLM mode is
disabled. To enable LLM extraction, you need the Ollama server, a downloaded
model, and exported project settings. `pip install -r requirements.txt` installs
the Python dependencies; it does not install Ollama or model weights. The
project uses Python's `urllib` HTTP client, so the `ollama` Python package is not
needed.

For this project, use `qwen2.5:0.5b`. From the project root, run:

```bash
bash scripts/setup_ollama.sh
```

The script installs Ollama if it is missing and downloads `qwen2.5:0.5b`. It may
ask for sudo access during the official installation. An existing local server
is reused; otherwise the script starts a temporary server and stops that server
when the script exits. To use the backend afterwards, keep the Ollama service
running or run `ollama serve` in another terminal. The printed exports must be
run in your backend shell; running a script cannot export settings to its parent
shell. This setup script does not install the Python project dependencies.

First install the project dependencies from the project root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Install Ollama on Linux using its [official installer](https://ollama.com/download/linux):

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama --version
```

Internet access is needed for installation and model downloads. On Linux with
systemd, check whether the installer has already started the service:

```bash
systemctl status ollama --no-pager
```

If the service exists but is stopped, start it with `sudo systemctl start ollama`.
If there is no service, run `ollama serve` in a separate terminal and leave it
running. Use one server on port 11434; an "address already in use" message usually
means a server is already running. See the [Linux setup guide](https://docs.ollama.com/linux).

Download one small model:

| Model | Approximate download | Suggested use |
| --- | --- | --- |
| `qwen2.5:0.5b` | 398 MB | This project's small-model setup option |
| `qwen2.5:1.5b` | 986 MB | Larger alternative to evaluate if memory allows |

Download sizes come from the [Ollama model tags](https://ollama.com/library/qwen2.5/tags).
They are not RAM requirements. Runtime memory also depends on context length,
parallel requests, and other running programs. These models have not been
benchmarked against this project's full extraction schema; check their output
against sample resumes.

```bash
ollama pull qwen2.5:0.5b
ollama list
```

In the terminal where you will run the backend, configure the installed model:

```bash
export RESUME_LLM_MODE=fallback
export OLLAMA_MODEL=qwen2.5:0.5b
export OLLAMA_BASE_URL=http://localhost:11434
export LLM_TIMEOUT=180
```

`LLM_TIMEOUT=180` allows more time for CPU inference; the application's default
is 60 seconds and its maximum is 300. To try the larger model instead:

```bash
ollama pull qwen2.5:1.5b
export OLLAMA_MODEL=qwen2.5:1.5b
```

Check that the server responds, then run the CLI with your actual document paths:

```bash
curl --fail http://localhost:11434/api/tags
python run.py --resume /path/to/resume.pdf --job /path/to/job.docx --full
```

The result includes `parsing.llm_used`, `warnings`, and `unresolved_fields`.
In `fallback` mode the model is called only when local results need review. For
a deliberate live extraction check, set `RESUME_LLM_MODE=always`, rerun the CLI,
and inspect `llm_used` and the warnings. Restore `fallback` afterwards. A healthy
server or an installed model alone does not prove that extraction passed schema
and evidence validation.

For the HTTP API, keep these exports in the same shell, set `ANALYZER_API_KEYS`
as shown in the backend quick start, and start or restart the backend:

```bash
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

The adapter uses Ollama's `/api/chat` endpoint with a JSON schema, `stream=false`,
and temperature zero. See [Ollama structured outputs](https://ollama.com/blog/structured-outputs).
The adapter does not install or start Ollama, download weights, or send documents
to a hosted service by default. Changing the configured URL changes the server
that receives the document.

| Setting | Default | Behavior |
| --- | --- | --- |
| `SPACY_MODEL` | unset | Blank English pipeline and local rules |
| `RESUME_LLM_MODE` | `disabled` | `disabled`, `fallback`, or `always` |
| `OLLAMA_MODEL` | unset | Required when LLM mode is enabled |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Operator-configured server |
| `LLM_TIMEOUT` | `60` | Request timeout in seconds, maximum 300 |
| `LLM_MAX_INPUT_CHARS` | `100000` | Reject oversized LLM input without truncating |

`.env.example` documents these variables. Settings read the shell environment;
`.env` files are not loaded automatically. `fallback` calls the LLM when a
candidate name is missing or uses a heuristic, or a present work/education
section has no records or missing key details. `always` requests enrichment for
every resume. The merge fills missing candidate fields, empty work/education
lists, and missing identity fields of matching records. It preserves existing
local facts, so partially parsed lists still need review. Other
resume lists are combined without duplicate text entries. Historical local
warnings remain visible even when the LLM resolves an unresolved field.

The LLM receives instructions separately from document content, returns schema
validated data, and must provide source quotes for each populated top-level
resume field. Quotes are checked against the source. It cannot supply canonical
skills or confidence scores, and proposed skill labels must occur literally in
the source. Canonical skills are always extracted through the existing shared
taxonomy. Transport errors, malformed JSON, invalid dates, unsupported evidence,
and oversized input retain local results with a warning. No response bodies or
resume content are included in those warnings.

Evidence checks confirm quote presence, **not that each fact is correctly
interpreted or attributed**. The extractor has not been benchmarked on a labeled
resume corpus. General NER, first-line names, multiline employment layout,
partial records, negated skill mentions, and the finite English starter taxonomy
remain limitations. LLM output and numeric skill scores do not verify credentials
or overall candidate suitability. Existing job parsing remains rule based;
the LLM adapter currently handles resumes only.

SOLID/DRY boundaries:

| Component | Responsibility |
| --- | --- |
| `extraction_contracts.py` | Shared small NLP and skill extractor protocols |
| `nlp_resume_extractor.py` | Local spaCy and resume section rules |
| `resume_dates.py` | Shared explicit-date normalization |
| `llm_extractor.py` | Provider-independent LLM contract and evidence checks |
| `ollama_extractor.py` | Structured-output requests and HTTP transport |
| `resume_parser.py` | Orchestration, conservative merging, shared skill extraction |
| `parser_factory.py` | Dependency composition from validated settings |

Providers and NLP pipelines can be replaced without changing matching/scoring.
No duplicate skill vocabulary or LLM scoring formula is introduced. Tests inject
model responses and transports, so they need no Ollama service, API credentials,
or trained spaCy model. Live model quality and service connectivity require a
separate run against your configured server.

```bash
python -m pytest tests/test_resume_parser.py tests/test_llm_extractor.py -q
python -m pytest -q
```
