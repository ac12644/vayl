# Experiment plan

Working note, not part of the submission. The plan is fixed once approved: after that, no new models, measures or
schemas. Scoring mistakes are corrected by replaying the saved replies and are listed in the paper.

## Claim

Declaring the slots of an agent memory can lose more facts than declaring nothing, unless the declaration also says
which slots hold lists.

## Experiments

| | A. Constructed conversations | B. StaleBench (public, real Wikidata facts) |
|---|---|---|
| Data | 10 users per run, about 27 messages each, written by us | 100 facts with several current values and 100 with one, drawn at random (seed 0) from the `scale` test split; one memory per subject |
| Schemas | none; names only; full for half the slots; full | none; names only; names, all as lists |
| Models | Gemini 3.5 Flash-Lite (5 runs), Gemini 3.8 Flash (3), Qwen3.5-9B (3) | Gemini 3.5 Flash-Lite, Gemini 3.8 Flash (one pass) |
| Measures | list items lost; attributes with an old value; missing current values; names per attribute | current values lost; ended values still active |

B has no "full" schema on purpose. The same relation is a list for one person and single for another (81 of 520 team
facts certainly have several current teams at once), so no per-slot declaration is right for everyone.

Details fixed before any result: A uses new conversations (seeds 1 to 5; the pilots used seed 0). B has 1,306 messages,
sent in time order with the subject named as the record's owner, and declares nine slots, one per Wikidata relation. 68 of
2,904 facts were excluded before sampling because one value's name contains another's, or the subject's, so they cannot be
told apart by name. Names are compared without case, accents or punctuation.

**Change of models, 28 December 2026, before any planned result was read.** Colab's free Gemini allowance ran out after
several hundred calls, so both Gemini models are reported as not completed. Qwen3.5-9B needs hours of rented or free GPU
time and is reported as a pilot only. In their place: Claude Haiku 5.5, then Claude Sonnet 5.6, on A (3 runs) and B (one
pass), through the Claude Code command line. They share a vendor, which the paper states as a limit. Claude Code adds
about 630 tokens of its own to every prompt and does not expose the temperature. With two models, the claim must hold for
both; if it fails for one, it is limited to the other. Everything else in the plan is unchanged.

**Change of the B sample, same day, before the planned run.** A trial of the new setup (4 B facts, names only, Haiku) was
read, and showed that StaleBench can call two values current when one replaced the other within the final year. We now
keep a fact with several current values only if all of them were last stated before the final year and so were held
together. That drops 292 facts, leaving 228 with several current values and 2,316 with one. We drew 100 of each again,
with seed 1. B now has 1,394 messages; this replaces the seed 0 sample and the 1,306 above. The trial is not a result.

**Qwen3.5-9B is back in the plan, 29 December 2026, before any planned result was read.** A free Kaggle GPU became
available. It runs A (3 runs) and B (one pass) through Ollama with thinking off, giving three models from two vendors, one
of them open. The original rule applies again: if the claim fails for two of three models, we drop it. The script now
stops after three memories in a row with no usable reply, not one, because some B memories have only one or two messages.

## What we expect, and what would prove us wrong

1. A: names only loses more list items than no schema. **If the 95% interval of the difference includes 0 for a model,
   the claim fails for that model. If it fails for two of three, we drop the claim.**
2. A: the full schema loses fewer list items than names only.
3. B: on facts with several current values, names only loses more of them than no schema.
4. B: declaring everything a list leaves more ended values active than names only.

Intervals are 95% bootstraps over users (A) and facts (B). We report all four whichever way they come out.

## From the saved replies, with no further model calls

- Baselines: keep every value; the model's own links without the same-slot rule; merging names by embedding similarity,
  as MoM does (threshold chosen on the pilots). These replay replies made while the rule was on, which the paper states.
  Fixed on 29 December 2026 before any planned result was read: with the rule off, an unlinked removal removes the value
  it names. Merging applies to undeclared names only, embeds names with Qwen3-Embedding-0.6B, and uses the cosine
  threshold (0.50 to 0.95 in steps of 0.05) with the lowest sum of stale attributes and lost list items over the three
  pilots; ties go to the higher threshold. MoM also asks a model to confirm each match, which needs new calls and is left out.
- Holding low-confidence ADDs that collide, before and after.
- Both authors separately judge the same 200 randomly drawn facts without seeing the schema; we report Cohen's kappa
  and the scorer's agreement with them.

## Rules

- The three pilots (2 users each, 28 December 2026) shaped the scorer and are not used as results.
- A model that hits a free limit is reported with the runs it finished, if at least 2 are
  complete. Otherwise it is named as not completed.
- Published with the paper: every reply, the scripts, the versions and this plan.
- The July 2026 comparisons with Mem0 and Graphiti move to an appendix as a pilot. The paper says that the constructed
  messages are ours, that only small or hosted models were tested, and that Colab does not let us set Gemini's temperature.

## Outcome (29 December 2026)

All six runs finished: 2,160 memories, 22,266 calls, no failed call.

| Prediction | Haiku 5.5 | Sonnet 5.6 | Qwen3.5-9B |
|---|---|---|---|
| 1. A: names only loses more list items than nothing | yes, +10.6 points | yes, +37.8 | yes, +50.6 |
| 2. A: the full schema loses fewer than names only | yes | yes | yes |
| 3. B: names only loses more current values than nothing | yes, +15.9 | **no**, -3.9 | yes, +10.3 |
| 4. B: all lists keeps more ended values than names only | yes, +79.9 | yes, +72.2 | **no**, +1.2 |

**The repair** (branch `feat/newest-wins`, predictions in the message of `97fdc28`), 200 new facts, old engine against new:
Haiku misses single current values 44 points less often with nothing declared and 65 with names; several current values are
lost less often too; Qwen's list declaration now works (58 to 18% lost, 3 to 81% ended kept). No clear harm on new
conversations. **The paper is frozen from here**, except for the authors' corrections.

The claim stands.

**Human check.** Planned: 200 facts, two questions, both authors. On 29 December 2026 it was cut to 50 facts, one question
and one author, because the first sheet was too long and confusing; no agreement had been computed. The author judged 23
rows and agreed with the script on 19 (kappa 0.65; differs on rows 12, 15, 18 and 48).

## Commit numbers

On 29 December 2026, before this branch was first published, a private section was removed from this file in every commit.
That changed the commit numbers but no date, message or other file. The logs were written before that and carry the old ones:
`0aa825b` is now `8fc28ab`, `84d0db3` is now `6d287ec`, `d9feb83` is now `3675743`, `64494be` is now `e20e0bf`, `17dcc97` is now `c9f313d`, `b048ac4` is now `97fdc28`.
