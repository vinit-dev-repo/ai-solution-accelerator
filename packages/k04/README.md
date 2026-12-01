# K04 - RAG answer pipeline

Answers a question from retrieved evidence, with citations, or abstains. Provides `knowledge.rag`
0.1.0 (`RAG` in `src/accel_k04/ports.py`); requires `ai.guardrails`, `contracts.core`,
`knowledge.search` (K03), `llm.gateway` (A01) and `prompts.registry` (A02), see `module.yaml`.

**Status:** built for the B03 walking skeleton, version 0.1.0. The pipeline, the abstention rules and
the citation check are implemented; there is no streaming.

## What it does, in plain words

An assistant that answers from company documents must say where each claim comes from, and must
say so when the documents do not answer. K04 is the part that does this. It finds the best passages
for a question, gives the model those passages as numbered blocks, and asks for an answer in which
each claim carries the number of its block, such as `[1]`. Then K04 checks the reply itself. Every
number must point at a block that was really supplied. If the reply has no number, points at a
block that does not exist, or says the documents do not cover the question, the answer is the plain
abstention sentence, with no citations.

Three promises hold:

1. **No evidence, no model call.** When retrieval finds nothing, the answer is the abstention and
   the model is never asked.
2. **K04 decides the citations.** Whatever the model or the A07 hook says, a citation that K04 cannot
   match to a supplied block turns the answer into an abstention.
3. **Evidence cannot steer the prompt.** Lines in a document that look like a block header or a
   `Question:` / `Evidence:` label are quoted, so a document cannot start a block of its own.

## How it fits

![K04 overview: the answer skill that calls it, the pipeline steps, the search, prompt and model ports, the declared hook and the answer it returns|700](docs/k04-overview.svg)

The numbers follow one question. The B03 answer skill calls `answer` (1). K04 asks K03 for the best
chunks (2), reads the prompt from A02 (3), and asks A01 for a reply (4). It then checks the reply
and returns the answer. A07 is not called by K04; A01 calls it, and K04 does not rely on that call.

## One answer, step by step

![UML sequence of one K04 answer](docs/k04-answer-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `RAGService.answer` runs them. A
failed step returns its failure unchanged; a reply with a bad citation is not a failure, it is turned
into the abstention.

## Try it on its own

`examples/quickstart.py` runs K04 alone. The search, the prompt registry and the model are small
stand-ins, so it needs no database, no network and no real model.

```sh
uv run --no-sync python packages/k04/examples/quickstart.py
```

```text
cited answer       abstained=False citations=['[1]'] model_calls=1
                   text: Refunds are paid within thirty days.[1]
invented marker    abstained=True citations=[] model_calls=1
                   text: I can't answer that from the documents I have access to.
no evidence        abstained=True citations=[] model_calls=0
                   text: I can't answer that from the documents I have access to.
```

The three lines show the three outcomes: a cited answer, a reply that cites block 9 when only two
blocks exist (turned into the abstention), and a question with no evidence (no model call).

In a solution, K04 is not constructed by hand. The solution manifest selects it and C02 binds its
ports. The line from `solutions/b03/solution.yaml`:

```yaml
  - { id: K04, version: 0.1.0 }
```

## Result codes

Every call returns a C01 Result. A caller should handle these codes:

| Code | When |
|---|---|
| `auth.forbidden` | the context lacks `knowledge:read` (`retrieve` and `answer`) |
| `validation.invalid_input` | the question is empty, not a string, or longer than 2000 characters; the history is not a list, or an item has no valid role and content; the request is not an object |

Other codes come unchanged from K03 (`policy.blocked`, `resource.conflict`, `dependency.unavailable`,
and so on) and from A01 (for example a budget or refusal code). K04 does not translate them.

The answer itself is not an error. It is a success with `abstained` set to true when the evidence is
missing, the model abstains, or a citation fails the check. The `evidence` list is returned in every
case, so a caller can show the sources even for an abstention.

## Flow of `answer`

1. Scope `knowledge:read`; validate the question (1 to 2000 characters) and the history.
2. `retrieve`: K03 `query` with `top_k` and `min_score` from config.
3. No hits: return the abstention sentence. **No model call.**
4. Prompt `prompt_name` (default `knowledge.answer`) from A02. The file is shipped in
   `src/accel_k04/prompts/knowledge.answer.md`; point A02 at `accel_k04.PROMPTS_DIR`.
5. Evidence blocks, numbered in rank order, within `max_context_chars` (the first block is always
   kept, even if it is longer than the limit; later blocks that would pass the limit are left out).
   Each block is `[n] (<title>, <locator>)` followed by the chunk text. Lines of evidence text that
   look like a block header or a `Question:` / `Evidence:` label are prefixed with `> `, so retrieved
   text cannot start a block of its own. Injected instructions stay inside their block.
6. A01 `generate` with the system prompt, the history (last `history_turns` turns), and the
   user message `Question: ...` / `Evidence:` blocks. K04 asks for `temperature` 0 and
   `max_output_tokens` from config, and sends `evidence_ids` (`"1"` ... `"n"`) for the A07 hook.
   A01 drops the temperature setting for current Claude models and records a warning instead.
7. Validation (K04's own, authoritative):
   - the abstention sentence anywhere in the reply (curly apostrophe accepted) gives an
     abstention with no citations;
   - no `[n]` marker gives an abstention;
   - any marker `n` that is not one of the supplied blocks gives an abstention (for example `[9]`);
   - otherwise the answer is returned with one citation per distinct marker, in order of first use.

The answer carries `evidence` (everything supplied to the model), so a caller can show sources
even for an abstention.

## Settings

`config.schema.json`: `top_k` (1 to 50, default 5), `min_score` (-1 to 1, default 0.0),
`max_output_tokens` (1 to 8192, default 600), `prompt_name` (default `knowledge.answer`),
`max_context_chars` (default 12000), `history_turns` (0 to 20, default 6), `model`
(default empty: the gateway's default).

## How K04 and the A07 hook interact

A01 calls the A07 hook itself. K04 supplies `evidence_ids` in the LLM request so that A01 can pass
`{"text", "evidence_ids"}` to `check_response`. K04 does not depend on that call: it validates the
markers after the reply and turns any invalid citation into an abstention, whatever the hook said.

## Layout

| Path | What it is |
|---|---|
| `module.yaml`, `config.schema.json` | manifest and settings |
| `src/accel_k04/` | `__init__.py` (RAGService, create, health, `PROMPTS_DIR`), `ports.py` (`ABSTENTION`), `results.py` |
| `src/accel_k04/prompts/knowledge.answer.md` | the prompt, version 1.0.0 |
| `fixtures/k04-03`, `k04-04`, `k04-05` | C01 result fixtures |
| `tests/contract`, `tests/security`, `tests/unit` | suites; tests use fakes only |
| `docs/` | the two pictures and their sources in `docs/src/` |
| `examples/quickstart.py` | the module running alone |

## Run the tests

```sh
uv run --no-sync pytest -q     # from packages/k04
uv run --no-sync python -m accel_contract_tools conformance packages/k04   # from the repo root
```

## Deviations from DESIGN.md

- `answer` adds `evidence` (all supplied hits) to the answer for abstentions too.
- `LLMRequest` gains `evidence_ids` (an open object, so this is additive).
- No streaming (validate-or-abstain needs the whole reply).
- `retrieve` is not policy-checked beyond the read scope; the K03 project filter does the isolation.
