# A05

Stub of `memory.conversation` (provides `memory.conversation` 0.1.0; requires `contracts.core`, `authz.policy`, `llm.gateway` and `persistence.sql` as listed in `module.yaml`).

**Status:** stub behind the real interface, version 0.1.0. It keeps histories in process memory
only; nothing is stored durably yet.

## What it does, in plain words

The assistant remembers the conversation so a follow-up question makes sense. For each
conversation it keeps what the user said and what the assistant answered, in order. When a
document is deleted, the turns that quoted it are removed too, so no answer keeps citing a
document that no longer exists.

Three promises hold:

1. **Projects stay apart.** A history belongs to one project and conversation. A deletion in one
   project never changes another project's history.
2. **Only the newest turns are read back.** A caller asks for a limit, from 1 to 200; without one,
   the configured default (20) applies. The newest messages come back, oldest first.
3. **Deletion follows the citations.** A turn that cited the deleted document goes, even when the
   turn cited several documents.

## How it fits

![A05 overview: the two callers, the memory's operations, the in-process histories and the ports it declares but does not use|700](docs/a05-overview.svg)

M01 Conversation reads a history before it answers and appends each turn (1). The B03 indexer calls
`forget_document` when a document is deleted (2). Histories live in process memory, so a restart
forgets them. The `authz.policy`, `llm.gateway` and `persistence.sql` ports in `module.yaml` are
declared but not used by the stub, so they are drawn faded.

## `forget_document`, step by step

![UML sequence of one A05 forget_document call](docs/a05-forget-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `Memory.forget_document` runs
them. A failed check returns at once with nothing removed. Another project's histories are not read.

## Try it on its own

`examples/quickstart.py` keeps three turns, deletes the document that one of them cites, and reads
the history back. It needs no ports, no database and no network.

```sh
uv run --no-sync python packages/a05/examples/quickstart.py
```

```text
['user', 'assistant', 'user']
removed: 1
['How long is the trial?', 'And parking?']
other project removed: 0
```

In a solution, the manifest selects the module:

```yaml
  - { id: A05, version: 0.1.0 }   # from solutions/b03/solution.yaml
```

## Result codes

| Code | When |
|---|---|
| `validation.invalid_input` | `append` gets no conversation ID, or a message without role `user` or `assistant` and text content; `history` gets a limit that is not a whole number from 1 to 200; `forget_document` gets no document ID |

Nothing else fails in the stub: a conversation with no history returns an empty list, and a
document that no turn cites returns 0.

- Histories are kept in memory, keyed by project and conversation. `history` returns the newest messages, oldest first. `forget_document` removes every message whose `document_id`, or whose `document_ids` (the documents an answer cited), includes the deleted document.
- The stub does not use the declared `persistence.sql` port, so a restart forgets every conversation.
- The full module adds a durable store, token-budgeted context selection, summary checkpoints, durable facts with source and time, semantic retrieval, correction, and concurrent-update deduplication.
- Settings: `config.schema.json` (`default_history_limit`, default 20). Override with `ACCEL__A05__<KEY>`.
- Providers: `default` (`src/accel_a05`).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/accel_a05/ports.py` | the `Memory` protocol and the `Message` TypedDict |
| `src/accel_a05/__init__.py` | the in-memory store |
| `fixtures/a05-01/{valid,invalid}/` | golden fixtures in the C01 fixture format |
| `tests/{unit,contract,security}/` | pytest suites |

## Run the tests

```sh
python -m pytest -q
```
