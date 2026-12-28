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
