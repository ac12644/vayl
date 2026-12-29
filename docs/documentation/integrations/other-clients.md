---
description: >-
  Add Vayl to VS Code, Windsurf, Zed, Cline, Continue, Codex CLI or Gemini CLI
  as an MCP server.
icon: plug
---

# Other MCP clients

[Claude Code](claude-code.md) and [Cursor](cursor.md) have their own pages. For every other client, the steps are the same and only the configuration differs.

1. **Install Vayl.** If you use a virtual environment, use the absolute path that `which` prints as the `command`, since the client may not share your shell's `PATH`.

   ```bash
   pip install vayl-mcp
   which vayl-mcp
   ```
2. **Add the server**, as shown for your client below.
3. **Check it.** Ask the agent to "run the vayl health tool". Every line should read `ok`, or `graph: disabled`. A `FAIL (...)` line names the part to fix; see [Troubleshooting](../reference/troubleshooting.md).

Vayl tells the model when to call `remember` and `recall` as the client connects. Not every client passes that on. If yours doesn't use Vayl on its own, add this to its rules file: "Use the vayl tools to remember project decisions and to recall them before answering."

## VS Code

Run **MCP: Open User Configuration** from the Command Palette (or create `.vscode/mcp.json` in a project) and add:

```json
{
  "inputs": [
    {"type": "promptString", "id": "openai-key", "description": "OpenAI API key for Vayl", "password": true}
  ],
  "servers": {
    "vayl": {
      "type": "stdio",
      "command": "vayl-mcp",
      "env": {
        "LLM_PROVIDER": "openai",
        "OPENAI_API_KEY": "${input:openai-key}",
        "VAYL_DB": "/absolute/path/to/vayl.db"
      }
    }
  }
}
```

VS Code asks for the key the first time the server starts and stores it, so it never sits in the file. From a terminal, `code --add-mcp` adds the same server entry, but not the `inputs` block, so add that by hand or put the key in `env`:

```bash
code --add-mcp '{"name":"vayl","type":"stdio","command":"vayl-mcp","env":{"LLM_PROVIDER":"openai","OPENAI_API_KEY":"sk-...","VAYL_DB":"/absolute/path/to/vayl.db"}}'
```

**Start it.** Open the Chat view in **Agent** mode. VS Code lists `vayl` under the tools button; start it from there or from **MCP: List Servers**.

_`code --add-mcp` was tested with VS Code 1.142 and writes the `servers` entry above. A full Copilot chat session against Vayl has not been run._

## Windsurf

Open the MCP settings from the Cascade panel and edit `mcp_config.json`. Its current location, per Windsurf's docs, is `~/.config/devin/mcp_config.json` on macOS and Linux and `%APPDATA%\devin\mcp_config.json` on Windows. Add:

```json
{
  "mcpServers": {
    "vayl": {
      "command": "vayl-mcp",
      "env": {
        "LLM_PROVIDER": "openai",
        "OPENAI_API_KEY": "${env:OPENAI_API_KEY}",
        "VAYL_DB": "/absolute/path/to/vayl.db"
      }
    }
  }
}
```

`${env:OPENAI_API_KEY}` reads the key from your environment instead of the file. Cascade can use at most 100 tools across all servers; Vayl has 32, and `disabledTools` turns off any you don't need.

_Taken from [Windsurf's MCP docs](https://docs.windsurf.com/windsurf/cascade/mcp), which now redirect to devin.ai. Not run against Windsurf here._

## Zed

Open your settings (**zed: open settings**) and add:

```json
{
  "context_servers": {
    "vayl": {
      "command": "vayl-mcp",
      "args": [],
      "env": {
        "LLM_PROVIDER": "openai",
        "OPENAI_API_KEY": "sk-...",
        "VAYL_DB": "/absolute/path/to/vayl.db"
      }
    }
  }
}
```

Then check that `vayl` shows as active in the Agent Panel's settings.

_Taken from [Zed's MCP docs](https://zed.dev/docs/ai/mcp). Not run against Zed here._

## Cline

In the Cline panel, open **MCP Servers → Configure → Configure MCP Servers**. That opens `cline_mcp_settings.json` (for the CLI, `~/.cline/data/settings/cline_mcp_settings.json`). Add:

```json
{
  "mcpServers": {
    "vayl": {
      "command": "vayl-mcp",
      "env": {
        "LLM_PROVIDER": "openai",
        "OPENAI_API_KEY": "sk-...",
        "VAYL_DB": "/absolute/path/to/vayl.db"
      },
      "disabled": false,
      "autoApprove": [
        "recall",
        "history",
        "list_memories"
      ]
    }
  }
}
```

`autoApprove` lets the read-only tools run without asking. Leave `remember`, `forget` and especially `delete` and `delete_all` out of it, so you see each change before it's stored or erased.

_Taken from [Cline's MCP docs](https://docs.cline.bot/mcp/configuring-mcp-servers). Not run against Cline here._

## Continue

Create `.continue/mcpServers/vayl.yaml` at the top of your workspace:

```yaml
name: Vayl
version: 0.0.1
schema: v1
mcpServers:
  - name: vayl
    type: stdio
    command: vayl-mcp
    env:
      LLM_PROVIDER: openai
      OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
      VAYL_DB: /absolute/path/to/vayl.db
```

`${{ secrets.OPENAI_API_KEY }}` reads the key from Continue's stored secrets. Switch the chat to **Agent** mode to use the tools.

_Taken from [Continue's MCP docs](https://docs.continue.dev/customize/deep-dives/mcp). Not run against Continue here._

## Codex CLI

```bash
codex mcp add vayl --env LLM_PROVIDER=openai --env OPENAI_API_KEY=sk-... \
  --env VAYL_DB=/absolute/path/to/vayl.db -- vayl-mcp
codex mcp list
```

That writes:

```toml
[mcp_servers.vayl]
command = "vayl-mcp"

[mcp_servers.vayl.env]
LLM_PROVIDER = "openai"
OPENAI_API_KEY = "sk-..."
VAYL_DB = "/absolute/path/to/vayl.db"
```

`codex mcp list` should show `vayl` as `enabled`.

**Approve memory writes.** Codex asks before running a tool that changes something, such as `remember`. Approve the call when Codex proposes it. To change that per tool, see `default_tools_approval_mode` and `tools.<name>.approval_mode` in [Codex's MCP docs](https://developers.openai.com/codex/mcp). A non-interactive `codex exec` run with approvals off can't store memories, because it rejects every call that needs approval.

_Tested with Codex CLI 0.163.0 and `gpt-6-luna`: `codex mcp add` and `codex mcp list` as above, and Codex chose Vayl's tools for "Remember for this customer account: …" without being told to. Unattended writes in `codex exec` were refused for approval, as described._

## Gemini CLI

```bash
gemini mcp add -s user -e LLM_PROVIDER=openai -e 'OPENAI_API_KEY=$OPENAI_API_KEY' \
  -e VAYL_DB=/absolute/path/to/vayl.db vayl vayl-mcp
gemini mcp list
```

The single quotes keep `$OPENAI_API_KEY` as a reference: Gemini CLI expands it from your environment when it starts the server, so the key isn't written to the file. Without `-s user` the server is added to the current project, which Gemini CLI only allows in a trusted folder. Server names can't contain underscores.

`gemini mcp list` should show `✓ vayl … (stdio) - Connected`.

_Tested with Gemini CLI 0.65.0: `gemini mcp add` with the `$OPENAI_API_KEY` reference, and `gemini mcp list` reported the server as Connected. A Gemini chat session against Vayl has not been run._
