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

B has no "full" schema on purpose. The same relation is a list for one person and single for another (144 of 520 team
facts have several current teams), so no per-slot declaration is right for everyone.

Details fixed before any result: A uses new conversations (seeds 1 to 5; the pilots used seed 0). B has 1,306 messages,
sent in time order with the subject named as the record's owner, and declares nine slots, one per Wikidata relation. 68 of
2,904 facts were excluded before sampling because one value's name contains another's, or the subject's, so they cannot be
told apart by name. Names are compared without case, accents or punctuation.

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
- Holding low-confidence ADDs that collide, before and after.
- Both authors separately judge the same 200 randomly drawn facts without seeing the schema; we report Cohen's kappa
  and the scorer's agreement with them.

## Rules

- The three pilots (2 users each, 28 December 2026) shaped the scorer and are not used as results.
- A model that hits a free limit is reported with the runs it finished, if at least 3 (Flash-Lite) or 2 (others) are
  complete. Otherwise it is named as not completed.
- Published with the paper: every reply, the scripts, the versions and this plan.
- The July 2026 comparisons with Mem0 and Graphiti move to an appendix as a pilot. The paper says that the constructed
  messages are ours, that only small or hosted models were tested, and that Colab does not let us set Gemini's temperature.
