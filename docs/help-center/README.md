---
description: Answers to common questions about Vayl.
icon: life-ring
layout:
  width: wide
  title:
    visible: false
  description:
    visible: false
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
    visible: false
---

# Help Center

<button type="button" class="button primary" data-action="ask" data-icon="gitbook-assistant">Ask a question…</button>

Find answers about installing Vayl, configuring access, and running it in production. Can't find what you need? Ask the Assistant above.

## Getting started checklist

1. **Install** on Python 3.11 or newer: `pip install vayl-mcp`, then `vayl-mcp --version`.
2. **See it work offline:** `vayl-demo` runs the real engine on a scripted conversation with no keys or model.
3. **Choose a model.** Set `OPENAI_API_KEY` (chat `gpt-5-mini`, embeddings `text-embedding-3-small`), or run [a local model with Ollama](#how-do-i-use-a-local-model-instead-of-openai). If `ANTHROPIC_API_KEY` is also in your environment, set `LLM_PROVIDER=openai` too.
4. **Connect your MCP client**, with `VAYL_DB` pointing at an absolute path in a folder that exists. For Claude Code:

   ```bash
   mkdir -p ~/.vayl
   claude mcp add vayl -e LLM_PROVIDER=openai -e OPENAI_API_KEY=sk-... -e VAYL_DB=$HOME/.vayl/vayl.db -- vayl-mcp
   ```
5. **Check it's healthy:** ask your agent to run the `health` tool. Every line should read `ok` (or `disabled` for the graph).

For a shared team server, see [Deploying vayl-server](https://vayl.gitbook.io/vayl-docs/documentation/guides/deploying-vayl-server). The full walkthrough is the [Quickstart](https://vayl.gitbook.io/vayl-docs/documentation/getting-started/quickstart).

## How do I use a local model instead of OpenAI?

Set no model variables at all. Vayl then talks to Ollama at `http://localhost:11434/v1`, with `qwen2.5:3b` for chat and `nomic-embed-text` for embeddings. Pull both:

```bash
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
```

To use a different model or endpoint, set `LLM_PROVIDER=openai` with `OPENAI_BASE_URL` and `OPENAI_MODEL`, plus `EMBED_BASE_URL` and `EMBED_MODEL` for embeddings. If the model doesn't support JSON mode, set `OPENAI_JSON=off`. Run the `health` tool to check both the chat model and the embedder respond.

{% hint style="warning" %}
Pick your embedder before you store much. Switching it later changes the vector size, and recall falls back to keyword ranking for older facts until they are re-embedded.
{% endhint %}

Full guide, including Docker and mixed setups: [Local models with Ollama](https://vayl.gitbook.io/vayl-docs/documentation/guides/local-models-with-ollama).

## What's the difference between forget and delete?

| | `forget` | `delete` |
| --- | --- | --- |
| What it takes | A sentence, such as `We dropped Sentry.` | A subject key from `list_memories`, such as `monitoring` |
| What happens | The fact is retracted: marked superseded, with a tombstone in history | Every record of the subject is erased, history included |
| History | Kept, so `history` and audits still show it was once true | Gone, and its values are redacted from decision snapshots |
| Receipt | None | A signed erasure receipt, when something was erased |
| Capability | `write` (agents have it) | `delete` (admin and member roles only) |

Use `forget` for correctness and `delete` for privacy, such as a GDPR erasure request. `delete_all` erases a whole user and needs `admin`.

In review mode (`VAYL_CONFIRM_MODE=review`), `forget` on a gated slot doesn't remove anything yet: the value stays current until someone approves it with `confirm_change`.

More in [Memory tools](https://vayl.gitbook.io/vayl-docs/documentation/reference/mcp-tools/memory) and [Compliance (GDPR)](https://vayl.gitbook.io/vayl-docs/documentation/reference/mcp-tools/compliance-gdpr).

## How do roles and permissions work?

Every key belongs to a principal with a role. The role grants capabilities, and every tool checks its capability before running. Denials are audited.

| Role | read | write | delete | verify | approve | admin |
| --- | :-: | :-: | :-: | :-: | :-: | :-: |
| `admin` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `member` | ✓ | ✓ | ✓ | ✓ | ✓ | |
| `agent` | ✓ | ✓ | | ✓ | | |
| `viewer` | ✓ | | | ✓ | | |
| `auditor` | | | | ✓ | | |

* **`approve`** confirms or rejects a change on an approval-gated slot. Agents don't have it, so an agent can't approve its own proposal.
* **Scopes** limit which `user_id` values a key can reach. An empty scope list means all of them; admins are never scoped.
* **Tenants** are hard partitions for a shared deployment. Every query is filtered by the key's tenant. Only the **deployment operator**, an admin of the `default` tenant, acts across tenants.
* **Local stdio** (`vayl-mcp`) runs as the local admin unless `VAYL_AUTH_REQUIRED=on`.

Full reference, including which tool needs which capability: [Authentication and access](https://vayl.gitbook.io/vayl-docs/documentation/concepts/authentication-and-access).

## Managing API keys

Keys are created with the `create_principal` tool, which needs `admin`:

```
create_principal(name, role="member", kind="agent", scopes="", tenant="")
```

* The key (`vayl_sk_…`) is shown **once**. Vayl stores only its hash, so copy it then.
* `scopes` is a comma-separated list of `user_id` values the key may reach; empty means all.
* `tenant` defaults to your own tenant. Only the deployment operator can create keys in another tenant.
* The Community edition allows 3 principals; `license_status` shows the limit.

**The first admin.** A new database has no principals. Create one over local stdio (`vayl-mcp` runs as the local admin), or with Docker:

```bash
docker compose run --rm -e VAYL_AUTH_REQUIRED=0 vayl python -c "from vayl.api import mcp_server as s; print(s.create_principal('admin', role='admin'))"
```

**Rotate** a key by creating a new principal and revoking the old one. `revoke_principal(principal_id)` stops the key on its next request; `erase=True` also deletes the record. `list_principals` shows your tenant's principals, never their keys.

More in [Administration tools](https://vayl.gitbook.io/vayl-docs/documentation/reference/mcp-tools/administration).

## SSO configuration guide

SSO needs an Enterprise license that grants `sso`, and the extra: `pip install "vayl-mcp[sso]"`. API keys keep working alongside it.

| Variable | Purpose | Default |
| --- | --- | --- |
| `VAYL_OIDC_ISSUER` | Your IdP's issuer URL | required |
| `VAYL_OIDC_AUDIENCE` | The audience your tokens carry | required |
| `VAYL_OIDC_JWKS_URL` | Where to fetch the IdP's signing keys | required |
| `VAYL_OIDC_ROLE_CLAIM` | Claim holding the user's groups | `groups` |
| `VAYL_OIDC_ROLE_MAP` | JSON object mapping groups to roles, such as `{"vayl-admins": "admin", "eng": "member"}`. A malformed value stops startup | `{}` |
| `VAYL_OIDC_DEFAULT_ROLE` | Role for users in no mapped group | `viewer` |
| `VAYL_OIDC_SCOPE_CLAIM` | Claim listing the `user_id` values a user may reach | unset (unrestricted) |

Tokens must be RS256 with valid `iss`, `aud` and `exp`. Clients send them as `Authorization: Bearer <token>`.

SSO users always belong to the `default` tenant, so an SSO user mapped to `admin` is the deployment operator. Use `VAYL_OIDC_SCOPE_CLAIM` to confine SSO users to their spaces.

More in [Authentication and access](https://vayl.gitbook.io/vayl-docs/documentation/concepts/authentication-and-access) and [Configuration](https://vayl.gitbook.io/vayl-docs/documentation/reference/configuration).

## Contributing to Vayl

Vayl is open source under Apache-2.0: [github.com/ac12644/vayl](https://github.com/ac12644/vayl). Bug reports, docs, tests and reconciliation edge cases are especially welcome, and issues labelled [good first issue](https://github.com/ac12644/vayl/labels/good%20first%20issue) are a good start.

```bash
git clone https://github.com/ac12644/vayl && cd vayl
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,server,postgres]"
pytest && ruff check . && mypy
```

The unit suite runs offline: it blocks network access, so no model or key is needed. New behaviour needs a test and a CHANGELOG entry under Unreleased. Pull requests to `main` need the CI checks and a review.

Report security issues privately, as described in [SECURITY.md](https://github.com/ac12644/vayl/blob/main/SECURITY.md), not in a public issue.

Full guides: [Local development](https://vayl.gitbook.io/vayl-docs/documentation/development/local-development) and [Contributing](https://vayl.gitbook.io/vayl-docs/documentation/development/contributing).
