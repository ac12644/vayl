---
description: >-
  Why appended memory goes stale, what Vayl guarantees and where that stops,
  the benchmarks behind it, and what high-stakes agents need on top.
icon: lightbulb
---

# Why Vayl

## Why your agent's memory returns stale facts

**Agent memory returns stale facts because most memory systems _append_ instead of _reconcile_.** When a value changes, the old one stays searchable, and retrieval can return it as current. The fix is memory that retires the old value when the new one is written.

### The root cause

Additive and vector memory treat every statement as a new item. Change a customer's plan four times and you hold four `plan = …` memories, all retrievable. At read time the model sees several plausible "current" values and has to guess. The more often a fact changes, the more stale candidates compete.

Removal is worse. "We dropped Sentry" has no new value to rank above the old one, so an appending store often keeps returning Sentry.

### What reconciling means

Vayl decides what each new statement does to existing memory at write time:

* A new value for the same fact **supersedes** the old one. The old value moves to history.
* A removal **retracts** the fact. It leaves the active set and is kept in history as a tombstone.
* An ambiguous change is **flagged** for review instead of guessed.

A normal `recall` reads only the active set, so a retired value cannot come back as current however the answering model behaves. History is opt-in (`include_history=True` or the `history` tool). The full list of actions is in [Reconciliation](../core-concepts/core-concepts.md).

### Why prompting the model is not enough

Reconciling by prompt depends on the model noticing the contradiction every time, across a long context. Vayl enforces it in the store: for a single-valued fact there is at most one active value per `(subject, scope)`, so two contradictory values cannot both be current. The model still has to extract the fact and name its slot consistently; [declared slots](../core-concepts/core-concepts.md) fix the slot names for the fields you care about, though the model still decides which slot a fact belongs to.

### What the benchmarks show

Two small, author-run benchmarks, both with `gpt-4o-mini`. The metric is **silently wrong**: the system returns a stale or retracted value as current.

| Benchmark | Vayl | Mem0 | Graphiti |
| --- | --- | --- | --- |
| [Reconciliation comparison](https://github.com/ac12644/vayl/blob/main/benchmarks/results/compare_systems.md) (10 scenarios) | 0/10 silently wrong, 10/10 correct | 1/10 silently wrong, 2/10 missed | 0/10 silently wrong, 6/10 missed |
| [Retraction battery](https://github.com/ac12644/vayl/blob/main/benchmarks/results/retraction_battery.md) (12 retractions + 2 controls) | 0/14 silently wrong, 12/12 retractions correct | 1/14 silently wrong, 11/12 | 3/14 silently wrong, 10/12 |

{% hint style="warning" %}
These are single runs on small suites written by the Vayl author. Treat them as a reproducible demonstration, not a general accuracy claim. They use short, one-fact inputs and an earlier version of Vayl; long notes with several changes are harder, and the extraction model misses or misreads some of them. The scripts and per-case outputs are in `benchmarks/` in the repo.
{% endhint %}

### The three shapes of agent memory

| Shape | Strength | Weakness under change |
| --- | --- | --- |
| Additive / vector | Simple, broad recall | Old values stay retrievable; removal is hard to express |
| Temporal knowledge graph | Reconciles and answers multi-hop questions | Needs a graph database server; in the comparison above it missed more updates |
| Reconciling (Vayl) | Supersede, retract, and flag on write; history kept | Built for changing facts, not for Q&A over a static document corpus |

Vayl runs on a single SQLite file by default, with Postgres for a shared team server and an optional Neo4j projection for relational questions.

### How to fix it

Point your MCP client at Vayl. `remember` extracts and reconciles facts, `recall` answers from the active set or says "I don't know", and `history` shows what changed. Keep your existing RAG for static documents; Vayl holds the facts that change.

## What Vayl guarantees, and where it stops

**Vayl is memory for agents where a stale answer has consequences.** It reconciles on write, so a changed or removed fact is retired instead of left to compete at retrieval time, and it records every change on a signed, hash-chained audit trail. Why appending memory fails is covered once, in [Why your agent's memory returns stale facts](#why-your-agents-memory-returns-stale-facts). This page lists what Vayl guarantees and where the guarantees stop.

### What Vayl guarantees

* **One active value per single-valued fact.** At most one active value per `(subject, scope)`, enforced by the store, not by the prompt. Two exceptions hold several active values on purpose: declared list slots (`multi`) and events. Different scopes of one subject (web vs. mobile) are separate facts.
* **Removal is real.** `forget("We dropped Sentry")` retires the fact. A normal `recall` does not load retired facts, so it cannot return Sentry as current.
* **History is kept.** Superseded and retracted values stay queryable through `history` or `recall(..., include_history=True)`. They are never returned by a normal recall.
* **Changes are verifiable.** The audit trail is hash-chained and Ed25519-signed by default; `verify_audit` detects an edited, reordered, or truncated log. Signing can be turned off with `VAYL_SIGN=off`, and then this guarantee is gone.

### What it depends on

* **Extraction is done by an LLM.** The model turns text into `subject = value` facts and picks the subject name. If it names the same fact two ways, the store sees two facts. [Declared slots](../core-concepts/core-concepts.md) (or a built-in preset such as `VAYL_SLOT_SCHEMA=preset:coding`) fix the names for the fields you care about.
* **Answers are written by an LLM.** `recall` returns free text generated from the active facts. It can be phrased differently each time; it cannot draw on a retired fact.

### How it runs

| | |
| --- | --- |
| Storage | One SQLite file for the local stdio server (`vayl-mcp`). Postgres (`VAYL_DATABASE_URL`) for a shared `vayl-server`. |
| Outbound calls | The LLM and the embedder you configure. Also HashiCorp Vault, your OIDC provider's JWKS, and Neo4j, only when you enable them. No telemetry. |
| At rest | Fact content is encrypted by default (`VAYL_ENCRYPT`). The key is a file next to the database unless you set a `VAYL_KEY` passphrase or use Vault. |

### Not for you if

You need Q&A over a static document corpus (that is RAG), or deep multi-hop graph queries as your main workload (a dedicated graph database does that better). Vayl keeps changing facts current and sits alongside those tools.

## For high-stakes agents

**When a wrong answer causes harm (clinical, financial, legal), agent memory needs three things: it stays correct when facts change, risky changes are checked before they apply, and every decision can be reconstructed later.** Vayl provides controls for all three. Correct-under-change is the reconciling core described in [Why your agent's memory returns stale facts](#why-your-agents-memory-returns-stale-facts); this page covers the rest.

The built-in presets `preset:clinical` and `preset:finance` declare typical gated and critical slots. Load one with `VAYL_SLOT_SCHEMA=preset:clinical` and set `VAYL_CRITICAL_CATEGORIES=critical` so its critical slots are always surfaced (see below).

### Risky changes are checked, by a second model or a person

* **Confirm-gated slots.** Declare a slot with `"confirm": "auto"` (for example `active_medication`). A clear change applies; an uncertain one is stored as a proposal, the current value stands, and it applies only if a second model, reading the message without seeing the proposal, agrees. With `"confirm": "review"` every change waits for a person: `pending_changes` lists the queue, `confirm_change` applies a proposal and `reject_change` discards it.
* **Approval needs the `approve` capability.** Since 0.6.0, only the `admin` and `member` roles have it, so an `agent` key cannot approve its own proposal. The recorded approver is the authenticated caller (`name [id]`); `decided_by` is only a note beside it.
* **Trusted sources are bound to keys.** A write whose `source` is listed in `VAYL_TRUSTED_SOURCES` skips the confirmation gate. Since 0.6.0 it is accepted only from a key whose principal name equals that source, or from a caller with `approve`. Anything else gets "Access denied" and is audited.
* **Approval stays narrow.** A gated slot has a mode: `"review"` asks a person about every change, `"auto"` asks nobody, and `"removal"` is `"auto"` with new items always applied. No preset asks a person, so a misread change can still apply, above all without `ANTHROPIC_API_KEY`, when there is no second model. Set `VAYL_CONFIRM_MODE=review` where policy requires sign-off.
* **Pasted and retrieved text only proposes.** A write whose `source` is in `VAYL_PROPOSE_ONLY_SOURCES` (pasted text, web pages, emails, documents, tool output) never changes a declared slot by itself.

{% hint style="warning" %}
The local stdio server (`vayl-mcp`) runs as a local admin unless `VAYL_AUTH_REQUIRED` is on. Separating people from agents needs keys: run `vayl-server`, or turn auth on. See [Authentication and access](../core-concepts/authentication-and-access.md).
{% endhint %}

### Critical facts are never ranked out

Ordinary recall is semantic top-k, so a fact that does not rank is not seen. For categories where an omission is a safety failure (allergies, key covenants), name them as critical:

* deployment-wide with `VAYL_CRITICAL_CATEGORIES` (comma-separated), or
* per call with `recall(..., critical_categories="allergy,active_medication")`. An empty value falls back to the deployment setting; it never means "none".

A fact is critical when its `metadata.category`, or the category of its declared slot, matches one of those names. Critical facts are kept out of ranking and always added to the answer context. If more than `VAYL_CRITICAL_BUDGET` (default 200) facts match, recall raises an error instead of silently truncating them.

### Act-time checks

`check_before_act(subject)` returns SAFE, or BLOCKED with reasons (an unresolved conflict, low confidence, a stale value, or a value that just changed). `safe_recall` answers only when every fact behind the answer passes the same policy, and otherwise withholds the answer with the reasons. Call one of them before an irreversible action.

### Provable after the fact

* **Decision snapshots.** `record_decision` stores an action with the exact facts the agent used; `explain_decision` reconstructs it later and verifies it was not altered.
* **Tamper-evident audit chain.** Hash-chained and Ed25519-signed by default (`VAYL_SIGN=off` disables signing). `verify_audit` detects edits, reordering, and truncation, and `export_public_key` lets a third party verify offline.
* **Erasure with receipts.** `delete` and `delete_all` hard-erase a subject or a whole space and return a signed receipt. Since 0.4 erasure fails closed: the Neo4j graph purge runs first, and if it fails nothing is erased and no receipt is issued. `export_memory` supports access requests.

### Boundaries

Vayl is built to run in your environment, and its only outbound calls are to services you configure. It has **not** been independently audited or penetration-tested, and it does not make you compliant with any regulation. It gives you controls; your security and data-protection review decides whether they are enough.
