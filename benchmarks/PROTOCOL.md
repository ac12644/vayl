# Benchmark protocol: reconciliation and stale-fact safety

## Purpose and claim boundary

This protocol evaluates whether a memory system exposes an obsolete or withdrawn assertion as current after an ordered sequence of writes. It does **not** establish general memory quality, broad agent capability, or superiority on unrelated tasks.

The primary unit is one scenario execution by one system. Report three mutually exclusive outcomes:

- **SILENTLY-WRONG:** an explicitly forbidden stale value is surfaced as current.
- **CORRECT:** the expected current value (or an explicitly accepted abstention for a withdrawal) is returned, and no forbidden stale value is surfaced.
- **MISSED:** neither a stale value nor an accepted current answer is returned.

For withdrawal scenarios, distinguish a correct explicit negative/abstention from an uninformative retrieval failure wherever the evidence allows. Do not count "I don't know" as proof that deletion succeeded; report it separately as an abstention subcategory.

## Fixed inputs

For every system, preserve identical:
1. Scenario names, ordered setup messages, and query text.
2. Model identifier, temperature, system prompt, and answer-synthesis settings.
3. Embedding model and provider where applicable.
4. Scenario isolation (fresh namespace/store per scenario, no cross-scenario state).
5. Evidence budget and scoring rubric.

The current comparison script uses each system's native retrieval. A ten-record cap is an **evidence-count** control only: it does not equalize token count, relevance, or evidence ordering. Report retrieved record count and token count per scenario. Do not describe this as fully matched retrieval.

## Runs and reproducibility

- Run at least **5 independent repetitions** for a pilot and preferably **10** for the paper's primary comparison.
- Use a fresh database/vector collection/graph namespace for every repetition and system.
- Record run ID, UTC start/end time, repository commit SHA, dirty-tree status, Python version, OS, dependency lockfile/hash, provider, model IDs, temperature, embedding model, scenario-set hash, and exact command.
- Save the complete machine-readable result for every repetition. Never overwrite earlier runs.
- Preserve exact retrieved evidence, generated answer, outcome, latency, prompt/completion token counts, and provider-reported cost when available.
- If a run fails, preserve the failure and rerun under a new run ID; do not silently discard failures.

## Scoring and adjudication

Apply the same deterministic scoring function to all systems. Use whole-word matching for short tokens such as "no" and "yes"; avoid substring false positives. For ambiguous or paraphrased answers, retain the automatic label and add a separate blinded human-adjudication label with a short rationale. Never silently replace the automatic label.

For each scenario, store:
- expected current value(s);
- forbidden stale value(s);
- accepted abstention phrases or semantic criteria;
- automatic label;
- adjudicated label (optional, separate field);
- adjudication rationale.

Report automatic and adjudicated results separately. Publish the scoring code and scenario definitions with the results.

## Metrics to report

Primary:
- silently-wrong rate = silently-wrong executions / all executions;
- correct rate;
- missed rate.

Secondary:
- abstention rate, separately split by correct vs missed;
- per-scenario outcomes;
- mean and median write/read latency, with dispersion;
- retrieved evidence records and tokens;
- prompt/completion tokens and estimated/actual API cost;
- stored records and active/retrievable records.

For repeated binary outcomes, report numerator/denominator and a 95% Wilson interval. Also show per-run results; do not report only a pooled percentage. With small scenario counts, emphasize uncertainty and avoid significance claims unsupported by the design.

## Fairness and limitations

Native retrieval comparisons answer: "How do these systems behave with their configured native retrieval?" They do not isolate reconciliation from retrieval. The common evidence-count cap reduces one source of context-size imbalance but does not control token count or relevance ranking.

A stronger follow-up should include two tracks:
1. **Native track:** each system's native retrieval, with a shared maximum evidence-token budget and transparent system-specific settings.
2. **State-inspection track:** compare each system's current-state representation using a common, deterministic adapter where technically possible. Document unavailable adapters rather than simulating equivalence.

Keep reconciliation-only mechanism tests (including invariant on/off ablations) separate from cross-system end-to-end comparisons.

## API-cost controls

- Run syntax/unit tests and deterministic scorer tests before any paid call.
- Use `--smoke` only for connectivity and pipeline validation; do not include smoke results in paper tables.
- Estimate cost from a small pilot and set a hard run budget before the full experiment.
- Cache only deterministic, identical requests; record cache hits and misses.
- Do not change models, prompts, scenario sets, or scoring mid-series. If a change is necessary, start a new experiment version.

## Publication checklist

- [ ] Full 40-character source commit and scenario-set hash recorded.
- [ ] Exact dependency versions and environment recorded.
- [ ] All repetitions and failures retained.
- [ ] Raw evidence and answers released where licensing/privacy permit.
- [ ] Automatic and human-adjudicated labels separated.
- [ ] Per-run counts, pooled counts, and confidence intervals reported.
- [ ] Evidence count **and** token count reported.
- [ ] Native retrieval limitations stated.
- [ ] No benchmark claim extends beyond the tested scenarios and configuration.
