# M01: conversation service

`channels.conversation` 0.1.0 (B03 walking skeleton). The conversation service: it validates a question, reads the conversation's earlier messages from A05, asks the agent (A04) with the conversation id and the history, stores the turn, appends the answer to A05 and returns the turn. It also serves the JSON API and one static demo page.

- Requires `agent.runtime` (A04), `memory.conversation` (A05), `api.http` (C10) and `contracts.core`. Optional: `persistence.sql` (C06; turns are stored in `("M01", "turns")` when bound, otherwise in process memory), `audit.sink` (C09; one entry per send, naming the conversation and outcome only) and `telemetry.core` (E01; one `conversation.turn` event per stored answer).
- Settings: `config.schema.json`. Override with `ACCEL__M01__<KEY>`.
- Providers: `default` (`src/accel_m01`). No mock provider.

**Status:** built at a minimal level for the B03 walking skeleton, version 0.1.0. Plain text only;
streaming, per-session tokens, rate and cost limits, and attachments are not built.

## What it does, in plain words

A conversation is a list of messages: a question from a user, then an answer from the assistant. This
module is the part that receives a question, makes sure it is a sensible message, gives it to the agent
together with the earlier messages of the same conversation, and keeps the question and the answer so
the next question can build on them. It also returns the newest turns for a page to show.

Three promises hold:

1. **A project sees only its own conversations.** The project comes from the caller's context, never from
   the request, and conversations and turns are kept per project.
2. **Bad input is refused before anything is read or stored.** A blank or overlong text, a text with
   control characters, or a conversation id with a slash or a space gets a `validation.invalid_input` result.
3. **An abstained answer cites nothing.** If the agent abstains, the stored turn has no citations, whatever
   the agent sent.

## How it fits

![M01 overview: the callers, the conversation service, the agent and memory ports it requires, and where turns and records go|700](docs/m01-overview.svg)

A web page or API client sends a question through the C10 routes, and a script can call the service
directly. The numbers follow one question: the service sends it to the agent (2), reads and stores the
earlier messages in memory (3), stores the turn (4) and records the audit entry and the event (5).

## One send, step by step

![UML sequence of one successful send in M01|700](docs/m01-send-sequence.svg)

Solid arrows are calls and dashed arrows are replies, in the order `service.py` runs them. The agent is asked
first, with the question and the history. Only after it replies is the turn stored, and only after that are
the question and the answer written to memory. So a failed agent reply, or a failed turn store, leaves memory
unchanged. The answer is stored twice: as a turn, and in memory with the ids of the documents it cited, so
that deleting one of those documents removes the turn from memory. If the question cannot be written to
memory after the turn is stored, the send still succeeds with a warning, and the answer is not written to
memory alone.

## Try it on its own

`examples/quickstart.py` runs the service with a stand-in agent and a stand-in memory. It sends two
questions, then one blank question, then reads the history. It needs no server, no database and no network.

```sh
uv run --no-sync python packages/m01/examples/quickstart.py
```

```text
success | Annual leave is 25 days.[1] | citations: 1
success | the agent saw 2 earlier messages
failed validation.invalid_input | the message text must not be empty
history: 2 turns, oldest question: How many days of annual leave do I get?
```

The HTTP routes are not started by this example. In a solution, the module is selected by the manifest
and its routes are bound to the C10 HTTP port, with C04 bound beside it:

```yaml
modules:
  - { id: M01, version: 0.1.0 }
```

For the walking skeleton's real run command, see `solutions/b03/README.md`.

## Result codes

The service returns C01 Results. A failure from the agent or from memory is passed on with its own code.

| Code | When |
|---|---|
| `validation.invalid_input` | the conversation id does not match the id rule; the text is not a string, is blank, is over `max_message_chars`, or has control characters; `forget_document` gets no document id |
| `internal.error` | the agent returns success but its data has no `text` string or no `citations` list (nothing is stored; the audit entry records `error`) |
| `auth.forbidden` | a route's C04 check denies the action (routes only) |
| any code from A04 or A05 | returned unchanged, for example a failed agent reply, a failed memory read, or a failed turn store. A failed memory write after the turn is stored is a success with a warning, not an error |

At start-up, `create` raises `dependency.unavailable` if `api.http` is bound without `authz.policy`, and a
`ValueError` if `agent.runtime` or `memory.conversation` is not bound. These are start-up errors, not Results.

## Behaviour

- Every operation takes the C01 `ExecutionContext`. The project comes from the context, never from the request, and conversations and turns are kept per project.
- `send` rejects, with `validation.invalid_input`: a non-string or blank text, a text longer than `max_message_chars`, text with control characters other than tab, line feed and carriage return, and a conversation id that is not 1 to 128 letters, digits, `.`, `_` or `-` (starting with a letter or digit).
- A non-success result from the agent is returned unchanged and no answered turn is stored.
- An abstained answer is stored with `abstained: true` and no citations, whatever the agent sent.
- The request and turn shapes are in `src/accel_m01/schemas/` (`send-request`, `turn`). The module enforces the same rules in code.

## Routes (C10 `api.http`)

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/conversations/{id}/messages` | `{"text": "..."}` (no other keys) | C01 Result; data is a `Turn` |
| GET | `/conversations/{id}/messages` | none | C01 Result; data is the newest `max_history_turns` turns, oldest first |
| GET | `/` | none | the static demo page (HTML) |

Both conversation routes check C04 (`conversation.send` or `conversation.read`, resource type `conversation` in the caller's project) before the service runs. `authz.policy` is therefore required whenever `api.http` is bound; without it `create` raises `dependency.unavailable` and the service does not start. The page is the only public route (`public=True` on C10) and reads no project data.

The assistant message stored in A05 carries `document_ids` (the documents it cited), so deleting one of them removes the turn from conversation memory.

The history passed to the agent is read before the current question is appended, so `AgentRequest.history` never contains the question being answered.

The page has no build step and loads nothing from outside. It shows a sign-in form (username and password) that calls `POST /auth/login` (C10). The session token it receives is kept in a script variable only: never in `localStorage`, `sessionStorage`, a cookie or the DOM. It is sent only as an `Authorization` header to its own origin. The page shows who is signed in and in which project, has a log-out button that clears the view and revokes the session, and says so when a session has ended (a 401 after login). The question box is disabled until a login succeeds. Every answer and citation is rendered with `textContent`. Elements carry `data-testid` attributes for the browser tests in `solutions/b03/web-tests`.

## Config (`config.schema.json`)

| Key | Type | Default | Allowed | Meaning |
|---|---|---|---|---|
| `max_message_chars` | integer | 4000 | 1 to 20000 | Longest accepted question, in characters |
| `history_window` | integer | 20 | 1 to 200 | Earlier messages read from A05 and passed to the agent |
| `max_history_turns` | integer | 50 | 1 to 500 | Turns returned by the history route |

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | settings |
| `src/accel_m01/ports.py` | `Conversations`, `Turn` |
| `src/accel_m01/service.py` | validation, the send flow, history |
| `src/accel_m01/store.py` | turn storage: C06 repository or memory |
| `src/accel_m01/http.py` | the three routes |
| `src/accel_m01/page.py` | the demo page |
| `src/accel_m01/results.py` | C01 Result builders |
| `src/accel_m01/schemas/` | request and turn JSON Schemas |
| `fixtures/m01-01/valid, invalid` | C01 conformance fixtures |
| `fixtures/m01-01/cases/` | request and turn golden cases (checked by the M01-01 tests) |
| `fixtures/m01-02/`, `fixtures/m01-03/cases/` | result fixtures; the route list |
| `tests/unit`, `tests/contract`, `tests/security` | pytest suites with fakes for A04, A05, C06, C10 |

## Run the tests

```sh
uv run --no-sync pytest -q
uv run --no-sync python -m accel_contract_tools conformance packages/m01
```

The tests are offline. Routes are checked by calling the registered handlers directly, not through a running server.

## Not in this module

- Streaming (M01-02 in the manual) is deferred, as the B03 design says.
- The per-session tokens, rate and cost limits, and attachments named in the manual's review notes are not built.
- The page renders plain text only; there is no Markdown rendering.
- The page's behaviour in a real browser is tested in `solutions/b03/web-tests` (Playwright), not in this package. The suite here checks the page source (sinks, headers, nonce, testids, storage) only.
