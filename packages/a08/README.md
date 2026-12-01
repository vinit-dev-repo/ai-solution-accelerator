# A08 ai.evals

Versioned golden datasets and a deterministic grounding and citation check for the B03 slice.
A08 scores answers it is given. It does not call a model and has no LLM judge.

- Provides `ai.evals` 0.1.0; requires `contracts.core`, `llm.gateway`, `prompts.registry`
  (declared in `module.yaml`; the scoring code uses none of them at run time).
- Settings: `config.schema.json`. Override through the C02 layers (`ACCEL__A08__ABSTENTION_TEXT`).

**Status:** built for the B03 walking skeleton, version 0.1.0. Dataset loading, validation and the
scoring rule `b03-deterministic-v1` are implemented; there is no judge other than the rule.

## What it does, in plain words

Before a change to an assistant ships, someone has to check that its answers still match the
documents. A08 holds the check. A golden dataset is a fixed list of questions, each with the
document it should cite, or an instruction that the assistant should decline. A08 runs the
assistant on each question, scores each answer with the same fixed rules, and reports the pass
rate. Because the rules are fixed, the same answers always give the same report, so a drop in
quality shows up as a changed number.

Three promises hold:

1. **No model judges the answers.** Every check is a plain rule: did it abstain, did it cite a
   listed document, did it cite a document the system actually retrieved, does the text contain
   or avoid a phrase.
2. **Citations are judged against the evidence, not the documents.** A08 never reads the document
   store. It only compares the citations with the evidence list that the caller supplies.
3. **The report has no timestamps.** The same dataset and the same answers give the same bytes.

## How it fits

![A08 overview: the caller that runs the golden set, the dataset file, the evaluator and the report it returns|700](docs/a08-overview.svg)

The numbers follow one run. B03 Assistant loads the dataset (1) and then runs it (2), supplying
the answer function. The evaluator reads and validates the YAML dataset file, scores each case,
and returns one report. The report is the only output; nothing is written to a store.

## One run, step by step

![UML sequence of one A08 run|700](docs/a08-run-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `evals.py` runs them. A case
whose answer raises or fails is still scored: it fails with `answer_raised` or `answer_failed:<code>`
and the run goes on to the next case.

## Try it on its own

`examples/quickstart.py` runs A08 alone. It needs no model, no files and no network. Three recorded
answers stand in for the assistant.

```sh
uv run --no-sync python packages/a08/examples/quickstart.py
```

```text
success pass_rate=0.666667 passed=False
trial-length  passed=True reasons=[]
trial-refund  passed=False reasons=['contains_forbidden_text']
weather       passed=True reasons=[]
```

In a solution, A08 is not constructed by hand. The solution manifest selects it and C02 binds its
port. The line from `solutions/b03/solution.yaml`:

```yaml
  - { id: A08, version: 0.1.0 }
```

## Result codes

Every call returns a C01 Result. A caller should handle these codes:

| Code | When |
|---|---|
| `resource.not_found` | `load_dataset` is given a path that does not exist |
| `validation.invalid_input` | `load_dataset`: the file is not UTF-8 text, not YAML, or does not match the dataset schema (field names are reported, never values); `run`: the context or the dataset is not valid |

A case that fails is not an error result: it is reported in the EvalReport with a reason code.

## Config keys

| Key | Default | Allowed values |
|---|---|---|
| `abstention_text` | `I can't answer that from the documents I have access to.` | non-empty string; must equal K04's `ABSTENTION` and A01's `abstention_text`. An answer equal to it (after trimming) counts as an abstention. |

## Dataset format

A YAML file, validated against `src/accel_a08/schemas/eval-dataset.schema.json` before any case runs:

```yaml
dataset_id: b03-golden        # letters, digits, . _ -
version: 0.1.0                # semantic version
threshold: 1.0                # minimum pass rate, 0 to 1
cases:
  - id: trial-length          # unique within the dataset
    question: How long is the trial?
    expect: answer            # or abstain
    expected_document_ids: [terms]   # answer cases: at least one
    must_contain: ["30 days"]        # optional, case-insensitive
    must_not_contain: ["refund"]     # optional, case-insensitive
```

An `abstain` case must not carry `expected_document_ids`, `must_contain` or `must_not_contain`.

## Scoring rule (`b03-deterministic-v1`)

An `answer` case passes when all of these hold:

- the reply is not an abstention;
- it cites at least one document in `expected_document_ids`;
- every cited document is in the answer's `evidence` (the retrieved evidence); a missing `evidence` list means nothing was retrieved;
- every `must_contain` string is present and no `must_not_contain` string is.

An `abstain` case passes when the reply abstains and has no citations.

Failed checks are reported as fixed reason codes: `abstained`, `no_citation`,
`citation_outside_evidence`, `expected_document_not_cited`, `missing_required_text`,
`contains_forbidden_text`, `not_abstained`, `abstain_with_citations`, `answer_failed:<code>`,
`answer_raised`, `malformed_answer`.

## Report

`run` returns a `Result` whose `data` is an `EvalReport`: dataset id and version, scoring rule,
threshold, total, passed cases, pass rate (rounded to six places), `passed` (pass rate at or above the
threshold), and per-case results. It holds no timestamps, so the same inputs give the same report.

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | settings of this module |
| `src/accel_a08/ports.py` | dataset, case, answer and report types |
| `src/accel_a08/evals.py` | loader, validation and scoring |
| `src/accel_a08/schemas/` | the dataset JSON Schema |
| `fixtures/a08-01/` | golden dataset, invalid dataset files, golden result (`valid/`, `invalid/`) |
| `fixtures/a08-03/cases/answers.json` | recorded answers for the golden dataset, with expected reasons |
| `tests/unit`, `tests/contract`, `tests/security` | offline tiers |
| `docs/` | the two pictures and their sources in `docs/src/` |
| `examples/quickstart.py` | the module running alone |

## Run the tests

```sh
uv run --no-sync pytest -q
```

Conformance: `uv run --no-sync python -m accel_contract_tools conformance packages/a08` from the repo root.
