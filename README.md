<div align="center">

# Vayl

The reconciling memory layer for AI agents.

[![PyPI](https://img.shields.io/pypi/v/vayl-mcp?color=346ddb&label=pypi)](https://pypi.org/project/vayl-mcp/)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-Apache%202.0-blue)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/ac12644/vayl/badge)](https://scorecard.dev/viewer/?uri=github.com/ac12644/vayl)
[![Docs](https://img.shields.io/badge/docs-vayl.gitbook.io-346DDB)](https://vayl.gitbook.io/vayl-docs)

</div>

<!-- mcp-name: io.github.ac12644/vayl -->

**Your AI agent remembers things that are no longer true.** When a fact changes, most agent memory keeps both versions and lets the model guess which is current. Vayl replaces the old value and keeps it in history.

```
you: I live in Berlin.
you: I moved to Paris.

Where do I live?    Paris

city: Berlin [SUPERSEDED] -> Paris [ACTIVE]
```

See it run in 30 seconds, with no API key:

```bash
pip install vayl-mcp
vayl-demo
```

<p align="center">
  <img src="https://raw.githubusercontent.com/ac12644/vayl/main/assets/quick-demo.gif" alt="A real run of vayl-demo. You say you live in Berlin, then that you moved to Paris. Asked where you live, it answers Paris. Berlin stays in history, marked superseded." width="760">
</p>

It works with Claude Code, Cursor, any other MCP client, or your own agent, and keeps its data in a local SQLite file. For a software project, see [`examples/coding_assistant`](examples/coding_assistant).

After configuring Vayl, run `vayl-doctor` to diagnose setup. It checks the configured model and
embedder with small probe requests, database access, PATH and optional slot schema. A missing SQLite database passes if its parent exists and is writable. It
returns a non-zero status if a check fails, never creates a database, and omits credentials
and provider error details from its output.

## Features

- **Reconciles changes.** A new value replaces the old one, and "we stopped X" retires X. A retired fact is not returned as current.
- **Keeps history.** Ask what is true now or what was true before. Every change is on a signed, tamper-evident audit chain.
- **Careful with risky facts.** Changes to declared high-stakes facts, such as medications, get [extra checks](#high-stakes-facts) or wait for a person.
- **Small and local.** SQLite by default, Postgres for teams. Works with OpenAI-compatible models, Anthropic, Groq or a local Ollama model.
- **Built-in presets** for coding, support, sales, assistant, clinical and finance memory.

## Install

Add it to Claude Code:

```bash
claude mcp add vayl -e LLM_PROVIDER=openai -e OPENAI_API_KEY=sk-... -e VAYL_DB=$HOME/.vayl/vayl.db -e VAYL_SLOT_SCHEMA=preset:coding -- vayl-mcp
```

The `coding` preset tells Vayl which facts a software project has, which makes changes more reliable. For Cursor, Claude Desktop and other clients, see the [quickstart](https://vayl.gitbook.io/vayl-docs/documentation/getting-started/quickstart).

## Use it from code

```python
from vayl import Vayl

with Vayl(user_id="cust_5521") as m:
    m.remember("Acme's invoice bounced. Account suspended until payment clears.")
    print(m.recall("Is Acme's account in good standing?"))
    # No. Acme's account is suspended until payment clears.
```

## Integrations

**Agent frameworks.** Backends plug into the framework's own memory, so facts are stored and recalled on every turn. Tool adapters give the agent memory tools to call.

| Framework | Install | Use |
|---|---|---|
| Google ADK | `pip install 'vayl-mcp[adk]'` | `from vayl.integrations.adk import VaylMemoryService` (memory backend) |
| LlamaIndex | `pip install 'vayl-mcp[llamaindex]'` | `from vayl.integrations.llamaindex import VaylMemory` (memory block) |
| AutoGen | `pip install 'vayl-mcp[autogen]'` | `from vayl.integrations.autogen import VaylMemory` (memory backend, tools) |
| LangGraph / LangChain | `pip install 'vayl-mcp[langgraph]'` | `from vayl.integrations.langgraph import VaylMemory` (tools) |
| OpenAI Agents SDK | `pip install 'vayl-mcp[openai-agents]'` | `from vayl.integrations.openai_agents import VaylMemory` (tools) |
| CrewAI | `pip install 'vayl-mcp[crewai]'` | `from vayl.integrations.crewai import VaylMemory` (tools) |
| Pydantic AI | `pip install vayl-mcp 'pydantic-ai-slim[openai,mcp]'` | `MCPToolset` over MCP, no adapter |
| Agno | `pip install vayl-mcp agno openai` | `MCPTools` over MCP, no adapter |
| Vercel AI SDK | `npm i @vayl.dev/client ai zod` | `import { vaylTools } from "@vayl.dev/client/vercel"` |
| Mastra | `npm i @vayl.dev/client @mastra/core zod` | `import { vaylTools } from "@vayl.dev/client/mastra"` |

Examples for each are in [Agent frameworks](https://vayl.gitbook.io/vayl-docs/documentation/integrations/agent-frameworks).

**MCP clients.** Install `vayl-mcp`, then add it to your client: [Claude Code](https://vayl.gitbook.io/vayl-docs/documentation/integrations/claude-code) · [Cursor](https://vayl.gitbook.io/vayl-docs/documentation/integrations/cursor) · [VS Code, Windsurf, Zed, Cline, Continue, Codex CLI and Gemini CLI](https://vayl.gitbook.io/vayl-docs/documentation/integrations/other-clients). For a shared team memory, run [`vayl-server`](https://vayl.gitbook.io/vayl-docs/documentation/guides/deploying-vayl-server) and call it over MCP or [REST](https://vayl.gitbook.io/vayl-docs/api-reference).

## High-stakes facts

Vayl is also built for agents where a wrong stored fact causes harm: a medication list, a portfolio, an account's status.

<p align="center">
  <img src="https://raw.githubusercontent.com/ac12644/vayl/main/assets/vayl-demo.gif" alt="A real run with a fictional patient: warfarin is recorded, then replaced by apixaban. With approval required (VAYL_CONFIRM_MODE=review), the change waits in pending_changes until a clinician confirms it. Recall then answers apixaban now, warfarin before, and refuses amoxicillin because of the recorded penicillin allergy." width="860">
</p>

<p align="center"><sub>A real run with <code>gpt-6-luna</code> and the clinical preset, with every change set to wait for approval. The patient is fictional. Script: <a href="assets/demo/clinical_demo.py"><code>assets/demo/clinical_demo.py</code></a></sub></p>

- **Clear changes apply by themselves; uncertain ones are checked.** On gated slots such as medications, a hedged or negated change, or one that would leave two anticoagulants active, is checked by a second model that reads the message without seeing the proposed change. It applies only if the two agree. Otherwise the old value stands and the proposal expires. **Without an Anthropic key there is no second model, so clear changes apply unchecked.** Set `VAYL_CONFIRM_MODE=review` to have a person approve every change.
- **Fails towards the old value.** Pasted or retrieved text can only propose a change to a declared slot, never apply one. If the checking model can't be reached, nothing is applied unchecked. `check_before_act` blocks an action that depends on a disputed, stale or just-changed fact.
- **Model calls.** One to store a fact and one to answer; with a preset, up to three to store (extract, verify, and the second-model check).

## Documentation

| | |
|---|---|
| [Quickstart](https://vayl.gitbook.io/vayl-docs/documentation/getting-started/quickstart) | Install and connect a client |
| [How Vayl works](https://vayl.gitbook.io/vayl-docs/documentation/concepts/how-vayl-works) | Extraction, reconciliation and retrieval |
| [Tutorial: a hospital medication assistant](https://vayl.gitbook.io/vayl-docs/documentation/guides/tutorial-a-hospital-medication-assistant) | Clinical preset, critical facts and approval |
| [Tutorial: a customer-support assistant](https://vayl.gitbook.io/vayl-docs/documentation/guides/tutorial-a-customer-support-assistant) | Account state and safety checks |
| [Safety gates and human approval](https://vayl.gitbook.io/vayl-docs/documentation/guides/safety-gates-and-human-approval) | What applies by itself, what waits, and how to approve |
| [MCP tools](https://vayl.gitbook.io/vayl-docs/documentation/reference/mcp-tools) | All 30+ tools |
| [Deploying vayl-server](https://vayl.gitbook.io/vayl-docs/documentation/guides/deploying-vayl-server) | Team server, auth, Docker, Postgres |
| [Benchmarks](https://vayl.gitbook.io/vayl-docs/documentation/why-vayl) | Stale-value and retraction results against Mem0 and Graphiti |

## Contributing

Small first contributions are welcome, and the unit tests run offline with no API key. [**Start here**](https://github.com/ac12644/vayl/issues/48) for tasks sorted by size, or read [CONTRIBUTING.md](CONTRIBUTING.md).

If Vayl is useful to you, a star helps other people find it.

## Research

[The Cost of Incomplete Schemas: Write-Time Reconciliation in LLM-Agent Memory Systems](https://arxiv.org/abs/2612.46553) (arXiv, December 2026) uses Vayl to study what a slot schema must declare before code can safely replace old facts. In its tests, naming list slots without marking them as lists lost more valid items than declaring nothing.

## Security

Data is encrypted at rest by default, and Vayl sends nothing anywhere except to the model endpoints you configure. When `ANTHROPIC_API_KEY` is set and a preset is in use, the second-model check is on by default and sends the message text to Anthropic; set `VAYL_ESCALATE_MODEL=off` to turn it off. Vayl is not certified for clinical use and has not been audited by a third party. Report vulnerabilities as described in [SECURITY.md](SECURITY.md).

## License

[Apache-2.0](LICENSE)
