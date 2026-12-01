# K02 - Chunking and embeddings

Splits a parsed document into chunks and turns text into vectors. Provides `knowledge.embed`
0.1.0 (`Chunker` and `Embedder` in `accel_k02/ports.py`); requires `contracts.core`,
`knowledge.ingest` (K01) and `llm.gateway` (A01), see `module.yaml`.

**Status:** built for the B03 walking skeleton, version 0.1.0. Both providers are implemented:
`hashing` (offline, the default) and `gateway` (through A01). The hashing vectors match words and
word pairs and letter groups, not meaning, so ranking by them is only a rough first check.

## What it does, in plain words

Search needs two things from a document. It has to be cut into passages small enough to quote,
and each passage has to be turned into a list of numbers (a vector) so that passages and questions
can be compared. K02 does both. It cuts each section into windows of a fixed number of words, with
a small overlap so that a sentence at a cut is not lost, and it gives each window a stable id. It
then turns text into vectors, either with an offline method that needs no network or with the A01
gateway.

Three promises hold for both providers:

1. **The same document gives the same chunk ids.** A re-index does not change the ids, so a citation
   made from them stays valid.
2. **A vector always has the size the model reports.** A gateway reply whose model, size or count
   differs from its configuration is refused before it can reach an index.
3. **No empty text is embedded.** Text with no words is refused, never turned into a zero vector.

## How it fits

![K02 overview: the indexer and the query path that call it, the chunker, the embedder, the two providers and the result|700](docs/k02-overview.svg)

The numbers follow one document. The B03 indexer asks for the chunks (1) and then embeds them as
documents (2). When a question arrives, K03 embeds it as a query (3). The embedder uses the hashing
provider, or the A01 gateway when the solution selects it. The result is the chunk list and the
vectors.

## One encode call, step by step

![UML sequence of one K02 encode call|700](docs/k02-encode-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `Embedder.encode` runs them. A
failed check at any step returns a `failed` Result at once and nothing below it runs.

## Try it on its own

`examples/quickstart.py` runs K02 alone with the hashing provider. It needs no network and no other
module.

```sh
uv run --no-sync python packages/k02/examples/quickstart.py
```

```text
handbook:1:s1:0 | Refunds are paid within thirty days of the
handbook:1:s1:1 | of the request. Ask the finance desk for
handbook:1:s1:2 | desk for the form.
handbook:1:s2:0 | Parking permits are issued by reception on the
handbook:1:s2:1 | on the ground floor.
success {'name': 'hashing-feature', 'version': '1', 'dimension': 64} dimension 64
0.572 handbook:1:s1:0
0.509 handbook:1:s2:0
0.319 handbook:1:s1:1
validation.invalid_input
```

The second hit ranks above the third only because both share a common word with the question. This
shows the limit of the hashing provider: it counts shared words, it does not understand them. The
last line is an input with no words, which is refused.

In a solution, K02 is not constructed by hand. The solution manifest selects it and C02 binds its
port. The line from `solutions/b03/solution.yaml`:

```yaml
  - { id: K02, version: 0.1.0 }
```

## Result codes

Every call returns a C01 Result. A caller should handle these codes:

| Code | When |
|---|---|
| `validation.invalid_input` | `encode`: purpose is not `document` or `query`; texts are empty, not strings, or blank; a text has no word features (hashing); a gateway vector has the wrong size. `split`: the document is not an object, has no `document_id`/`version`, or a section has no `locator`/`text`. Creation: `chunk_words` below 1, `overlap_words` not below `chunk_words`, unknown `embedding_provider` |
| `capability.unsupported` | the `gateway` provider is chosen but `llm.gateway` is not bound |
| `internal.error` | the gateway reply has no model identity, its model differs from its configuration, or its vector count does not match the request |

The gateway's own failures (for example a budget or policy code from A01) are returned unchanged.

## Behaviour

- **Chunking** (`chunking.py`): sections are split first. A section longer than `chunk_words`
  is cut into windows that share `overlap_words` words with the next window. Chunk ids are
  `<document_id>:<version>:<locator>:<n>`, deterministic for the same document. Each chunk
  keeps the document, version, locator, heading and title, and a `sha256:` content hash.
- **Embedding providers** (`config.embedding_provider`):
  - `hashing` (default): offline feature hashing (words, word pairs, character trigrams),
    BLAKE2b buckets, L2-normalised, `hashing_dimension` (default 256). Deterministic across
    processes. Text with no word features is refused. The `purpose` is checked but does not change
    the vectors.
  - `gateway`: calls A01 `embed` with `purpose` `document` or `query`. The model name, version
    and dimension are read from `llm.capabilities()` when the embedder is built, so the index
    dimension is known before the first call. A response whose model differs from that
    configuration, whose vectors do not match the dimension, or whose count does not match the
    request, is refused.
- `model()` returns the gateway's configured identity from the start. For the hashing provider it
  is the fixed hashing identity. Without a gateway identity it returns
  `{"name": "unresolved", "version": "0", "dimension": 0}`.

## Settings

`config.schema.json`: `embedding_provider`, `chunk_words` (default 200), `overlap_words` (default
40, must be smaller than `chunk_words`), `hashing_dimension` (default 256).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest (provider `default`) |
| `src/accel_k02/` | `__init__.py` (create, health), `ports.py`, `chunking.py`, `hashing.py`, `gateway.py` |
| `fixtures/k02-01`, `fixtures/k02-04` | C01 result fixtures, `valid/` and `invalid/` |
| `tests/contract`, `tests/security`, `tests/unit` | suites; contract tests carry `task` markers |
| `docs/` | the two pictures and their sources in `docs/src/` |
| `examples/quickstart.py` | the module running alone |

## Run the tests

```sh
uv run --no-sync pytest -q                       # from packages/k02
uv run --no-sync python -m accel_contract_tools conformance packages/k02   # from the repo root
```

## Deviations from DESIGN.md

- `Chunk` has one extra field, `title` (the document title). K03 stores it so that
  `EvidenceRef.title` and K04's evidence block can show it; `Chunk` does not otherwise change.
- `Embedder.encode` takes `purpose` as a keyword (as DESIGN.md says); the default is `document`.
