# Simple Project Guide

This guide explains what the backend does and how to use it with
**Ollama and `qwen2.5:0.5b`**. Run commands from the project folder.

## 1. What this project does

The backend reads a resume and a job description. It finds skills, compares
them, and reports matched skills, missing skills, and scores.

```text
Resume file                         Job description file
    |                                        |
Extract text                            Extract text
    |                                        |
Local NLP rules                         Job parsing rules
    |
Optional LLM extraction
    |                                        |
Shared skill names from the taxonomy----------+
                         |
                 Match and calculate
                         |
                JSON result or saved report
```

The project is backend only. You can use the command line or the HTTP API.

## 2. Understand the names

| Name | Simple meaning | Role in this project |
| --- | --- | --- |
| NLP | Processing human language | Local rules extract resume details |
| spaCy | A Python NLP library | Can identify names when a trained model is configured |
| LLM | A language model | Can help extract missing resume details |
| Ollama | A program that runs LLMs | Runs the selected model on your computer |
| `qwen2.5:0.5b` | The selected small language model | Produces structured resume information |
| Taxonomy | A list of known skills and aliases | Gives resumes and jobs the same skill names |

**Ollama and Qwen are separate:** Ollama runs the Qwen model.

Installing the Python `ollama` package would not install the Ollama server or
download Qwen. This backend calls the server directly through Python's `urllib`.

## 3. Install the Python dependencies

Use Python 3.11 or newer:

```bash
python --version
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If your Linux system uses `python3` instead of `python`, use `python3` for the
first two commands. Once the virtual environment is active, use `python`.

`requirements.txt` installs the Python libraries. It does not install Ollama,
download model weights, or install the system Tesseract OCR program.

## 4. Install Ollama and download the small model

Run the setup script once:

```bash
bash scripts/setup_ollama.sh
```

The script:

1. Checks for `curl`.
2. Installs Ollama with its official installer if Ollama is missing.
3. Connects to the local Ollama server, or starts a temporary server.
4. Downloads `qwen2.5:0.5b`.
5. Prints the settings to use with the backend.

Internet access is needed for the installer and model download. Installation
may ask for sudo access. If `curl` is missing on Debian/Kali/Ubuntu, install it:

```bash
sudo apt-get install curl
```

The model download is about 398 MB according to the
[Ollama model library](https://ollama.com/library/qwen2.5/tags). This is disk
download size, not the total memory needed while running. Input length and
other running programs also affect memory use.

## 5. Keep the Ollama server running

If the setup script started a temporary server, it stops that server when the
script finishes. An existing service is left running.

Check whether your server is available:

```bash
curl --fail http://localhost:11434/api/tags
```

If it cannot connect, open another terminal and run:

```bash
ollama serve
```

Leave that terminal open. If you get an "address already in use" error, check
the API again: another server may already be using the port.

On a system with an installed Ollama service, you can use this instead:

```bash
sudo systemctl start ollama
```

Check that the model appears in the list:

```bash
ollama list
```

## 6. Enable the model for this project

In your **backend terminal**, run:

```bash
source .venv/bin/activate
export OLLAMA_MODEL=qwen2.5:0.5b
export RESUME_LLM_MODE=fallback
export OLLAMA_BASE_URL=http://localhost:11434
export LLM_TIMEOUT=180
```

These settings apply to programs started from this terminal. Run them again
when opening a new backend terminal, or configure them in your own shell setup.

**The backend does not automatically read `.env` files.** Editing `.env.example`
alone does not enable the model. The setup script prints exports but cannot
change its parent terminal's environment.

| Setting | Meaning |
| --- | --- |
| `OLLAMA_MODEL` | The exact installed model name |
| `RESUME_LLM_MODE` | When the backend may call the LLM |
| `OLLAMA_BASE_URL` | Address of the Ollama server |
| `LLM_TIMEOUT` | Maximum request time in seconds; the application allows up to 300 |

## 7. Choose the LLM mode

| Mode | What happens |
| --- | --- |
| `disabled` | Local parsing only; no LLM request |
| `fallback` | Calls the LLM when the name is missing/heuristic or key work/education details are unresolved |
| `always` | Requests LLM extraction for every nonempty resume |

Use `fallback` for normal experiments. To deliberately check a live model call,
temporarily use:

```bash
export RESUME_LLM_MODE=always
```

After your check, return to:

```bash
export RESUME_LLM_MODE=fallback
```

The report's `parsing.llm_used` is true only after the response is accepted.
If extraction fails, local results remain and a warning is returned. In fallback
mode, false can also mean that no LLM call was needed.

## 8. Run an analysis

Replace the paths with your real files:

```bash
python run.py \
  --resume /path/to/resume.pdf \
  --job /path/to/job.docx \
  --full
```

Supported CLI inputs are PDF, DOCX, and UTF-8 TXT. Without `--full`, the CLI
returns the skill-only analysis. With `--full`, it also returns experience and
education checks and an overall score. Omit `--job` to parse a resume only.

To save the printed result yourself:

```bash
python run.py --resume /path/to/resume.pdf --job /path/to/job.docx --full > result.json
```

The CLI does not automatically save records to SQLite. The HTTP API does.

## 9. Try a small example without your own documents

Create two temporary text files:

```bash
cat > /tmp/demo-resume.txt <<'EOF'
Name: Jane Doe
Skills: Python, SQL
EOF

cat > /tmp/demo-job.txt <<'EOF'
Requirements:
Python
Docker
Preferred:
SQL
EOF
```

Run the example:

```bash
python run.py --resume /tmp/demo-resume.txt --job /tmp/demo-job.txt --full
```

With local parsing, Python is matched, Docker is missing, and preferred SQL is
matched. The skill score is **60**. No numeric experience or degree requirement
exists, so the overall score uses skills alone and is also **60**.

The explicit name and simple structure may not trigger an LLM call in fallback
mode. Use `always` if you want to check Qwen, and inspect the response and warnings.

## 10. Understand the calculations

### Skill score

```text
Required coverage = matched required groups / total required groups x 100
Preferred coverage = matched preferred groups / total preferred groups x 100

Skill score = required coverage x 0.8 + preferred coverage x 0.2
```

For the example above:

```text
Required: Python matched, Docker missing = 1 / 2 = 50%
Preferred: SQL matched                  = 1 / 1 = 100%
Skill score                            = 50 x 0.8 + 100 x 0.2 = 60
```

If only required or only preferred skills exist, that category gets the full
effective weight. A simple "Python or SQL" requirement counts as one group.

For a generic `Skills` list without priorities, candidate reports may show
unweighted coverage. Check `skill_score_basis`: `unweighted_mentions` is
different from `weighted_requirements`. Conflicts and complex alternatives
can leave the score unavailable.

### Experience, education, and overall score

Experience uses dated employment and required numeric minimums. Overlapping
jobs count once. Education uses stated degree levels and fields. Each dimension
scores the percentage of its known checks met; if any check is unknown, that
dimension is unavailable.

```text
Overall score = skill score x 0.7
              + experience score x 0.2
              + education score x 0.1
```

Only available dimensions contribute. Their weights are normalized and returned
in `effective_weights`. A missing dimension is not automatically zero. This can
make candidates with different amounts of information difficult to compare.

**The LLM does not calculate these scores. Python rules calculate them.**

## 11. What NLP and the LLM each do

| Step | Implementation |
| --- | --- |
| Clean text | Normalize Unicode, spacing, and line breaks |
| Local parsing | Use English headings, regular expressions, and date rules |
| Name recognition | Use explicit labels, optional spaCy entities, or a heuristic |
| Optional LLM | Request structured JSON and supporting source quotes |
| Validation | Check schema, quote presence, and literal skill labels |
| Merge | Fill selected missing information while preserving explicit local facts |
| Skill extraction | Match the shared taxonomy, independent of the LLM's skill list |
| Scoring | Apply deterministic Python calculations |

By default, spaCy loads a blank English pipeline. A trained NER model is not
automatically installed. Ollama setup does not install a spaCy model.

Qwen receives the cleaned resume and a JSON schema. The adapter uses temperature
zero, no streaming, and a default maximum input of 100,000 characters. That
character limit does not guarantee that the input, schema, and output fit the
model's context window.

Source quotes help trace output, but the current validation does not prove every
fact is correct. The small model's real extraction accuracy needs testing.

## 12. Important files

| File | Responsibility |
| --- | --- |
| [run.py](run.py) | Command-line entry point |
| [scripts/setup_ollama.sh](scripts/setup_ollama.sh) | Install Ollama if missing and pull `qwen2.5:0.5b` |
| [app/core/config.py](app/core/config.py) | Read and validate environment settings |
| [app/services/parser_factory.py](app/services/parser_factory.py) | Connect configured parsing services |
| [app/services/resume_parser.py](app/services/resume_parser.py) | Coordinate NLP, LLM, validation, and merging |
| [app/services/nlp_resume_extractor.py](app/services/nlp_resume_extractor.py) | Local resume extraction |
| [app/services/ollama_extractor.py](app/services/ollama_extractor.py) | Send structured extraction requests to Ollama |
| [app/services/llm_extractor.py](app/services/llm_extractor.py) | Validate LLM evidence |
| [app/services/jd_parser.py](app/services/jd_parser.py) | Parse job descriptions using local rules |
| [app/services/analysis_service.py](app/services/analysis_service.py) | Combine matches, scores, and checks |
| [app/main.py](app/main.py) | Create the FastAPI backend |
| [README.md](README.md) | Full API, OCR, and implementation reference |

## 13. Use the API instead of the CLI

After exporting the LLM settings in your backend terminal:

```bash
export ANALYZER_API_KEYS="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Keep your API key. Use the same key on later runs to access the same saved
records; generating a new key creates a different data scope.

Visit `http://127.0.0.1:8000/docs` for the generated API reference. Authorize
requests with your bearer API key. The API supports uploads, saved reports,
ranking, and summary counts. Parsed records are saved in SQLite; original
uploaded files are not retained.

## 14. Common problems

| Problem | What to check |
| --- | --- |
| `ollama: command not found` | Run `bash scripts/setup_ollama.sh` and check the installation output |
| Cannot connect to port 11434 | Start the Ollama service or run `ollama serve` |
| Model is missing | Run `ollama pull qwen2.5:0.5b`, then check `ollama list` |
| Settings seem ignored | Export them in the terminal that starts the backend; `.env` is not loaded |
| `llm_used` is false | Check mode, warnings, and unresolved fields; fallback may skip the call |
| Request times out | Check server logs and available memory; timeout can be increased up to 300 seconds |
| Scanned PDF has no text | Optional OCR needs system Tesseract and CLI `--ocr` or API OCR configuration |
| API returns 401 | Send the configured bearer API key |
| An extracted fact is wrong | Check the source and parsing report; schema validity does not prove accuracy |

## 15. Tests and current limits

```bash
python -m pytest -q
python evaluate.py --dataset data/evaluation/synthetic.json
```

Automated LLM tests use mocked responses, not a downloaded live model. The
evaluation examples are synthetic and do not establish real-resume accuracy.

Known review findings include incomplete negation handling, weak fact-to-quote
validation, limited merging of existing records, and some incorrectly scored
specific experience or conflicting education requirements. Rankings can also
use different effective weights when candidate details are missing. Treat
results as explainable project output that needs review.
