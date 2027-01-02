# Changelog

All notable changes to Vayl are documented here. This project adheres to
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **DevOps preset.** `VAYL_SLOT_SCHEMA=preset:devops` tracks environments, cloud and CI providers, on-call, SLA,
  incidents and runbooks. By [@yashdagar56](https://github.com/yashdagar56). (#133)

## [0.13.0] — 2027-01-02

A first start with the README's install command no longer crashes, and `vayl-doctor` tells you what is wrong with
a setup. No change to how facts are reconciled, and nothing to do when upgrading.

Thanks to [@yashdagar56](https://github.com/yashdagar56), who wrote `vayl-doctor` and the `vayl-demo` options.

### Added
- **`vayl-doctor`** checks the model, embedder, database and slot schema, and says what to fix. It never creates a
  database or prints credentials. (#130)
- **AutoGen tools.** `vayl.integrations.autogen.VaylMemory(...).tools()` gives an agent `remember`, `recall`,
  `history`, `forget` and `list_memories`, as the LlamaIndex adapter already does.

### Fixed
- Vayl creates the folder for its database. A first start with `VAYL_DB=~/.vayl/vayl.db`, as the README
  suggests, used to crash when `~/.vayl` did not exist.
- `vayl-demo` now handles help, version and invalid options before running the demo, and links to the quickstart.
  (#128)

## [0.12.0] — 2026-12-29

When two plain statements disagree, the newer one now wins, so the memory no longer keeps serving an old
value while it waits for a review nobody does. Erasing a fact also removes the sentence it came from, and
several processes can share one SQLite file. Some defaults changed: see Changed.

Measured with Claude Haiku 5.5 on 200 facts from a public benchmark (StaleBench) that were not used to choose
the rule: where a fact has one current value and nothing is declared, it is missed in 3% of cases, down from
47%. Still weak: a subject with several current values, such as two employers, when no slot says it is a list.
Declare such slots with `"multi": true`.

### Changed
- **The newer plain statement wins.** "X is the coach", then "Y is the coach", used to be flagged and X stayed
  current until someone reviewed it. Now Y replaces X, and X stays in history. Hedged, second-hand,
  low-confidence and pasted statements still wait, and so do gated and `critical` slots. Set
  `VAYL_CONTRADICTION=hold` for the old behaviour.
- **A slot name with the owner's name in front is the slot**: `mohamed_salah_sports_team` is `sports_team` when
  the owner is Mohamed Salah. Another person's name still makes a separate fact, and gated slots are unchanged.
- **Vayl warns when a slot schema doesn't say whether a slot is a list**, since such a slot keeps one value.
- **No preset waits for a person.** `code_status`, `kyc_status` and `risk_tolerance` are now `"auto"`, and
  `"removal"` slots (allergies) handle removals and changes like `"auto"`. A clear change applies; an
  uncertain one applies only if the second model agrees. **Without `ANTHROPIC_API_KEY` there is no
  second model**, so clear changes to these slots apply unchecked, and Vayl warns at startup. Set
  `VAYL_CONFIRM_MODE=review` to keep a person in the loop.
- **Undecided proposals expire** after `VAYL_FLAG_TTL_DAYS` (14) and stop blocking `check_before_act`.
  "May" and "wants to" now count as uncertain ("she may want DNR" applied as a change).
  Proposals on `review` slots, and under a `REVIEW` source policy, still wait.
- **`review` means a person.** The second model no longer approves changes on `review` slots.
- **`update_memory` needs `approve` on a gated slot**, since it skips the checks. Agents call `remember`.

### Security
- **`delete` also erases the sentence a fact came from.** It stayed on other facts taken from the same
  message, where recall and the database could still surface it, after a signed erasure receipt was issued.
  Those facts now lose their source sentence and keep their value. Erasures made by earlier versions
  are not revisited: use `delete_all`, or delete the remaining facts, where that matters.
- `update_memory` refuses to edit a proposal. It used to make it current beside the value it was meant
  to replace, which let an agent push its own proposal through.
- `remember(metadata=…)` can't set the keys Vayl uses itself, which could hide a proposal from the queue,
  or replace a declared slot's `category`, which could stop a critical fact from always being recalled.

### Fixed
- **Checks about the past work in the server.** `load()` leaves retired facts on disk, and three checks
  only looked at the loaded ones. A repeated message is extracted again when one of its facts has since
  changed; a repeated past fact is stored once; `"confirm": "earned"` counts rejections, reversals and
  approvals that were later replaced.
- **Several processes can share one SQLite file.** Two `vayl-mcp` processes on one `VAYL_DB` gave
  different facts the same id and broke the audit chain. The space lock is now also a file lock, in
  `<VAYL_DB>.locks/` (macOS and Linux). Ids that already collided are not repaired.
- **A source policy covers removals.** Under `AUTHORITY` or `REVIEW`, a source that may not replace a fact
  can no longer remove it, and `forget`, which carries no source, is held too. Held changes now show in
  `pending_changes` and can be approved.
- **Proposals that can no longer apply are closed** instead of staying in the queue and blocking
  `check_before_act`. A proposed removal follows its item through a dose change.
- An expired flag no longer blocks `safe_recall`.
- The second-model check covers automatic refinements, and a refined fact is embedded again.
- Above `VAYL_RECONCILE_CONTEXT` facts, the extractor's context is ranked with embeddings as documented,
  not by keywords alone. This adds one embedding call per write in a space that large.
- The graph follows `update_memory`, approvals and `purge_expired`, and removing one item of a list keeps
  the other items' edges.
- `export_memory` includes each fact's source, original sentence, time and graph triple.
- An empty `VAYL_ESCALATE_MODEL` means unset, not off.
- **With no API key and no local model, Vayl says so at once.** Storing a fact used to retry for minutes and then
  fail with a reference number.
- The Docker image includes the Postgres and Neo4j drivers, `.env` stays out of the build context, and
  the compose files pass the Anthropic, Groq, schema, proxy, graph and logging settings.

## [0.11.0] — 2026-11-11

Gated changes can now be decided without a person. A second model reads the message without seeing
the proposed change, and the change applies only when the two agree. Medication changes from free
text are safe on the clinical preset, constraints across a list are declared in the schema, and a
verdict pass catches stops and switches the first pass missed. Some defaults changed: see Changed.

### Fixed
- **Medication changes from free text wait for approval, as the clinical preset promises.** Measured
  with a real model (`benchmarks/evaluations/med_change_safety.py`), 36–43% of medication-change
  sentences changed the list with no approval, depending on the model (gpt-6-luna, gpt-5-mini,
  gpt-6-sol), most often leaving warfarin and apixaban both active after a switch. After the fix: 0 of
  1,440 trials across 24 phrasings, including 11 written after the fix, and every expected change
  reached the queue. See `benchmarks/results/med_change_safety.md`. On confirm-gated slots:
  - an addition to a slot that already holds a value is now proposed (`ADD active_medication: '…'`),
    and `confirm_change` adds it; only the first value on an empty gated slot applies directly;
  - stop language that names a current item ("warfarin stopped today", "D/C warfarin", "Coumadin
    stopped", "been off warfarin since…") is a removal proposal, even when the model files it as
    history, as an event, as a new entry or under an invented subject; a hold is not a stop, and
    hedged text ("probably … if …", "consider …") never is;
  - a future-tense order ("increase metformin to 1000 mg") goes to the queue;
  - a change the model aims at a gated fact by id goes through that fact's gate, whatever subject it
    names (previously "metformin_therapy_status" could retire metformin unreviewed);
  - status or reason values ("held_for_contrast", "acute_kidney_injury") are no longer proposed as
    medications.
- An unknown action from the extractor (`RETIRE`) no longer raises and loses the whole message; it
  maps to its meaning or is flagged.
- An exhausted OpenAI quota (`insufficient_quota`, sent as HTTP 429) is no longer retried with
  backoff, which made every call hang for minutes; it fails at once, and `health` shows the
  provider's reason ("You have no credits remaining").
- A replacement aimed at a list item that names no current entry is proposed as a new item instead
  of being stored unreviewed.
- An extraction reply cut off at the token limit now raises instead of being parsed as if complete.
- An item that ended ("ticket 4411 was resolved", "sold the T-bill") is removed from its list
  instead of being filed as history beside the still-current item.
- A refinement keeps the old value in history instead of overwriting it.
- A hedge is checked in the sentence that carries the change, not anywhere in the message, and text
  copied forward from an earlier note is judged once, so long notes raise fewer repeat questions.
- A removal whose own sentence holds or suspends the item ("held for the procedure", "suspended
  pending investigation") is left undecided, together with any change linked to it.
- Combination strengths ("5/325 mg") and fractions ("1/2 tablet") are compared as amounts, not
  read as dates.

### Added
- **Automatic mode: a blind check decides gated changes without a person.** For each message that
  changes a gated slot, a second model (`VAYL_ESCALATE_MODEL`, default `claude-sonnet-5-5` when
  `ANTHROPIC_API_KEY` is set) reads the message and states those fields as they are now, without
  seeing what was proposed. A change applies only when that reading agrees with it; otherwise it
  waits in `pending_changes` and the current value stands. Changes the gates applied by themselves
  are checked the same way. If the model cannot be reached, nothing is decided and every gated
  change from that message waits. `VAYL_ESCALATE_VOTES` asks for more than one agreeing reading.
  `VAYL_ESCALATE_MODEL=off` sends every uncertain change to a person, as before.
- **Verdict pass (`VAYL_VERDICT`, on by default with a slot schema).** A second call per message
  checks each current fact in a declared slot against the message: does it end, change or stay?
  Its answers must quote the message and still pass every gate.
- **Constraints in the slot schema.** A schema can declare "at most N current items" of a list,
  optionally within a class (the clinical preset: at most one anticoagulant). Changes from one
  message that would break a constraint come off the record as one linked proposal, approved or
  rejected whole. Approval re-checks the constraint against the record as it is then and refuses a
  break unless overridden. This replaces the hard-coded anticoagulant hold.
- **`"confirm": "earned"`.** A gated slot applies changes by itself only while the current
  extractor has earned it on that slot. The evidence is the memory's own history: an automatic
  write that is later reversed, corrected or edited counts against it. A new model starts in
  shadow, where its clear changes are queued and tagged as ones it would have applied.
- **Pasted or retrieved text only proposes.** A change to a declared slot from a `source` listed in
  `VAYL_PROPOSE_ONLY_SOURCES` (default `pasted,retrieved,web,email,document,tool`) is never applied
  directly, whatever the slot's confirm mode, because such text may carry planted instructions.
- `LLMMemory.add(text, owner=...)` tells the extractor whose record it is, with the source and the
  date, so facts about other people are not filed in the owner's slots.
- Slot options `holds` (hold words mean "no change" on this list), `future` (a future-tense value
  is current, for goals) and `phrases` (items are matched by their words, for preferences). On the
  support preset, a new preference that contradicts one on record ("call me" against "no calls") is
  checked before it stands.
- `retired_at` is recorded when a fact stops being current.
- `VAYL_PROMPT=slim` selects a shorter extraction prompt (experimental).
- A high-stakes episode harness and episode sets for the clinical, finance and support presets
  (`benchmarks/evaluations/high_stakes_episodes.py`). The episodes are agent-written and have not
  been reviewed by a domain expert; see `benchmarks/results/high_stakes_episodes.md`.
- **Automatic mode for gated slots (`"confirm": "auto"`).** A clear change applies at once and is
  marked `auto_applied` in history; only an uncertain one waits for approval: a hedge, a negation
  ("do not stop the warfarin"), a future-tense order, low confidence, a guessed action or rerouted
  subject, a stop found only by the sentence check, or a change that would leave two anticoagulants
  active (the new drug then waits with its stop, so a switch applies whole or not at all). The
  clinical preset now puts `active_medication` on `"auto"` and keeps `code_status` on `"review"`.
  `"confirm": true` still means review. `VAYL_CONFIRM_MODE=review|auto` overrides every gated slot.
  Tested by replaying 2,048 recorded model outputs (`benchmarks/evaluations/med_change_replay.py`):
  97.7% of medication changes applied automatically, none unsafe; holds, "continue" and negated
  changes never alter the record.
- `pending_changes` and `confirm_change` warn when approving a proposal would leave two
  anticoagulants current. Common anticoagulant brand names (Coumadin, Eliquis, Xarelto, Pradaxa,
  Savaysa, Lovenox) match their generic names.

### Changed
- **With a slot schema, storing a fact can take up to three model calls** instead of one: the
  extraction, the verdict pass, and the blind check on messages that change a gated slot. Set
  `VAYL_VERDICT=off` or `VAYL_ESCALATE_MODEL=off` to drop a call.
- **With `ANTHROPIC_API_KEY` set and a slot schema in use, the blind check is on by default** and
  sends the message text to Anthropic, even when another provider does the extraction. Set
  `VAYL_ESCALATE_MODEL=off` to keep that text with one provider.
- The default Anthropic model is `claude-haiku-5-5`.
- On the clinical preset, medications are now on `"auto"`: clear changes apply by themselves, so most
  medication changes no longer need a person. Set `VAYL_CONFIRM_MODE=review` to keep approving every
  change, including adding a second medication. Trusted feeds (`VAYL_TRUSTED_SOURCES`) still apply
  directly in both modes.
- More hedges count as hypothetical ("probably", " if ", "consider", "plan to", "would"), so a
  conditional sentence never triggers a removal.

## [0.10.0] — 2026-10-22

REST routes for every tool with a generated API reference, and memory backends for Google ADK,
LlamaIndex and AutoGen. No change to the MCP tools or their arguments.

### Added
- **REST routes for every tool.** `vayl-server` serves `POST /v1/tools/<name>` (the tool's arguments
  as a JSON object, `{"result": "..."}` back) and `GET /v1/tools` (the tools and their JSON Schemas).
  They sit behind the same authentication as `/mcp` and call the tools through FastMCP, so argument
  validation, capability and scope checks, auditing and metrics are identical. Errors use status
  codes: `401`, `403` (capability or scope), `404` (unknown tool), `422` (bad arguments, with `detail`).
- **An API reference generated from the code.** `openapi/generate.py` builds
  `openapi/vayl-server.yaml` and the API Reference tool pages from the tool registry: one typed
  operation per tool, with its capability, annotations and a real captured example. A test fails if
  the committed spec drifts from the tools.
- **Memory backends for Google ADK, LlamaIndex and AutoGen.** `vayl.integrations.adk.VaylMemoryService`
  is an ADK `BaseMemoryService`, `vayl.integrations.llamaindex.VaylMemory(...).block()` is a LlamaIndex
  memory block, and `vayl.integrations.autogen.VaylMemory` implements autogen-core's `Memory`. They
  store what the user says through `remember` and put `recall`'s current answer in the model's
  context before each turn, with no tool call needed. Extras: `[adk]`, `[llamaindex]`, `[autogen]`.
  AutoGen's `clear()` raises rather than erasing everything.
- **Setup pages** for VS Code, Windsurf, Zed, Cline, Continue, Codex CLI and Gemini CLI, and tested
  examples for Pydantic AI and Agno, which connect over MCP with no adapter.

## [0.9.1] — 2026-10-22

Found by testing Vayl live inside Claude Code: gpt-6 support, server instructions that tell clients
when to use memory, and model errors that explain themselves. No change to tool signatures.

### Added
- **Vayl tells MCP clients when to use it.** The server now sends MCP `instructions` at initialize:
  call `remember` when the user states or changes a decision, `recall` before answering questions
  about the project, `forget` for removals. In a live Claude Code test without them, "Remember for
  this project: our database is Postgres" went to a notes file and never reached Vayl; with them,
  Claude Code used Vayl unprompted. A `CLAUDE.md` snippet is now optional.

### Fixed
- **gpt-6 models work.** Vayl recognised only `gpt-5*` and o-series as OpenAI reasoning models, so
  `OPENAI_MODEL=gpt-6-luna` (or any gpt-6) was sent `temperature: 0` and `max_tokens`, which those
  models reject: every `remember` and `recall` failed with an HTTP error. gpt-5 and later now get
  `max_completion_tokens` and the lowest reasoning effort the family supports (`minimal` on gpt-5,
  `none` from gpt-6). `OPENAI_REASONING_EFFORT` still overrides it.
- **A rejected model call explains itself.** `health` used to report only `llm: FAIL (HTTPError)`,
  and a failing tool only an opaque reference, so a wrong key, model name or parameter looked the same.
  `health` now shows the provider's status and message (its probe carries no memory content), for
  example `llm: FAIL (HTTP 401: Incorrect API key provided …)`. A tool that fails this way names the
  HTTP status and points to `health`; it still never shows the provider's text, which can quote the
  request.

## [0.9.0] — 2026-10-22

Drops Python 3.10 and lists Vayl in the official MCP Registry. No change to the server's tools or wire
format.

### Removed
- **Python 3.10 is no longer supported**; Vayl requires Python 3.11 or newer. Python 3.10 reaches end
  of life this month, and `httpx2`, the MCP SDK's HTTP client, already requires 3.11 for its current
  releases. CI tests 3.11 and 3.12.

### Added
- Vayl is listed in the official MCP Registry as `io.github.ac12644/vayl`. `server.json` describes
  the PyPI package, and the README carries the `mcp-name` line the registry uses to verify ownership.
- `glama.json` names the maintainer for the Glama MCP directory.

### Upgrading
- On Python 3.11 or newer, nothing to do. On Python 3.10, pip keeps resolving 0.8.0; move to 3.11+
  to upgrade.

## [0.8.0] — 2026-10-21

Moves to FastMCP 4 and the MCP Python SDK v2, fixes the Python client's HTTP mode on the new SDK, and
makes the client shut down cleanly. No change to the server's tools or wire format.

### Changed
- **Moved to FastMCP 4 and MCP Python SDK v2** (`fastmcp>=4.1,<5`, `mcp>=2.3,<3`). FastMCP 4 requires
  MCP SDK v2, so the two move together. The server and its tools are unchanged on the wire. Vayl's
  pins used to exclude these majors, so it couldn't be installed next to tools that need them.
- The Python client's HTTP mode, `Vayl(url=…, api_key=…)`, uses SDK v2's `streamable_http_client`
  with an `httpx2` client carrying the API key. SDK v2 removed `streamablehttp_client`, so the old
  code failed with an `ImportError` on SDK v2.
- Pinned GitHub Actions updated to their latest releases, including CodeQL `v3` → `v4`.

### Fixed
- **The Python client shuts down completely.** `close()` used to stop its event loop without waiting
  for the session to close, and never joined its thread. A failed connection didn't clean up at all,
  leaving a running loop thread with half-open connections. On Python 3.10 (Linux) this crashed the
  interpreter at exit. `close()` now waits for the session, stops the loop and joins the thread, and a
  failed connection cleans up before raising.
- A failed client connection now raises one readable `VaylError` that names the target and the root
  cause, instead of a nested `ExceptionGroup` ("unhandled errors in a TaskGroup").
- The client reads `CallToolResult.is_error` directly. It used `getattr(result, "isError", False)`,
  which would have reported every denied or failed call as a success once the old field name was
  removed.

### Added
- A test that drives `Vayl(url=…)` against a real HTTP server, including a refused key. Nothing
  covered that path, which is how the SDK v2 break went unnoticed.

### Upgrading
- No action for servers or the stdio client.
- If your project pins `mcp<2` or `fastmcp<4` for something else, Vayl 0.8 can't share that
  environment; stay on Vayl 0.7 until you can move.
- Python 3.10 is still supported, but MCP SDK v2's HTTP library (`httpx2`) dropped 3.10 after 2.14,
  so 3.10 installs get that older version. Python 3.10 reaches end of life in October 2026, and a
  later release will require 3.11.

## [0.7.0] — 2026-09-27

Tenant isolation completed across policies, the graph, decisions, receipts, the audit log and
principal management, plus correctness fixes from a docs-against-code audit. **Read Upgrading below:
migration v2 is not additive, so back up first, and graph users rebuild the graph once.**

### Fixed
- **A same-scope COEXIST can't leave two active values.** A model that labelled a change COEXIST but
  kept the same scope left both values active (`state = Redux` and `state = Zustand`). It's now checked
  like any other change; a real COEXIST, on a different scope, still keeps both.
- `forget` on a confirm-required slot reports the queued removal ("Proposed for removal, awaiting
  approval…" or "Already awaiting approval…") instead of "Nothing matching to retract".
- `remember` no longer lists SKIP results (hypotheticals, sarcasm) under "Stored:".
- `check_before_act` and `safe_recall` list each reason once.
- `pending_changes` shows a proposed removal as `REMOVE subject: 'value'` instead of `'value' -> 'value'`.
- `delete` that erases nothing issues no signed receipt; the request is still in the audit log.
- The MCP `serverInfo.version` is Vayl's version, not FastMCP's.
- An invalid `VAYL_LOG_LEVEL` or a malformed `VAYL_OIDC_ROLE_MAP` fails at startup naming the variable.
  A malformed role map used to be ignored, giving every SSO user the default role.


### Security
- **Reconcile policies are isolated per tenant.** The policy table was keyed by
  `(user_id, agent_id, run_id)` without the tenant, so one tenant's `set_reconcile_policy` replaced
  another tenant's policy for the same `user_id`. Schema migration **v2** rebuilds the table with the
  tenant in the key and keeps existing policies.
- **Graph edges are isolated per tenant.** The Neo4j namespace had no tenant, so two tenants with the
  same `user_id` shared `recall_related` results, and erasing one tenant's user also removed the other
  tenant's edges. The namespace now starts with the tenant. `reproject_graph()` used to wipe the whole
  graph and replay only the current tenant; it now clears only that tenant's edges.
- **Decisions, receipts and audit entries are isolated per tenant.** These tables had no tenant, so a
  caller in one tenant could read another tenant's decision with `explain_decision`, verify its
  receipts with `verify_receipt`, and list its entries with `audit_log`. Schema migration **v3** adds
  a `tenant_id` column to each; every write is stamped with the caller's tenant and every lookup is
  filtered by it. The audit hash chain doesn't cover the new column, so existing chains still verify.
- **Retention purges stay inside the tenant.** `purge_expired(include_decisions / include_receipts)`
  deleted every tenant's rows; it now deletes only the caller's tenant's. The audit log is one chain
  for the whole deployment, so `include_audit` still purges it for every tenant, and now only the
  deployment operator may use it.
- **A tenant admin can no longer manage another tenant's principals.** An admin of one tenant could
  create a principal (for example, an admin key) in any other tenant, list every tenant's principals,
  and revoke any of them. A tenant admin now manages only its own tenant. The **deployment operator**
  (an admin of the `default` tenant, which includes the local stdio admin) still manages every tenant.
  `create_principal` defaults `tenant` to the caller's own.
- **Deployment-wide numbers are for the operator only.** `stats` counts every tenant's activity, so
  callers outside the `default` tenant are now denied it. `license_status` shows seats used only to
  the operator, since seats are counted across tenants.

### Added
- `vayl-migrate reproject-graph` rebuilds the graph for every tenant from the store.

### Upgrading
- **Back up the database first.** Migration v2 isn't additive: 0.6 can't write policies to the rebuilt
  table, so 0.6 refuses to start on a v2 database (the schema version check). To roll back, restore
  the backup.
- **If the graph is enabled, run `vayl-migrate reproject-graph` once after upgrading.** Edges written
  before this release use the old namespace. Until they're rebuilt, `recall_related` doesn't find them
  and erasure doesn't remove them.
- Migration v3 is additive. It adds a `tenant_id` column to `decisions`, `receipts` and `audit`, and
  existing rows are stamped `default`, which is where a single-tenant deployment's rows belong. In a
  multi-tenant deployment, rows written before the upgrade stay in `default`, so they're visible only
  to the `default` tenant.
- Single-tenant and stdio deployments behave as before.

## [0.6.0] — 2026-09-26

Closes the approval-gate gaps, fixes `vayl-server`'s HTTP transport, and corrects configuration
defaults found in a full docs-against-code audit. **Read Upgrading below**: approvals now need the
`approve` capability, and embeddings follow `OPENAI_API_KEY`.

### Security
- **Only a person can approve a gated change.** `confirm_change` and `reject_change` used to need only
  `write`, which the `agent` role has, so an agent could approve its own proposal to a confirm-required
  slot. They now need a new `approve` capability, which only the `admin` and `member` roles have. The
  approver recorded in the fact and the audit log is the authenticated caller; `decided_by` is kept
  only as a note beside it, so a caller can no longer name someone else as the approver.
- **Trusted sources are bound to a key.** A write whose `source` is listed in `VAYL_TRUSTED_SOURCES`
  skips the confirmation gate, and `source` is chosen by the caller, so any key could skip the gate by
  labelling its write `fhir`. `remember` now accepts a trusted source only from a key with that name
  (for example, an integration key created as `create_principal("fhir", role="agent")`) or a key with
  `approve`. Other callers are denied, and the denial is audited.

### Changed
- **Embeddings follow your OpenAI key.** With `OPENAI_API_KEY` set and neither `EMBED_BASE_URL` nor
  `OPENAI_BASE_URL`, chat went to OpenAI but embeddings still went to a local Ollama at
  `localhost:11434` (`nomic-embed-text`), and the OpenAI key was sent there. Without Ollama running,
  every embed call stalled on retries and recall fell back to keyword ranking. That setup, which is
  the README's MCP config and the docker-compose default, now embeds with OpenAI
  `text-embedding-3-small`. Setups that set `EMBED_BASE_URL` or `OPENAI_BASE_URL` are unchanged.
- **Every on/off setting is parsed strictly.** `VAYL_AUTH_REQUIRED`, `VAYL_GRAPH`, `VAYL_ENCRYPT`,
  `VAYL_SIGN`, `VAYL_DEDUP_PREFILTER`, `VAYL_SLOT_RESOLVE` and `OPENAI_JSON` accept
  `on/off/true/false/yes/no/1/0` in any case, and anything else fails at startup naming the variable.
  Before, `VAYL_AUTH_REQUIRED=on` and `VAYL_GRAPH=on` silently meant off, and a typo in
  `VAYL_ENCRYPT` or `VAYL_SIGN` silently meant on.

### Added
- `vayl-mcp` and `vayl-server` answer `--help` and `--version`. `vayl-mcp --help` used to start the
  stdio server and create `vayl.db` in the working directory.

### Fixed
- The Docker admin bootstrap command in README.md, DEPLOY.md and `docker-compose.yml` always returned
  "authentication required", because the image sets `VAYL_AUTH_REQUIRED=1`. It now passes
  `-e VAYL_AUTH_REQUIRED=0` for that one-off container.
- **`vayl-server` returned empty responses to every MCP call.** Requests got `200` with an empty body,
  and the server logged `ASGI callable returned without completing response`. `LimitsMiddleware` reads
  the request body to enforce the size cap, then replays it. After the replay it answered every
  further `receive()` with `http.disconnect`, so each streamed (SSE) response took the client for
  gone and cancelled itself. It now passes later calls to the real `receive()`. A new test runs a real
  MCP `tools/call` through the full HTTP stack. stdio (`vayl-mcp`) was not affected.
### Upgrading
- If you set only `OPENAI_API_KEY` and ran a local Ollama for embeddings, set
  `EMBED_BASE_URL=http://localhost:11434/v1` to keep using it. Otherwise, new facts get OpenAI vectors,
  and semantic ranking falls back to keyword ranking in any space that mixes the two sizes.
- An on/off setting with a value other than the accepted spellings now stops startup with a message
  naming it.
- Agent keys that called `confirm_change` or `reject_change` are now denied. Approve changes with a
  `member` or `admin` key.
- An integration that writes as a trusted source must use a key whose name matches the source.
- Local stdio use is unaffected: it runs as the local admin.

## [0.5.1] — 2026-09-26

A hardening patch: atomic schema migrations on SQLite and an opt-out for the in-memory decrypt caches.
No action needed to upgrade.

### Added
- `VAYL_DECRYPT_CACHE=off` turns off the decrypted-field and decoded-embedding caches, so plaintext
  stays in process memory only while a call runs. It costs speed: at 1,000 facts, `remember` goes from
  23 to 122 ms and `recall` from 59 to 273 ms. An unknown value fails at startup.

### Fixed
- **Schema migrations are atomic on SQLite.** Python's `sqlite3` module committed each schema change
  on its own, so a migration interrupted halfway left a partial schema. Pending migrations and their
  ledger rows now commit as one transaction under `BEGIN IMMEDIATE`, which also locks out other
  processes sharing the file until the migration finishes. Postgres already worked this way.
- `VAYL_VECTOR_CACHE=0` disables the vector cache instead of failing on the first recall.

## [0.5.0] — 2026-09-26

Faster tool calls on large memories, versioned schema migrations, and request-level logging for the
HTTP server. No breaking API changes; see **Upgrading from 0.4** below.

### Performance
- **Faster tool calls on large memories.** Every tool call reloads the memory space. Before this change
  it decrypted every row again and re-parsed every embedding. Short encrypted fields now go through a
  bounded ciphertext→plaintext cache. Decoded embeddings are cached by the SHA-256 of their stored text
  and carry a precomputed norm, and recall ranks with `math.sumprod` on Python 3.12+. Every hard delete
  (`delete`, `delete_all`, retention expiry) clears both caches, so erased data doesn't stay in
  process memory. At 1,000 facts, with encryption on and model calls stubbed out, median `remember`
  drops from 122 ms to 23 ms and `recall` from 444 ms to 59 ms.

### Added
- **Request IDs on the HTTP server.** Every request gets an ID, echoed in the `X-Request-ID` response
  header. A plain incoming `X-Request-ID` (up to 64 characters of `A-Z a-z 0-9 . _ : -`) is reused so
  proxy and Vayl logs line up. The ID appears on every log line written while serving that request, so
  an error `ref` shown to a client can be traced to its request. Each request also writes one access
  line at `INFO` with method, path, status and duration, and no client IP, query string or body. Health,
  readiness and metrics probes log at `DEBUG`.
- **Versioned schema migrations.** The schema is now one ordered list of migrations
  (`vayl/storage/migrations.py`), recorded in a new `schema_migrations` table and applied on startup
  under a lock (a cross-process advisory lock on Postgres). A Vayl older than the database's schema
  refuses to start instead of writing rows it doesn't understand. `vayl-migrate status` and
  `vayl-migrate up` show and apply migrations. Existing databases, including ones from releases before
  0.4, are brought to the baseline (v1) automatically, with no data changes.
- `VAYL_LOG_FORMAT=json` writes one JSON object per log line (default `text`). An unknown value fails
  at startup.
- `VAYL_VECTOR_CACHE` (default 8192): how many decoded embeddings to keep, about 6 KB each at 1536
  dimensions. A space with more embedded facts than this re-decrypts the overflow on every recall.

### Changed
- Text-format log lines now include the request ID in brackets after the logger name
  (`… INFO vayl.api.server [3f9a…]: …`), shown as `[-]` on stdio. Update any log parser that matches
  the old format, or switch to `VAYL_LOG_FORMAT=json`.

### Security
- CI now fails on a dependency with a known vulnerability (`pip-audit`) instead of warning, and GitHub
  secret scanning with push protection is on for the repository.

### Upgrading from 0.4
- No action needed. On first start, 0.5 creates `schema_migrations` and records the existing schema as
  v1. It changes no data.
- Rolling back to 0.4.0 is safe: 0.4.0 ignores the new table and reads the database as before.
- If you run several server processes on one Postgres, you can run `vayl-migrate up` once before
  rolling out. If you don't, the first process to start applies the migrations under an advisory lock.

## [0.4.0] — 2026-09-26

Framework adapters, three new presets, per-tenant isolation, and a hardening pass. Several changes are
**breaking** for misconfigured or partially-configured setups; each now fails at startup with a message
naming the setting. See **Upgrading from 0.3** below.

### Added
- **Agent-framework adapters.** `vayl.integrations.langgraph`, `.openai_agents` and `.crewai` expose the
  same memory tools (`remember`, `recall`, `history`, `forget`, `list_memories`) with the caller's scope
  bound server-side. Install with the `langgraph`, `openai-agents` or `crewai` extra. (Vercel AI SDK and
  Mastra adapters ship in the TypeScript client, `@vayl.dev/client`.)
- **Presets `coding`, `assistant` and `sales`** (`VAYL_SLOT_SCHEMA=preset:coding`, …), alongside
  `clinical`, `finance` and `support`.
- **Tenant partitioning.** A principal's `tenant` now filters every store query, so two organizations on
  one deployment never see each other's memory, even under the same `user_id`.
- `examples/coding_assistant/`: a runnable example of an agent that remembers project decisions.
- `VAYL_LOG_LEVEL` (default `WARNING`); logs go to stderr.

### Changed
- **Invalid configuration fails at startup:** unknown `LLM_PROVIDER` (it silently routed extraction to
  Anthropic), unknown `VAYL_KMS` (it silently fell back to a key file), `VAYL_KMS=vault` without
  `VAULT_TOKEN`, and malformed numeric settings.
- `health()` makes one attempt per dependency instead of backing off for minutes when one is down.

### Security
- **Erasure fails closed.** If the Neo4j graph purge fails, `delete` / `delete_all` erase nothing and
  issue **no** signed receipt, instead of a receipt for a partial erasure.
- **`NEO4J_PASSWORD` is required** when `VAYL_GRAPH=1` (it fell back to a hard-coded default). The
  shipped `docker-compose.yml` takes it from `.env` and binds Neo4j to localhost.
- **Exception text no longer leaks.** `stats()` shows error text to admins only (any role could read
  errors carrying another tenant's memory), and `ERROR` logs carry a ref, type and location, not the
  text; full detail is at `DEBUG`.
- `cryptography>=50` (PYSEC-2026-3552); `pyjwt>=2.13.0` for the `sso` extra (CVE-2022-29217).

### Fixed
- A declared single-valued slot now supersedes the old value even when a weak extractor mislabels the
  change as an event; previously both values stayed active.
- Mismatched embedding dimensions (e.g. after changing `EMBED_MODEL`) no longer produce a meaningless
  ranking; recall falls back to lexical ranking and logs it.
- `VAYL_EXTRACT_RETRIES` below 0 no longer skips extraction and crashes.

### Performance
- `load()` stays fast as a memory space's history grows: 3.2 ms instead of 93 ms with 200,000 retired
  facts in one space (SQLite, 500 active facts).

### Removed
- **`vayl.clinical`** (FHIR ingestion and discharge medication reconciliation). It was not wired into any
  MCP tool or entry point. The **`preset:clinical`** slot schema is unchanged.

### Upgrading from 0.3
1. **Back up your database.** The first start applies schema changes automatically (a `tenant_id`
   column; hot-path indexes replace `idx_space`).
2. If you set `VAYL_GRAPH=1`, set `NEO4J_PASSWORD`.
3. `LLM_PROVIDER` must be `openai`, `anthropic` or `groq`. For Ollama or vLLM, use `openai` with
   `OPENAI_BASE_URL`.
4. `VAYL_KMS` must be `file` or `vault`; `vault` requires `VAULT_TOKEN`.
5. Code importing `vayl.clinical` must vendor it. Code importing private helpers from
   `vayl.memory.llm_memory` (e.g. `_embed`, `_http_json`) should import them from
   `vayl.memory.llm_client` or `vayl.memory.retrieval`.

## [0.3.0] — 2026-07-29

Framework migration: Vayl's MCP server now runs on the maintained standalone **FastMCP** framework
instead of the bundled `mcp.server.fastmcp` (which MCP SDK 2.0 removed).

### Changed
- **Migrated to standalone FastMCP** (`fastmcp>=3,<4`). Unblocks the previous `mcp<2` cap and enables
  **one-command client install** — `fastmcp install {claude-desktop, claude-code, cursor, gemini-cli,
  mcp-json}` — plus FastMCP's auth/middleware/provider system.
- **Scope-aware SDKs.** FastMCP validates tool arguments strictly and rejects unknown ones. The
  Python and TypeScript clients now learn each tool's parameters on connect and send
  `user_id`/`agent_id`/`run_id` only to tools that accept them — so a client-wide default scope no
  longer breaks scope-less tools (`health`, `stats`, `verify_audit`, `export_public_key`, …).

## [0.2.0] — 2026-07-28

Onboarding and write-path release: try Vayl in 30 seconds, call it from Python or TypeScript, and
use a domain schema without authoring JSON.

### Added
- **`vayl-demo`** — a zero-setup, ~30-second demonstration of reconciling memory. Runs the real
  engine on a scripted conversation (no keys or network needed); `--live` uses a reachable LLM.
- **Python client `vayl.Vayl`** — a synchronous client wrapping the MCP tools so you call methods
  (`m.remember(...)`, `m.recall(...)`, `m.call(tool, ...)`) instead of `tools/call` JSON. Works over
  stdio (spawns `vayl-mcp`) or authenticated streamable-HTTP.
- **TypeScript client** (`clients/typescript`, npm `vayl`) — the same surface for TS/JS agents:
  `await Vayl.connect({...})`, `m.remember/recall/call`, stdio or HTTP.
- **Built-in slot-schema presets** — `VAYL_SLOT_SCHEMA=preset:clinical` (also `finance`, `support`)
  loads a bundled declared-slot schema, no JSON authoring required.

### Changed
- **Pre-LLM dedup** — a verbatim restatement of facts that are all still active now skips the
  extractor entirely (0 LLM calls) instead of spending one and reconciling to a no-op. Provably no
  staleness regression; disable with `VAYL_DEDUP_PREFILTER=off`.

### Infrastructure
- OpenSSF Scorecard, CodeQL (SAST), and Dependabot workflows; least-privilege and SHA-pinned CI;
  a hardened security policy with private vulnerability reporting.

## [0.1.0] — 2026-07-27

Initial public release: the reconciling-memory engine and MCP server. A new value supersedes the
old, removals retract, ambiguous input is flagged, and history stays queryable — over stdio
(`vayl-mcp`) or an authenticated team server (`vayl-server`). SQLite by default, optional Postgres;
encryption at rest, an Ed25519-signed tamper-evident audit chain, RBAC, and GDPR tools.

[0.13.0]: https://github.com/ac12644/vayl/releases/tag/v0.13.0
[0.12.0]: https://github.com/ac12644/vayl/releases/tag/v0.12.0
[0.11.0]: https://github.com/ac12644/vayl/releases/tag/v0.11.0
[0.10.0]: https://github.com/ac12644/vayl/releases/tag/v0.10.0
[0.9.1]: https://github.com/ac12644/vayl/releases/tag/v0.9.1
[0.9.0]: https://github.com/ac12644/vayl/releases/tag/v0.9.0
[0.8.0]: https://github.com/ac12644/vayl/releases/tag/v0.8.0
[0.7.0]: https://github.com/ac12644/vayl/releases/tag/v0.7.0
[0.6.0]: https://github.com/ac12644/vayl/releases/tag/v0.6.0
[0.5.1]: https://github.com/ac12644/vayl/releases/tag/v0.5.1
[0.5.0]: https://github.com/ac12644/vayl/releases/tag/v0.5.0
[0.4.0]: https://github.com/ac12644/vayl/releases/tag/v0.4.0
[0.3.0]: https://github.com/ac12644/vayl/releases/tag/v0.3.0
[0.2.0]: https://github.com/ac12644/vayl/releases/tag/v0.2.0
[0.1.0]: https://github.com/ac12644/vayl/releases/tag/v0.1.0
