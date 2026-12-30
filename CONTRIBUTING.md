# Contributing to Vayl

Thanks for your interest in contributing! Bug reports, docs, tests, new LLM providers, and
reconciliation edge cases are especially welcome.

The full contributor guide lives in the docs:

- 👉 **[Local development](https://vayl.gitbook.io/vayl-docs/documentation/development/local-development)**: setup, running the unit and integration suites,
  lint and type checks, and the repository layout.
- 👉 **[Contributing](https://vayl.gitbook.io/vayl-docs/documentation/development/contributing)**: the pull request workflow, required checks, and conventions.

## TL;DR

```bash
git clone https://github.com/ac12644/vayl && cd vayl
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,server,postgres]"
pytest            # offline unit tests (deterministic, no LLM/network)
ruff check .      # lint
```

## Good first contributions

New here? [Start with issue #48](https://github.com/ac12644/vayl/issues/48), which lists open tasks by size. These need no deep knowledge of the code:

- **Try a setup guide.** The [Windsurf, Zed, Cline and Continue guides](docs/documentation/integrations/other-clients.md) were
  written from those tools' documentation and never run. If you use one, follow it and fix what is wrong.
- **Add a slot-schema preset for a domain you know** (devops, recruiting, gaming…). A preset is one JSON file that lists
  the facts a domain has, so changes land in the right place. Copy `src/vayl/presets/coding.json`, add assertions to
  `tests/test_presets.py`, and it is bundled automatically. Mark lists with `"multi": true`. For high-stakes slots use
  `"confirm": "auto"`: a preset must not wait for a person, and a test checks this.
- **Add a framework adapter** (Haystack, smolagents…). Python adapters live in `src/vayl/integrations/` and subclass
  `BaseVaylMemory`; copy `langgraph.py`. TypeScript adapters are in `clients/typescript/src/integrations/`.

## Ground rules

- Keep the **core dependencies few** (today `fastmcp`, `mcp`, `cryptography`); anything heavier goes
  behind an optional extra in `pyproject.toml`.
- Unit tests stay **offline and deterministic** — LLM-dependent checks belong in `benchmarks/`.
  This is enforced: `tests/conftest.py` fails any test that tries to reach a model or cloud port
  (Ollama, HTTP/S), even if the code swallows the error. Stub the seam instead — e.g.
  `monkeypatch.setattr("vayl.memory.llm_client._embed", …)` or `llm_memory.llm_extract_classify`.
- New behaviour needs a test, and `ruff check .` must pass.
- The audit hash-chain is a security guarantee: changes under `src/vayl/security/audit.py` need a
  concurrency test (see `tests/test_accountability.py`).
- For anything substantial, **open an issue first** so we can align on approach before a big PR.

By contributing, you agree your contributions are licensed under **Apache-2.0**.

By taking part you agree to the [code of conduct](CODE_OF_CONDUCT.md).

## Reporting issues

- **Bugs & feature requests:** open a [GitHub issue](https://github.com/ac12644/vayl/issues).
- **Security vulnerabilities:** please do **not** open a public issue — contact the maintainer
  privately instead. Vayl's threat model and shared-responsibility matrix are in
  [`SECURITY.md`](SECURITY.md).
