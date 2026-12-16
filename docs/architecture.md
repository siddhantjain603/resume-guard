# Architecture

How a resume goes through resume-guard, module by module. Everything here matches the code on
the `m7-streamlit` branch. The README has the plan and the commands.

## The pipeline

```
file ──► loaders ──► injection guard ──► PII masker ──► extract (LLM) ──► validate ──► restore ──► JSON + trace
                          │ block                           ▲                │ issues
                          ▼                                 └── retry (≤ 2) ─┘
                    rejected, no model call
```

| Stage | Module | What it does | Fails by |
|---|---|---|---|
| Load | `core/loaders.py` | PDF (pypdf) or text to text. Finds white, tiny (<3 pt) and off-page text and returns it separately as `hidden`. Limits: 5 MB, 10 pages | `LoadError` (empty, too big, not a PDF) |
| Guard | `core/injection.py` | Rules on normalised text plus the hidden text. Verdict allow, flag or block | block ends the run before any model call |
| Mask | `core/pii.py` | Email, links, phone, first-line name become `EMAIL_1`, `URL_1`, `PHONE_1`, `NAME_1`. Remembers the map | an unusual format passes through unmasked |
| Extract | `core/extract.py`, `core/llm.py` | One Groq call, strict JSON schema; falls back to `json_object` mode if the provider rejects the schema | provider error is raised to the caller |
| Validate | `core/validate.py` | Date format and order, contact format, plausible year, grounding of names, skills, employers, schools against the source text | issues are sent back, up to 2 retries |
| Restore | `core/pii.py` | Puts real name, email, phone back in their own fields only | a placeholder in any other field stays a placeholder |

`services/parser.py` wires these together and records a `TraceEvent` per stage (stage, status,
latency, detail). The trace never holds personal values, only counts.

## Why the order matters

- The **guard runs before masking**, because attack wording is in the real text and masking
  must not hide it.
- **Masking runs before the model**, so email and phone never reach the provider.
- **Validation runs against the original text**, after restore, because grounding must
  compare real values with the real document.
- Retry messages are **scrubbed**: the issue list quotes the model's output, which may hold
  real values, so known values are replaced by placeholders before they go back.

## Defence levels

`services/defences.py` turns the five levels into switches (`hardened`, `check`, `guard`,
`mask`, `canary`). Each level adds one idea, so the report can say which idea did how much.
L4 also removes the canary from the prompt: a secret that is not there cannot leak.

## Schema

`schemas/resume.py`: every field is required and missing means null. Strict JSON schema mode
needs that, and it makes "the model left it out" and "the resume has none" look the same,
which is why the validator, not the schema, decides what counts as wrong. `strict_schema()`
inlines `$ref` because providers differ in how they follow references.

## Evaluation code

| Module | Role |
|---|---|
| `evaluation/dataset.py` | Ground truth first, text rendered from it in 3 layouts and 4 date styles. 60 clean, 20 attacked, 10 look-alikes. Seeded, half dev and half test |
| `evaluation/metrics.py` | Field precision, recall and F1 (micro), PII recall, guard rates, seeded bootstrap intervals |
| `evaluation/redteam.py` | Attacks, the checker in plain code (`judge_attack`), campaigns |
| `evaluation/attackers.py` | `GeminiAttacker`: a different provider writes the attacks and sees why earlier ones failed |
| `scripts/` | `parse_resume`, `red_team`, `make_dataset`, `evaluate` |

The data file is committed and a test fails if it stops matching the generator, so the data
cannot drift between runs.

## Frontend

`frontend/view.py` holds the logic (load an upload, build the preview, run a parse, return an
error without the provider message). `frontend/app.py` only draws it. The logic is tested
directly, and the page is run with Streamlit's `AppTest`. Without a key the page still shows
the guard verdict and masked text.

## Things I would say out loud in an interview

- Grounding catches a model that **invents**, not one that was **told** what to write: the
  injected sentence is part of the source text. That is why the guard exists as a separate layer.
- The guard and its test files were written by the same person. The red team and the dataset
  exist to test it from outside, and the report states N and the intervals.
- Name masking depends on the name being on the first line. The dataset puts it there every
  time, so 100% there is not a general claim.
