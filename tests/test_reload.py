"""Behaviour that must survive a save and a reload. The MCP server reloads the space on every call, and
`load()` leaves retired rows on disk, so a check that only looks at `m.statements` passes in memory and
fails in production. Every test here goes through a real Store."""
import pytest

from vayl.memory import llm_memory
from vayl.memory.schema import from_dict
from vayl.storage import store as store_mod
from vayl.storage.store import Store

U = "u"


def fact(action, subject, value, **kw):
    return {"action": action, "subject": subject, "value": value, "scope": "global",
            "confidence": 0.95, "time_ref": "current", **kw}


@pytest.fixture
def st(tmp_path, monkeypatch):
    monkeypatch.setattr(store_mod, "_embed", lambda texts: [[0.1, 0.2] for _ in texts])
    monkeypatch.setenv("VAYL_ENCRYPT", "off")
    return Store(str(tmp_path / "vayl.db"))


@pytest.fixture
def say(st, monkeypatch):
    """One remember() call as the server makes it: load, add, save. Counts extractor calls."""
    def go(text, *facts, source=""):
        def extract(_t, _a):
            go.calls += 1
            return [dict(f) for f in facts]
        monkeypatch.setattr(llm_memory, "llm_extract_classify", extract)
        m = st.load(U)
        out = m.add(text, source=source)
        st.save(U, m)
        return out
    go.calls = 0
    return go


def current(st):
    return {s.subject: s.value for s in st.load(U).active()}


def test_a_repeat_is_extracted_when_one_of_its_facts_was_retired(st, say):
    msg = "We use Redux and Sentry."
    say(msg, fact("ADD", "state", "Redux"), fact("ADD", "monitoring", "Sentry"))
    say("We moved to Zustand.", fact("SUPERSEDE", "state", "Zustand"))
    say(msg, fact("SUPERSEDE", "state", "Redux"), fact("DEDUP", "monitoring", "Sentry"))
    assert say.calls == 3
    assert current(st) == {"state": "Redux", "monitoring": "Sentry"}


def test_an_unchanged_repeat_still_skips_the_model(st, say):
    msg = "We use Redux and Sentry."
    say(msg, fact("ADD", "state", "Redux"), fact("ADD", "monitoring", "Sentry"))
    say(msg)
    assert say.calls == 1


def test_a_repeated_past_fact_is_stored_once(st, say):
    for i in range(3):
        say(f"Historically we billed monthly ({i}).", fact("ADD", "billing", "monthly", time_ref="past"))
    assert len(st.history_rows(U, "billing")) == 1


# ── earned autonomy: its evidence is mostly retired rows ─────────────────────

@pytest.fixture
def earned(monkeypatch):
    monkeypatch.setattr(llm_memory, "SLOT_SCHEMA", from_dict(
        {"slots": [{"name": "plan", "confirm": "earned"}, {"name": "med", "multi": True, "confirm": "earned"}]}))
    monkeypatch.setattr(llm_memory, "_CONFIRM_MODE", "")
    monkeypatch.setattr(llm_memory, "_EARN_MIN", 0)            # auto from the first change
    monkeypatch.setenv("VAYL_EXTRACTOR_ID", "x:1")


def test_earned_counts_rejections_and_approvals_after_a_reload(st, say, earned, monkeypatch):
    monkeypatch.setattr(llm_memory, "_EARN_MIN", 99)           # shadow: a person decides each one
    say("on A", fact("ADD", "plan", "A"))
    for i, decide in enumerate(("reject", "confirm", "reject", "confirm")):
        say(f"moved to B{i}", fact("SUPERSEDE", "plan", f"B{i}"))
        m = st.load(U)
        getattr(m, decide)(m.pending()[0].id)
        st.save(U, m)
    assert st.load(U).autonomy("plan") == (4, 2)


def test_going_back_to_the_prior_value_is_an_error_after_a_reload(st, say, earned):
    say("on A", fact("ADD", "plan", "A"))
    say("plan is B", fact("SUPERSEDE", "plan", "B"))
    say("plan is A", fact("SUPERSEDE", "plan", "A"))
    n, errors = st.load(U).autonomy("plan")
    assert (n, errors) == (2, 1)


def test_adding_back_an_auto_removed_item_is_an_error_after_a_reload(st, say, earned):
    say("takes warfarin", fact("ADD", "med", "warfarin"))
    say("warfarin stopped", fact("RETRACT", "med", "warfarin"))
    say("takes warfarin again", fact("ADD", "med", "warfarin"))
    say("unrelated", fact("ADD", "color", "blue"))
    n, errors = st.load(U).autonomy("med")
    assert errors == 1 and n >= 1


# ── a source policy also covers removals, and what it holds can be decided ───

@pytest.fixture
def ranked(st):
    from vayl.memory.orgmemory import ReconcileMode, ReconcilePolicy
    st.set_policy(U, ReconcilePolicy(ReconcileMode.AUTHORITY, authority={"crm": 10, "bot": 1}))


def _act(st, fn):
    m = st.load(U)
    out = fn(m)
    st.save(U, m)
    return out


@pytest.mark.parametrize("change, after", [
    (fact("RETRACT", "plan", "Pro"), {}),
    (fact("SUPERSEDE", "plan", "Free"), {"plan": "Free"}),
    (fact("REFINE", "plan", "Pro annual", target_id=1), {"plan": "Pro annual"})])
def test_a_lower_ranked_source_can_only_propose(st, say, ranked, change, after):
    say("plan is Pro", fact("ADD", "plan", "Pro"), source="crm")
    for _ in range(2):                                         # said twice, queued once
        say("from the bot", change, source="bot")
    assert current(st) == {"plan": "Pro"}
    (p,) = st.load(U).pending()
    _act(st, lambda m: m.confirm(p.id))
    assert current(st) == after


def test_the_blind_judge_does_not_decide_a_policy_conflict(st, say, ranked, monkeypatch):
    say("plan is Pro", fact("ADD", "plan", "Pro"), source="crm")
    monkeypatch.setattr(llm_memory, "_ESCALATE", "stub")
    monkeypatch.setattr(llm_memory, "_call_anthropic",
                        lambda *a, **k: {"fields": [{"field": "plan", "values": ["Free"]}]})
    say("plan is Free", fact("SUPERSEDE", "plan", "Free"), source="bot")
    assert current(st) == {"plan": "Pro"}


# ── stale proposals ──────────────────────────────────────────────────────────

@pytest.fixture
def review(monkeypatch):
    monkeypatch.setattr(llm_memory, "SLOT_SCHEMA", from_dict(
        {"slots": [{"name": "plan", "confirm": True}, {"name": "med", "multi": True, "confirm": True}]}))
    monkeypatch.setattr(llm_memory, "_CONFIRM_MODE", "")


def test_a_proposal_whose_target_changed_leaves_the_queue(st, say, review):
    say("on A", fact("ADD", "plan", "A"))
    say("to B", fact("SUPERSEDE", "plan", "B"))
    assert not st.load(U).check("plan")["ok"]
    _act(st, lambda m: m.update(1, "C"))
    m = st.load(U)
    assert not m.pending() and m.check("plan")["ok"]
    assert [s.value for s in st.history_rows(U, "plan")] == ["A", "B", "C"]    # still in history


def test_a_proposed_stop_follows_the_item_through_a_dose_change(st, say, review):
    say("warfarin 5 mg", fact("ADD", "med", "warfarin 5 mg"))
    say("stop warfarin", fact("RETRACT", "med", "warfarin 5 mg"))
    _act(st, lambda m: m.update(1, "warfarin 3 mg"))
    (p,) = st.load(U).pending()
    _act(st, lambda m: m.confirm(p.id))
    assert current(st) == {}


def test_an_expired_flag_blocks_neither_gate(st, say, monkeypatch):
    monkeypatch.setattr(llm_memory, "_qa", lambda c, q: "1")
    say("x is 1", fact("ADD", "x", "1"))
    say("x may be 2", fact("FLAG", "x", "2"))
    m = st.load(U)
    assert not m.check("x")["ok"] and not m.safe_recall("x?")["ok"]
    later = m.statements[-1].metadata["expires"] + 1
    assert m.check("x", now=later)["ok"] and m.safe_recall("x?", now=later)["ok"]


# ── refinements ──────────────────────────────────────────────────────────────

@pytest.fixture
def auto(monkeypatch):
    monkeypatch.setattr(llm_memory, "SLOT_SCHEMA", from_dict(
        {"slots": [{"name": "dx", "confirm": "auto"}, {"name": "med", "multi": True, "confirm": "auto"}]}))
    monkeypatch.setattr(llm_memory, "_CONFIRM_MODE", "")


@pytest.mark.parametrize("slot, old, new, reading, applies", [
    ("med", "metformin 500 mg", "metformin 500 mg four times daily", "metformin 500 mg", False),
    ("med", "metformin 500 mg", "metformin 500 mg four times daily", "metformin 500 mg four times daily", True),
    ("dx", "asthma", "asthma, severe persistent", "asthma", False),
    ("dx", "asthma", "asthma, severe persistent", "severe persistent asthma", True)])
def test_a_refinement_is_checked_by_the_blind_judge(st, say, auto, monkeypatch, slot, old, new, reading, applies):
    say(old, fact("ADD", slot, old))
    monkeypatch.setattr(llm_memory, "_ESCALATE", "stub")
    monkeypatch.setattr(llm_memory, "_call_anthropic",
                        lambda *a, **k: {"fields": [{"field": slot, "values": [reading]}]})
    say(new, fact("REFINE", slot, new, target_id=1))
    m = st.load(U)
    assert current(st) == {slot: new if applies else old}
    assert [p.value for p in m.pending()] == ([] if applies else [new])
    if not applies:
        _act(st, lambda m: m.confirm(m.pending()[0].id))
        assert current(st) == {slot: new}


def test_a_refinement_is_embedded_again(st, say, monkeypatch):
    monkeypatch.setattr(store_mod, "_embed", lambda texts: [[float(len(t)), 1.0] for t in texts])
    say("db", fact("ADD", "db", "Postgres"))
    before = list(st.get_row(U, 1)._emb)
    say("db 16 on RDS", fact("REFINE", "db", "Postgres 16 on RDS", target_id=1))
    assert list(st.get_row(U, 1)._emb) != before


def test_the_write_path_ranks_with_embeddings_in_a_large_space(st, monkeypatch):
    """45 facts, one of them about the topic but sharing no word with the message."""
    vec = {"hosting": [1.0, 0.0]}
    monkeypatch.setattr(store_mod, "_embed", lambda ts: [vec.get(t.split()[0], [0.0, 1.0]) for t in ts])
    monkeypatch.setattr("vayl.memory.llm_client._embed", lambda ts: [[1.0, 0.0] for _ in ts])
    m = st.load(U)
    for i in range(44):
        m._apply(fact("ADD", f"topic{i}", "deploys" if i == 0 else f"v{i}"), "t")
    m._apply(fact("ADD", "hosting", "Heroku"), "t")
    st.save(U, m)
    seen = []
    monkeypatch.setattr(llm_memory, "llm_extract_classify", lambda t, a: seen.extend(a) or [])
    st.load(U).add("our deploys moved to Fly")
    assert "hosting" in {s.subject for s in seen}


# ── export ───────────────────────────────────────────────────────────────────

def test_export_includes_where_a_fact_came_from(st, say):
    say("We use Redux.", fact("ADD", "state", "Redux"), source="alice")
    (r,) = st.export(U)["records"]
    assert (r["source"], r["said"]) == ("alice", "We use Redux.") and r["created_at"]


# ── the graph follows changes made by id, lists and retention ────────────────

@pytest.fixture
def graph(st):
    from test_apply import _Graph

    class G(_Graph):
        def delete_edges(self, ns=None, ns_prefix=None, subject=None):
            self.edges = [e for e in self.edges if not (e["ns"] == ns and e["subject"] == subject)]
        def tails(self):
            return sorted(t for _h, _r, t in self.valid())
    st.graph = G()
    return st.graph


def triple(action, subject, value, **kw):
    return fact(action, subject, value, head="Org", relation="USES", tail=value, **kw)


def test_the_graph_follows_an_update_by_id(st, say, graph):
    say("a", triple("ADD", "db", "MySQL"))
    _act(st, lambda m: m.update(1, "Postgres"))
    assert graph.tails() == ["Postgres"]


def test_the_graph_follows_an_approval(st, say, review, graph):
    say("a", triple("ADD", "plan", "A"))
    say("b", triple("SUPERSEDE", "plan", "B"))
    assert graph.tails() == ["A"]
    _act(st, lambda m: m.confirm(m.pending()[0].id))
    assert graph.tails() == ["B"]


def test_removing_one_list_item_keeps_its_siblings_edges(st, say, auto, graph):
    say("metformin", triple("ADD", "med", "metformin"))
    say("warfarin", triple("ADD", "med", "warfarin"))
    say("warfarin stopped", triple("RETRACT", "med", "warfarin"))
    assert graph.tails() == ["metformin"]


def test_retention_purges_expired_edges_and_keeps_live_ones(st, say, graph):
    say("a", triple("ADD", "db", "MySQL"))
    say("b", triple("ADD", "cache", "Redis"))
    st.db.execute("UPDATE statements SET created_at=1 WHERE id=1"); st.db.commit()
    assert st.expire(U, 30) == 1
    assert graph.tails() == ["Redis"] and len(graph.edges) == 1


# ── erasure reaches the sentences other facts were taken from ────────────────

BOTH = "Takes warfarin and is allergic to penicillin."


def _raws(st):
    return {s.subject: s.raw for s in st.load(U).active()}


def test_erasing_a_subject_removes_its_sentence_from_other_facts(st, say):
    say(BOTH, fact("ADD", "med", "warfarin"), fact("ADD", "allergy", "penicillin"))
    say("Lives in Oslo.", fact("ADD", "city", "Oslo"))
    assert st.delete(U, "allergy") == 1
    assert current(st) == {"med": "warfarin", "city": "Oslo"}              # the facts themselves stay
    assert _raws(st) == {"med": "", "city": "Lives in Oslo."}
    assert "penicillin" not in str(st.export(U))


def test_erasure_also_reaches_a_message_that_only_repeated_the_fact(st, say):
    say("Allergic to penicillin.", fact("ADD", "allergy", "Penicillin (rash)"))
    say("Still allergic to penicillin, now on apixaban.",
        fact("DEDUP", "allergy", "Penicillin (rash)"), fact("ADD", "med", "apixaban"))
    st.delete(U, "allergy")
    assert _raws(st) == {"med": ""}


def test_erasure_reaches_retired_rows_and_leaves_unrelated_text(st, say):
    say(BOTH, fact("ADD", "med", "warfarin"), fact("ADD", "allergy", "penicillin"))
    say("Now on apixaban for 30 days.", fact("SUPERSEDE", "med", "apixaban"))
    say("Trial lasts 30 days.", fact("ADD", "trial", "30 days"))
    st.delete(U, "allergy")
    assert [s.raw for s in st.history_rows(U, "med")] == ["", "Now on apixaban for 30 days."]


def test_erasure_drops_the_embedding_built_from_the_sentence_and_the_next_write_restores_it(st, say):
    say(BOTH, fact("ADD", "med", "warfarin"), fact("ADD", "allergy", "penicillin"))
    st.delete(U, "allergy")
    assert st.get_row(U, 1)._emb is None
    say("Lives in Oslo.", fact("ADD", "city", "Oslo"))
    assert st.get_row(U, 1)._emb is not None


def test_erasure_stays_inside_the_space(st, say):
    say(BOTH, fact("ADD", "med", "warfarin"), fact("ADD", "allergy", "penicillin"))
    st.save("other", st.load("other"))
    m = st.load("other")
    m._apply(fact("ADD", "med", "warfarin"), BOTH)
    st.save("other", m)
    st.delete(U, "allergy")
    assert st.load("other").active()[0].raw == BOTH
