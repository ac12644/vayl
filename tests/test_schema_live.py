"""The schema experiment's harness, offline: a scripted extractor stands in for the model, so the scorer
has a known right answer before any money is spent."""
import csv
import json

import pytest

from benchmarks.evaluations import schema_live as X
from vayl.memory import llm_memory as L


def _find(text):
    for a, spec in {**X.SINGLE, **X.MULTI}.items():
        for v in spec[2]:
            if v in text:
                return a, v
    raise AssertionError(text)


def _extractor(drift=False):
    """Always ADD and never a link; with drift, a fresh free name each time unless the slot is declared."""
    def go(text, active, **_):
        a, v = _find(text)
        gone = "no longer" in text or "closed" in text
        subject = a if not drift or L.SLOT_SCHEMA.resolve(a) else f"{a}_{v}"
        action = "SKIP" if "might" in text else "RETRACT" if gone else "ADD"
        return [{"action": action, "subject": subject, "value": v, "confidence": 0.95, "time_ref": "current", "target_id": None}]
    return go


@pytest.fixture
def run(monkeypatch, tmp_path):
    def go(extractor, conds, name="o.jsonl", users=3, runs=2):
        monkeypatch.setattr(L, "llm_extract_classify", extractor)
        return X.run_all(str(tmp_path / name), users, runs, conds, 2)
    for flag in ("_VERDICT", "_ESCALATE", "_DEDUP_PREFILTER", "SLOT_SCHEMA"):
        monkeypatch.setattr(L, flag, getattr(L, flag))              # restored afterwards
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    return go


def _m(rows, cond):
    return X.measures([r for r in rows if r["cond"] == cond])


def test_stable_names_lose_list_items_unless_the_slot_is_a_list(run):
    rows = run(_extractor(), ["free", "names", "full"])
    for cond in ("free", "names"):
        assert _m(rows, cond)["stale"] == 0 and _m(rows, cond)["lost_deleted"] > 0.5
    full = _m(rows, "full")
    assert (full["stale"], full["lost"], full["missing"], full["names"], full["errors"]) == (0, 0, 0, 1, 0)
    assert (full["rule_ok"], full["rule_bad"]) == (4 * 3, 0)         # every single-valued update was unlinked
    assert _m(rows, "names")["rule_bad"] > 0                         # and here it overwrote list items


def test_drifting_names_leave_stale_values_only_where_nothing_is_declared(run):
    rows = run(_extractor(drift=True), ["free", "partial", "full"])
    assert _m(rows, "free")["stale"] >= 4 / 6 and _m(rows, "full")["stale"] == 0
    for r in rows:
        if r["cond"] == "partial":
            assert {a for a in X.SINGLE if r["score"][a]["stale"]} == set(X.SINGLE) - set(r["declared"])


def test_every_schema_gets_the_same_messages_and_a_failed_call_is_counted(run):
    def flaky(text, active, **_):
        if _find(text)[0] == "supported_language":
            raise RuntimeError("HTTP 500")
        return _extractor()(text, active)
    a, b = rows = run(flaky, ["free", "full"], users=1, runs=1)
    assert [s["text"] for s in a["steps"]] == [s["text"] for s in b["steps"]]
    assert a["errors"] == 5 and a["score"]["supported_language"]["seen"] == []
    X.report(rows, boots=50)


def test_a_user_whose_every_call_failed_stops_the_run_and_is_not_saved(run, tmp_path):
    def down(text, active, **_):
        raise RuntimeError("HTTP 401")
    with pytest.raises(SystemExit, match="every call failed"):
        run(down, ["free"])
    assert len((tmp_path / "o.jsonl").read_text().splitlines()) == 1        # the environment line only


def test_a_rerun_skips_finished_users_and_the_log_names_the_environment(run, tmp_path):
    assert len(run(_extractor(), ["free"])) == len(run(_extractor(), ["free"])) == 6
    meta = json.loads((tmp_path / "o.jsonl").read_text().splitlines()[0])
    assert meta["commit"] and meta["prompt_sha256"] and meta["packages"]
    assert "KEY" not in json.dumps(meta["settings"])


def test_a_value_counts_in_the_subject_too_but_not_when_the_fact_says_it_is_over():
    from vayl.memory.reconcile import Statement
    def st(subject, value):
        return Statement("x", subject, value, "global")
    assert X.tells(st("Org_sdk_ruby", "shipped"), "Ruby") and X.tells(st("sdk", "Ruby"), "Ruby")
    assert not X.tells(st("tomas_role", "former_team_lead"), "Tomas")
    assert not X.tells(st("sdk", "Rubyish"), "Ruby")


def test_a_log_can_be_scored_again_without_the_model(run):
    rows = run(_extractor(drift=True), ["free", "full"])
    assert [X.replay(r)["score"] for r in rows] == [r["score"] for r in rows]


def _reads_facts(text, active, owner="", **_):
    """A perfect reader of StaleBench's sentences that never links an update, as the extractor sees them."""
    f = next(f for f in X.facts() if f["subject"] == owner and text in f["messages"])
    v = max((v for v in f["now"] + f["gone"] if X.names_value(text, v)), key=len)
    return [{"action": "ADD", "subject": X.RELATIONS[f["relation"]][0], "value": v, "confidence": 0.95, "time_ref": "current"}]


def test_stalebench_single_slots_lose_current_values_and_lists_keep_ended_ones(run, monkeypatch, tmp_path):
    sample = X.facts()[:10] + X.facts()[-10:]
    monkeypatch.setattr(X, "facts", lambda: sample)
    monkeypatch.setattr(L, "llm_extract_classify", _reads_facts)
    rows = X.run_all(str(tmp_path / "b.jsonl"), 20, 1, X.CONDITIONS_B, 4, "stalebench")
    several = [r for r in rows if r["kind"] == "several"]

    def rate(cond, side, key):
        return X.share([r for r in several if r["cond"] == cond], side, key)
    assert rate("names", "now", "absent") > 0.4 and rate("lists", "now", "absent") == 0
    assert rate("lists", "gone", "stale") == 1 and rate("names", "gone", "stale") == 0
    X.report(rows, boots=50)


def test_the_stalebench_sample_is_what_the_plan_says():
    f = X.facts()
    assert [sum(x["kind"] == k for x in f) for k in ("several", "one")] == [100, 100]
    assert all((len(x["now"]) > 1) == (x["kind"] == "several") for x in f)
    assert all(any(X.names_value(m, v) for v in x["now"] + x["gone"]) for x in f for m in x["messages"])


def test_the_values_never_name_two_attributes():
    values = [v for spec in {**X.SINGLE, **X.MULTI}.values() for v in spec[2]]
    assert len(values) == len(set(values))
    assert not any(X.names_value(a, b) for a in values for b in values if a != b)


def test_other_rules_replay_the_same_replies(run):
    rows = run(_extractor(), ["free", "full"])
    names = {str(o["subject"]) for r in rows for s in r["steps"] for o in s["ops"]}
    apart = {n: [float(n == k) for k in sorted(names)] for n in names}          # no two names are alike
    for r in rows:
        assert X.under(r, "merge", apart, 0.9)["score"] == r["score"]           # nothing merged: the real result
        kept = X.under(r, "keep")["score"]
        assert all(not kept[a]["absent"] for a in kept) and all(kept[a]["stale"] for a in kept)
    free = [r for r in rows if r["cond"] == "free"]
    assert all(not X.under(r, "links")["score"][a]["absent"] for r in free for a in X.MULTI)      # rule off: lists survive
    assert all(X.under(r, "links")["score"][a]["stale"] for r in free for a in X.SINGLE)          # and so do old values


def test_hold_only_stops_unsure_adds_that_collide():
    def step(value, conf):
        return {"text": f"We use {value}.", "error": "", "ops": [{"action": "ADD", "subject": "db", "value": value, "confidence": conf}]}
    gold = {"fact": {"now": ["MySQL"], "gone": ["Redis"]}}
    row = {"cond": "free", "run": 0, "user": 0, "data": "stalebench", "gold": gold}
    sure = X.under({**row, "steps": [step("Redis", 0.4), step("MySQL", 0.9)]}, "hold")
    unsure = X.under({**row, "steps": [step("Redis", 0.9), step("MySQL", 0.4)]}, "hold")
    assert (sure["held"], sure["score"]["fact"]["stale"]) == (0, [])
    assert (unsure["held"], unsure["score"]["fact"]["stale"]) == (1, ["Redis"])


def test_similar_takes_the_closest_name_above_the_threshold():
    v = {"db": [1.0, 0.0], "database": [0.8, 0.6], "office": [0.0, 1.0]}
    assert X.similar("database", ["db", "office"], v, 0.75) == "db"
    assert X.similar("database", ["db", "office"], v, 0.85) == "database"


def test_sheet_hides_the_key_and_agreement_is_computed(run, tmp_path, capsys):
    rows = run(_extractor(), ["free"])
    X.sheet(str(tmp_path), rows, n=20)
    for who in ("author1", "author2"):
        f = tmp_path / f"short_{who}.csv"
        table = list(csv.reader(f.open(newline="")))
        assert len(table) == 21 and "free" not in table[0]
        key = json.loads((tmp_path / "short_key.json").read_text())
        for line, k in zip(table[1:], key, strict=True):
            line[3] = "ny"[k["held"]]
        csv.writer(f.open("w", newline="")).writerows(table)
    X.agree(str(tmp_path))
    out = capsys.readouterr().out
    assert "author1: agrees with the script on 20 of 20, kappa 1.000" in out and "between the two people 1.000" in out
    second = tmp_path / "short_author2.csv"
    second.write_text(second.read_text().replace(",y", ",").replace(",n", ","))        # only one person checked
    X.agree(str(tmp_path))
    assert "two people" not in capsys.readouterr().out
    assert X.kappa([True, False, True, False], [True, False, False, True]) == 0.0
