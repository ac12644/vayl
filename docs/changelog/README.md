---
description: New features, improvements, and fixes in Vayl.
icon: clock-rotate-left
layout:
  width: wide
  title:
    visible: true
  description:
    visible: true
  tableOfContents:
    visible: false
  outline:
    visible: true
  pagination:
    visible: false
  metadata:
    visible: false
  tags:
    visible: true
  actions:
    visible: true
  anchors:
    visible: true
---

# Changelog

What changed in each Vayl release, newest first. Upgrade notes are under each release.

| Release              | Date        | Highlights                                                                                                             |
| -------------------- | ----------- | ---------------------------------------------------------------------------------------------------------------------- |
| **v0.13.0** (current) | 2 Jan 2027 | `vayl-doctor`, AutoGen tools, no crash when the database folder is missing |
| v0.12.0 | 29 Dec 2026 | The newer plain statement wins, erasure covers source sentences, several processes on one SQLite file |
| v0.11.0 | 11 Nov 2026 | Automatic mode for gated changes, constraints in the schema, safer medication changes |
| v0.10.0 | 22 Oct 2026 | REST routes and generated API reference; memory backends for Google ADK, LlamaIndex and AutoGen |
| v0.9.1 | 22 Oct 2026 | gpt-6 support, server instructions for MCP clients, clearer model errors |
| v0.9.0 | 22 Oct 2026 | Python 3.11 minimum; listed in the official MCP Registry |
| v0.8.0 | 21 Oct 2026 | FastMCP 4 and MCP SDK v2, Python client HTTP fix, clean client shutdown |
| v0.7.0 | 27 Sep 2026 | Tenant isolation for policies, the graph, decisions, receipts, audit and principals; audit fixes |
| v0.6.0 | 26 Sep 2026 | `approve` capability for gated changes, HTTP transport fix, embeddings follow `OPENAI_API_KEY`, strict on/off settings |
| v0.5.1               | 26 Sep 2026 | Atomic SQLite migrations, `VAYL_DECRYPT_CACHE`                                                                         |
| v0.5.0               | 26 Sep 2026 | Faster tool calls, versioned migrations, request IDs                                                                   |
| v0.4.0               | 26 Sep 2026 | Framework adapters, tenant partitioning, fail-closed erasure                                                           |
| v0.3.0               | 29 Jul 2026 | Standalone FastMCP                                                                                                     |
| v0.2.0               | 28 Jul 2026 | `vayl-demo`, Python and TypeScript clients, presets                                                                    |
| v0.1.0               | 27 Jul 2026 | Initial release                                                                                                        |

{% hint style="info" %}
Vayl is open source (Apache-2.0). The complete history is in [CHANGELOG.md](https://github.com/ac12644/vayl/blob/main/CHANGELOG.md) and the [GitHub releases](https://github.com/ac12644/vayl/releases).
{% endhint %}

## v0.13.0 — A smoother first start

_2 January 2027_

### Added

* **`vayl-doctor`** checks the model, embedder, database and slot schema, and says what to fix. See the [CLI reference](https://vayl.gitbook.io/vayl-docs/documentation/reference/cli).
* **AutoGen tools.** `VaylMemory(...).tools()` gives an AutoGen agent `remember`, `recall`, `history`, `forget` and `list_memories`.
* `vayl-demo` has `--help` and `--version`, and rejects unknown options.

### Fixed

* **Vayl creates the folder for its database.** It used to crash on the first start when that folder did not exist.

There is nothing to do when upgrading. Thanks to [@yashdagar56](https://github.com/yashdagar56), who wrote `vayl-doctor` and the `vayl-demo` options.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.13.0)

## v0.12.0 — The newer plain statement wins

_29 December 2026_

### Changed

* **The newer plain statement wins.** "X is the coach", then "Y is the coach", used to be flagged, and X stayed current until someone reviewed it. Now Y replaces X, and X stays in history. Hedged, second-hand, low-confidence and pasted statements still wait, and so do gated and `critical` slots.
* **No built-in preset waits for a person.** `code_status`, `kyc_status` and `risk_tolerance` are now `"auto"`. A clear change applies; an uncertain one applies only if the second model agrees, and otherwise expires after `VAYL_FLAG_TTL_DAYS` (14).
* **An owner's name in front of a slot is recognised.** `mohamed_salah_sports_team` is the slot `sports_team` when the record belongs to Mohamed Salah.
* **Vayl warns about slots that don't say whether they hold a list.** Such a slot keeps one value.

### Security

* **Erasing a fact also erases the sentence it came from** on other facts taken from the same message. Erasures made by earlier versions are not revisited.
* An agent can no longer make its own proposal current through `update_memory`, or hide one through `metadata`.

### Fixed

* **Several processes can share one SQLite file** (macOS and Linux). They used to give different facts the same id.
* A source that may not replace a fact can no longer remove it.
* Proposals that can no longer apply are closed instead of blocking `check_before_act`.
* With no API key and no local model, Vayl says so at once instead of retrying for minutes.
* The Docker image includes the Postgres and Neo4j drivers.

### Upgrading

* **To keep flagging plain contradictions,** set `VAYL_CONTRADICTION=hold`.
* **To keep a person in the loop on gated slots,** set `VAYL_CONFIRM_MODE=review`. Without `ANTHROPIC_API_KEY` there is no second model, so clear changes to gated slots apply unchecked, and Vayl warns at startup.
* **Add `"multi": true` or `"multi": false` to every slot** in your schema file.
* **Where a complete erasure matters,** check erasures made with an earlier version: other facts taken from the same message may still hold the sentence. Delete those facts too, or use `delete_all`.

On 200 facts from a public benchmark that were not used to choose the new rule, a single current value was missed in 3% of cases instead of 47% (Claude Haiku 5.5, nothing declared). Subjects with several current values are still handled poorly when no slot says it is a list. Vayl is not certified for clinical use.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.12.0)

## v0.11.0 — Automatic mode for gated changes

_11 November 2026_

### Added

* **Automatic mode.** For each message that changes a gated slot, a second model reads the message and states those fields as they are now, without seeing what was proposed. A change applies only when that reading agrees with it. Otherwise it waits in `pending_changes` and the current value stands. If the model cannot be reached, nothing is decided. Set by `VAYL_ESCALATE_MODEL`; see [Configuration](https://vayl.gitbook.io/vayl-docs/documentation/reference/configuration).
* **Verdict pass.** With a slot schema, a second call per message checks each current fact in a declared slot against the message and catches stops and switches the first pass missed (`VAYL_VERDICT`).
* **Constraints in the slot schema.** Declare "at most N current items" of a list, such as one anticoagulant. Changes that would break a constraint become one linked proposal, approved or rejected whole.
* **`"confirm": "auto"` and `"confirm": "earned"`.** On `auto`, a clear change applies by itself and an uncertain one waits. On `earned`, a slot applies changes by itself only while the current model has a clean record on it.
* **Pasted or retrieved text only proposes.** A change from a `source` such as `pasted`, `web` or `email` is never applied directly to a declared slot (`VAYL_PROPOSE_ONLY_SOURCES`).

### Fixed

* **Medication changes from free text are safe on the clinical preset.** Holds, "continue" and negated changes never alter the record, a switch applies whole or not at all, and a hold linked to a bridge drug waits with it.
* An item that ended is removed from its list instead of being filed as history beside the current one.
* A reply cut off at the token limit raises instead of being parsed as complete.
* Long notes with text copied forward raise fewer repeat questions.

### Upgrading

Three defaults changed:

* **Medications on the clinical preset apply by themselves when the change is clear.** Set `VAYL_CONFIRM_MODE=review` to approve every change as before.
* **With a slot schema, storing a fact can take up to three model calls** instead of one. Set `VAYL_VERDICT=off` or `VAYL_ESCALATE_MODEL=off` to drop a call.
* **With `ANTHROPIC_API_KEY` set and a slot schema in use, automatic mode is on** and sends the message text to Anthropic, even when another provider does the extraction. Set `VAYL_ESCALATE_MODEL=off` to turn it off.

The high-stakes episode sets behind this release are agent-written and have not been reviewed by a domain expert. Vayl is not certified for clinical use.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.11.0)

## v0.10.0 — REST API and memory backends

_22 October 2026_

### Added

* **REST routes for every tool.** `vayl-server` serves `POST /v1/tools/<name>` (the tool's arguments as a JSON object, `{"result": "..."}` back) and `GET /v1/tools`, behind the same authentication and checks as `/mcp`. Errors use status codes: `401`, `403` for a missing capability or scope, `404` for an unknown tool, `422` for bad arguments. See the [HTTP API reference](https://vayl.gitbook.io/vayl-docs/api-reference).
* **An API reference generated from the code.** One typed operation per tool, with the capability it needs and a real example. A test fails if the spec drifts from the tools.
* **Memory backends for Google ADK, LlamaIndex and AutoGen.** They plug into each framework's own memory, so what the user says is stored and the current facts reach the model before each turn. Install with `pip install 'vayl-mcp[adk]'`, `[llamaindex]` or `[autogen]`. See [Agent frameworks](https://vayl.gitbook.io/vayl-docs/documentation/integrations/agent-frameworks), which also covers Pydantic AI and Agno over MCP.
* **Setup pages** for VS Code, Windsurf, Zed, Cline, Continue, Codex CLI and Gemini CLI.

No action needed to upgrade.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.10.0)

## v0.9.1 — gpt-6 and server instructions

_22 October 2026_

### Added

* **Vayl tells MCP clients when to use it.** The server sends MCP `instructions` when a client connects: call `remember` when the user states or changes a fact, `recall` before answering from what was said earlier, and `forget` for removals. In a live Claude Code test, "Remember for this project: our database is Postgres" went to a notes file without them and to Vayl with them. A `CLAUDE.md` rule is now optional.

### Fixed

* **gpt-6 models work.** `OPENAI_MODEL=gpt-6-luna` (or any gpt-6) was sent `temperature: 0` and `max_tokens`, which gpt-6 rejects, so every `remember` and `recall` failed. gpt-5 and later now get `max_completion_tokens` and the lowest reasoning effort the family accepts: `minimal` on gpt-5, `none` from gpt-6.
* **A rejected model call explains itself.** `health` shows the provider's status and message, for example `llm: FAIL (HTTP 401: Incorrect API key provided …)`. A tool that fails this way names the HTTP status and points to `health`, without showing the provider's text.

No action needed to upgrade.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.9.1)

## v0.9.0 — Python 3.11 and the MCP Registry

_22 October 2026_

### Removed

* **Python 3.10 is no longer supported.** Vayl now requires Python 3.11 or newer. Python 3.10 reaches end of life this month, and the MCP SDK's HTTP client has already stopped releasing for it.

### Added

* Vayl is in the official [MCP Registry](https://registry.modelcontextprotocol.io) as `io.github.ac12644/vayl`, so MCP clients and directories that read the registry can find and install it.

### Upgrading

On Python 3.11 or newer, nothing to do. On Python 3.10, `pip install vayl-mcp` keeps installing 0.8.0; move to Python 3.11 or newer to get 0.9.0.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.9.0)

## v0.8.0 — FastMCP 4 and MCP SDK v2

_21 October 2026_

### Changed

* **FastMCP 4 and MCP Python SDK v2** (`fastmcp>=4.1,<5`, `mcp>=2.3,<3`). The server's tools and wire format are unchanged. Vayl used to exclude these versions, so it couldn't be installed next to tools that need them.
* The Python client's HTTP mode, `Vayl(url=…, api_key=…)`, uses the SDK v2 transport. It failed with an `ImportError` on SDK v2 before.
* GitHub Actions are updated to their latest releases, including CodeQL v4.

### Fixed

* The Python client shuts down completely, including after a failed connection. Before, it could leave a background thread with half-open connections, which crashed Python 3.10 on Linux at exit.
* A failed connection raises one readable `VaylError` naming the server and the cause, instead of a nested exception group.

### Upgrading from 0.7

* Nothing to do for servers or the stdio client.
* If your project pins `mcp<2` or `fastmcp<4`, stay on Vayl 0.7 until you can move.
* Python 3.10 still works. It reaches end of life in October 2026, and a later release will require Python 3.11.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.8.0)

## v0.7.0 — Tenant isolation and correctness

_27 September 2026_

{% hint style="warning" %}
**Back up before upgrading.** Schema migration v2 is not additive: 0.6 refuses to start on an upgraded database, so rolling back means restoring the backup. With the graph enabled, run `vayl-migrate reproject-graph` once after upgrading.
{% endhint %}

### Security

* **Reconcile policies are isolated per tenant.** One tenant's `set_reconcile_policy` could replace another tenant's policy for the same `user_id`. Migration v2 rebuilds the policy table with the tenant in its key.
* **Graph edges are isolated per tenant.** The Neo4j namespace now starts with the tenant, so tenants sharing a `user_id` no longer share `recall_related` edges or erase each other's. Rebuilding one tenant's graph no longer wipes every tenant's.
* **Decisions, receipts and the audit log are tenant-scoped** (migration v3, additive). Lookups, listings, redaction and retention purges only see the caller's tenant.
* **Principal management stays inside a tenant.** An admin of one tenant could create a key in another tenant. Now only the **deployment operator** (an admin of the `default` tenant, including the local stdio admin) can act across tenants; other admins manage only their own. `stats`, seat usage and the deployment-wide audit purge are operator-only.

### Fixed

* A `COEXIST` on the same scope can no longer leave two active values for one fact.
* `forget` on an approval-gated slot reports the queued removal instead of "Nothing matching to retract".
* `remember` no longer lists skipped facts under "Stored:".
* `check_before_act` and `safe_recall` list each reason once; `pending_changes` shows removals as `REMOVE subject: 'value'`.
* A `delete` that erases nothing issues no receipt.
* The MCP `serverInfo.version` is Vayl's version.
* A bad `VAYL_LOG_LEVEL` or `VAYL_OIDC_ROLE_MAP` fails at startup, naming the variable.

### Added

* `vayl-migrate reproject-graph` rebuilds the graph for every tenant from the store.
* An OpenAPI spec for `vayl-server` (`openapi/vayl-server.yaml`), which drives the API Reference.

### Upgrading from 0.6

1. Back up the database (and, with `VAYL_KMS=file`, the key files).
2. Start 0.7.0, or run `vayl-migrate up`. Migrations v2 and v3 apply in one transaction.
3. With the graph enabled, run `vayl-migrate reproject-graph` once.
4. In a multi-tenant deployment, decisions, receipts and audit rows written before the upgrade are stamped `default`, so only the `default` tenant sees them.

Single-tenant and stdio deployments behave as before.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.7.0)

## v0.6.0 — Approval gate, HTTP fix and correct defaults

_26 September 2026_

{% hint style="warning" %}
**Read Upgrading below.** Approving changes now needs the `approve` capability, and embeddings follow `OPENAI_API_KEY`.
{% endhint %}

### Security

* **Only a person can approve a gated change.** `confirm_change` and `reject_change` need a new `approve` capability, held only by the `admin` and `member` roles, so an agent can no longer approve its own proposal. The approver recorded is the authenticated caller; `decided_by` is only a note.
* **Trusted sources are bound to a key.** A write labelled with a `VAYL_TRUSTED_SOURCES` source skips the confirmation gate, so it is now accepted only from the key with that name or a key that can approve.

### Fixed

* **`vayl-server` returned an empty response to every MCP call.** The request-size middleware answered every read after the body with a disconnect, which cancelled each streamed response. stdio was not affected.
* The documented Docker admin bootstrap command now works (`-e VAYL_AUTH_REQUIRED=0`).

### Changed

* **Embeddings follow your OpenAI key.** With only `OPENAI_API_KEY` set, embeddings now go to OpenAI (`text-embedding-3-small`) instead of a local Ollama.
* **Every on/off setting is parsed strictly.** `on/off/true/false/yes/no/1/0` in any case; anything else fails at startup. Before, `VAYL_AUTH_REQUIRED=on` silently meant off.

### Added

* `vayl-mcp` and `vayl-server` answer `--help` and `--version`.

### Upgrading from 0.5

* Approve changes with a `member` or `admin` key; agent keys are now denied.
* An integration writing as a trusted source needs a key whose name matches the source, for example `create_principal("fhir", role="agent")`.
* If you set only `OPENAI_API_KEY` and ran a local Ollama for embeddings, set `EMBED_BASE_URL=http://localhost:11434/v1` to keep using it.
* Local stdio use is unaffected.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.6.0)

## v0.5.1 — Hardening patch

_26 September 2026_

### Added

* `VAYL_DECRYPT_CACHE=off` keeps plaintext in process memory only while a call runs, at a speed cost (at 1,000 facts, `recall` 59 → 273 ms).

### Fixed

* **Schema migrations are atomic on SQLite.** Pending migrations and their ledger rows commit as one `BEGIN IMMEDIATE` transaction, which also locks out other processes sharing the file.
* `VAYL_VECTOR_CACHE=0` disables the vector cache instead of failing on the first recall.

No action needed to upgrade.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.5.1)

## v0.5.0 — Performance, migrations and request IDs

_26 September 2026_

### Performance

* Tool calls no longer re-decrypt every row and re-parse every embedding. At 1,000 facts, with encryption on and model calls stubbed out, median `remember` drops from 122 ms to 23 ms and `recall` from 444 ms to 59 ms. Every hard delete clears the caches.

### Added

* **Request IDs.** Every `vayl-server` request gets an `X-Request-ID` (a plain incoming one is reused), stamped on every log line and on one access line per request.
* **Versioned schema migrations** recorded in `schema_migrations`, a version check that stops an older Vayl from running against a newer schema, and the `vayl-migrate status|up` command.
* `VAYL_LOG_FORMAT=json` and `VAYL_VECTOR_CACHE`.

### Changed

* Text log lines include the request ID in brackets after the logger name. Update log parsers or switch to JSON.

### Upgrading from 0.4

No action needed. The first start records the existing schema as v1 without changing data, and rolling back to 0.4.0 is safe.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.5.0)

## v0.4.0 — Adapters, tenants and hardening

_26 September 2026_

{% hint style="warning" %}
**Breaking for misconfigured setups.** Several invalid settings that used to be silently reinterpreted now fail at startup with a message naming the variable. Read **Upgrading from 0.3** below.
{% endhint %}

### Added

* **Agent-framework adapters:** `vayl.integrations.langgraph`, `.openai_agents` and `.crewai` (extras `langgraph`, `openai-agents`, `crewai`). Vercel AI SDK and Mastra adapters ship in the TypeScript client.
* **Presets** `coding`, `assistant` and `sales`, alongside `clinical`, `finance` and `support`.
* **Tenant partitioning.** A principal's `tenant` filters every store query, so two organizations on one deployment never see each other's memory, even under the same `user_id`.
* `VAYL_LOG_LEVEL` (default `WARNING`); logs go to stderr.

### Changed

* Unknown `LLM_PROVIDER` or `VAYL_KMS`, `VAYL_KMS=vault` without `VAULT_TOKEN`, and malformed numbers now fail at startup.
* `health()` makes one attempt per dependency instead of backing off for minutes.

### Security

* **Erasure fails closed.** If the Neo4j purge fails, `delete` / `delete_all` erase nothing and issue no receipt.
* `NEO4J_PASSWORD` is required when the graph is enabled.
* Exception text no longer leaks: `stats()` shows error text to admins only, and `ERROR` logs carry a reference, the type and the location.
* `cryptography>=50` (PYSEC-2026-3552); `pyjwt>=2.13.0` for the `sso` extra.

### Fixed

* A declared single-valued slot supersedes the old value even when the extractor mislabels the change as an event.
* Mismatched embedding dimensions fall back to lexical ranking instead of producing a meaningless ranking.

### Removed

* `vayl.clinical` (FHIR ingestion). It was not wired into any tool. `preset:clinical` is unchanged.

### Upgrading from 0.3

1. Back up your database. The first start adds a `tenant_id` column and new indexes.
2. If the graph is enabled, set `NEO4J_PASSWORD`.
3. `LLM_PROVIDER` must be `openai`, `anthropic` or `groq`. For Ollama or vLLM use `openai` with `OPENAI_BASE_URL`.
4. `VAYL_KMS` must be `file` or `vault`; `vault` requires `VAULT_TOKEN`.
5. Code importing `vayl.clinical` must vendor it.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.4.0)

## v0.3.0 — FastMCP migration

_29 July 2026_

### Changed

* **Standalone FastMCP** (`fastmcp>=3,<4`) replaces the bundled `mcp.server.fastmcp`, which MCP SDK 2.0 removed.
* **Scope-aware clients.** FastMCP rejects unknown tool arguments, so the Python and TypeScript clients now learn each tool's parameters on connect and send `user_id` / `agent_id` / `run_id` only to tools that accept them.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.3.0)

## v0.2.0 — Onboarding and clients

_28 July 2026_

### Added

* **`vayl-demo`.** Runs the real engine on a scripted conversation with no keys or network. `--live` uses a reachable LLM.
* **Python client `vayl.Vayl`.** Call `remember`, `recall` and any tool as methods instead of MCP JSON, over stdio (spawns `vayl-mcp`) or authenticated HTTP.
* **TypeScript client** (`clients/typescript`). The same surface for TS/JS agents.
* **Slot-schema presets.** `VAYL_SLOT_SCHEMA=preset:clinical` (also `finance`, `support`) loads a bundled declared-slot schema.

### Changed

* **Pre-LLM dedup.** A verbatim restatement of facts that are all still active skips the extractor entirely. Disable with `VAYL_DEDUP_PREFILTER=off`.

### Infrastructure

* OpenSSF Scorecard, CodeQL and Dependabot; least-privilege, SHA-pinned CI; private vulnerability reporting.

[Full notes on GitHub](https://github.com/ac12644/vayl/releases/tag/v0.2.0)

## v0.1.0 — Initial release

_July 2026_

The first public release of Vayl — reconciling memory for AI agents, over the Model Context Protocol.

### Highlights

* **Reconciling engine.** Supersede, retract, flag, coexist, and dedup, with a same-slot invariant (one active value per subject/scope). Events vs. state handling. Full history kept off the hot path.
* **MCP server.** 30+ tools across memory, safety, accountability, compliance, and administration. `vayl-mcp` (local stdio) and `vayl-server` (authenticated team HTTP).
* **Memory spaces.** Per-`(user_id, agent_id, run_id)` isolation for multi-user, multi-agent deployments.
* **Security by default.** At-rest encryption (Fernet with Argon2id key derivation), an Ed25519-signed, tamper-evident audit chain, and optional HashiCorp Vault key custody.
* **Access control.** API-key principals with role-based capabilities, tenant scoping, and optional OIDC SSO.
* **GDPR building blocks.** Erasure with signed receipts, DSAR export, and retention with a signed audit anchor.
* **Storage.** SQLite by default; optional Postgres for multi-writer scale with cross-process locking.
* **Retrieval.** Hybrid semantic + lexical ranking with bounded top-k, plus an optional Neo4j graph projection for relational queries.

### Requirements

Python 3.10+ (validated on free-threaded 3.14t). Any OpenAI-compatible LLM and embedder; defaults to a local Ollama endpoint with no egress.

Apache-2.0 · [github.com/ac12644/vayl](https://github.com/ac12644/vayl)
