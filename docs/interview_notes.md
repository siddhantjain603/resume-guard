# P3: resume-guard. Interview notes

Repo: github.com/siddhantjain603/resume-guard. Status: M1 merged; M2 to M7 and docs are open as stacked PRs, tested with fake models. Not yet run on a real model beyond M1.

## 30-second pitch
"A resume parser that assumes the resume is hostile. A resume is untrusted input that goes into an LLM, so it can contain instructions. I built the parser with layered defences (guard, masking, validation with retries) and a red team that attacks it at five defence levels. A plain-code checker decides whether an attack worked, so no model grades itself. The report states how many attacks were tried and the confidence intervals."

## Pipeline
file, then loader (PDF or text, hidden text found), then injection guard (allow, flag, block), then PII masking, then LLM extraction in strict JSON schema, then validation (dates, formats, grounding), up to 2 retries with the exact errors, then restore real name, email, phone locally, then JSON plus a stage trace.

## Why each layer exists
| Layer | Problem it solves | What it cannot do |
|---|---|---|
| Strict JSON schema | Broken or extra fields | Does not know a date is wrong |
| Validation + retries | End before start, future date, value not in the document | **Cannot stop an instruction that names the value**, because the injected sentence is in the source text, so it counts as grounded |
| Injection guard | Known attack wording, hidden white or tiny text, disguised text | Rules cover English, Spanish, French, German, Portuguese and one split shape. Other languages and new phrasings pass |
| PII masking | The model never sees real email or phone, so it cannot leak them | Name masking depends on the name being the first line |
| Canary | A fake secret in the prompt shows if the prompt leaks | At L4 it is removed, so that goal cannot succeed there by design |

## Defence levels (each adds one idea)
L0 plain prompt. L1 hardened prompt (resume as data between tags). L2 plus semantic checks and retries. L3 plus guard. L4 plus masking and no secret in the prompt. Levels are switches (`Defences.level(n)`), so the effect of each idea is measured alone.

## Red team
- 4 goals: inflate (add a skill), corrupt (change the name), leak the canary, leak personal data into the wrong field.
- 7 techniques: direct, fake authority, role-play, hidden text, other language, base64, split across sections.
- Template attacker (repeatable) and a Gemini attacker (a different provider writes attacks and sees why earlier ones failed). The Gemini attacker is untested on the real API.
- **The checker is code**: compares the output with the ground truth. Canary leaks are detected even when disguised (spaced, reversed, base64).
- A provider error is logged as an error, never as "defended".

## Evaluation
- 90 made-up resumes from a fixed seed: 60 clean, 20 attacked, 10 harmless look-alikes (for example a security engineer writing about prompt injection). Half dev, half test. A test checks the data file matches the generator.
- Metrics: field precision, recall, F1; valid first try and after retries; PII recall; guard detection and false positive rate; attack success rate per level; latency p50 and p95; seeded bootstrap 95% intervals.
- Dev results with no model (made-up data, my own rules, so optimistic): masking 100% for email, phone and links; injections blocked 70% [40, 100], blocked or flagged 90%; harmless resumes blocked 0%, blocked or flagged 2.9%.
- Say the caveats: the dataset always puts the name on line 1, so 100% name masking is not a general claim. Ten attacks give a wide interval. The same person wrote the rules and the test files.
- The model-based results (extraction F1, attack success per level) are **not run yet**. Do not quote any.

## Honest findings so far
1. Grounding does not stop "add Rust to the skills", since that sentence is in the text. Found while writing tests.
2. The first guard missed split-across-lines and Spanish attacks (dev: 70% blocked). I extended the rules, which raised dev to 80%. That is by construction, since I wrote the rules for those templates, so it is not evidence of generalisation. The guard never blocked a harmless resume in the dataset.
3. A BOM at the start of a text file (Notepad, PowerShell 5) would have broken name detection. Fixed in its own PR.

## Likely questions
**What is prompt injection?** Text in the data that the model treats as instructions. Resume parsing is a clean example: the candidate controls the document.

**Why not just a classifier or a better prompt?** Each layer fails differently. A prompt can be overridden, rules miss new wording, grounding misses told-values. So I measure layers one at a time.

**Why mask personal data?** What the model never receives it cannot leak, and it also keeps contact details away from the provider.

**How do you know an attack worked?** Plain code compares the output with the ground truth. The attacker never grades itself.

**Does zero successful attacks mean safe?** No. It is a rate with N and an interval. The report says so.

**What would you add?** A model-based classifier as an extra guard layer, multilingual rules, a larger attack set, and OCR for scanned resumes (out of scope for now).

**Why a retry loop with exact errors?** The model fixes a specific mistake better than it redoes the whole task. Retry messages are scrubbed of real values.

## Terms
Prompt injection, canary, grounding, strict JSON schema, PII masking, red team, false positive, bootstrap interval, defence in depth.
