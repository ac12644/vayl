"""Automatic mode: nothing waits for a person unless the deployment chose review, and no caller can step
around the checks that replace the person. Offline, through the real tools and a real Store."""
import logging
import os
import tempfile
import time
import uuid

import pytest

os.environ.setdefault("VAYL_DB", os.path.join(tempfile.mkdtemp(), "vayl.db"))
from vayl.api import mcp_server as s  # noqa: E402
from vayl.auth.auth import Principal, Role  # noqa: E402
from vayl.memory import llm_memory  # noqa: E402
from vayl.memory.schema import load  # noqa: E402
from vayl.storage import store as store_mod  # noqa: E402

CODE = "code_status"


@pytest.fixture(autouse=True)
def clinical(monkeypatch):
    monkeypatch.setattr(llm_memory, "SLOT_SCHEMA", load("preset:clinical"))
    monkeypatch.setattr(llm_memory, "_CONFIRM_MODE", "")
    monkeypatch.setattr(store_mod, "_embed", lambda ts: [[0.1, 0.2] for _ in ts])


@pytest.fixture
def uid():
    return f"u_{uuid.uuid4().hex[:8]}"


@pytest.fixture
def agent():
    token = s.set_principal(Principal("a", "bot", [Role.AGENT]))
    yield
    s.reset_principal(token)


@pytest.fixture
def say(monkeypatch, uid):
    def go(text, action, subject, value, **kw):
        monkeypatch.setattr(llm_memory, "llm_extract_classify", lambda t, a: [
            {"action": action, "subject": subject, "value": value, "scope": "global", "confidence": 0.95,
             "time_ref": "current"}])
        return s.remember(text, user_id=uid, **kw)
    return go


def _judge(monkeypatch, *values):
    monkeypatch.setattr(llm_memory, "_ESCALATE", "stub")
    monkeypatch.setattr(llm_memory, "_call_anthropic",
                        lambda *a, **k: {"fields": [{"field": CODE, "values": list(values)}]})


def _now(uid):
    return [x.value for x in s._store.load(uid).active()]


def _age(uid, days):
    s._store.db.execute("UPDATE statements SET created_at=created_at-? WHERE user_id=?", (days * 86400, uid))
    s._store.db.commit()


def test_an_uncertain_change_is_decided_by_the_second_model(uid, say, monkeypatch):
    say("Full code.", "ADD", CODE, "Full code")
    _judge(monkeypatch, "Full code")
    out = say("She would like to be DNR.", "SUPERSEDE", CODE, "DNR")
    assert _now(uid) == ["Full code"] and "Nobody needs to act" in out
    _judge(monkeypatch, "DNR")
    say("Maybe obvious, but the DNR order was signed.", "SUPERSEDE", CODE, "DNR")
    assert _now(uid) == ["DNR"] and "No changes" in s.pending_changes(user_id=uid)


@pytest.mark.parametrize("text, hedged", [
    ("She may want DNR.", True), ("Patient may be DNR.", True), ("He wants to be DNR.", True),
    ("DNR order signed on May 5.", False), ("dnr order signed on may 5.", False), ("Patient is DNR.", False)])
def test_a_possibility_or_a_wish_is_not_a_change(uid, say, text, hedged):
    say("Full code.", "ADD", CODE, "Full code")
    say(text, "SUPERSEDE", CODE, "DNR")
    assert _now(uid) == (["Full code"] if hedged else ["DNR"])


def test_an_undecided_proposal_expires_and_stops_blocking(uid, say):
    say("Full code.", "ADD", CODE, "Full code")
    say("She may want DNR.", "SUPERSEDE", CODE, "DNR")
    assert "BLOCKED" in s.check_before_act(CODE, user_id=uid)
    _age(uid, 15)
    assert "SAFE" in s.check_before_act(CODE, user_id=uid)
    assert "No changes" in s.pending_changes(user_id=uid)
    say("BP 120/80.", "ADD", "blood_pressure", "120/80")                  # the next write closes the row
    row = next(r for r in s._store.history_rows(uid, CODE) if r.value == "DNR")
    assert row.status.value == "HISTORICAL" and row.metadata["resolved"] == "expired"


def test_review_waits_for_a_person_and_the_second_model_does_not_decide(uid, say, monkeypatch):
    monkeypatch.setattr(llm_memory, "_CONFIRM_MODE", "review")
    say("Full code.", "ADD", CODE, "Full code")
    _judge(monkeypatch, "DNR")
    out = say("Patient is now DNR.", "SUPERSEDE", CODE, "DNR")
    assert _now(uid) == ["Full code"] and "Nobody needs to act" not in out
    _age(uid, 400)
    assert "1 change(s)" in s.pending_changes(user_id=uid)


def test_an_agent_cannot_edit_a_gated_slot_directly(uid, say, agent):
    say("Full code.", "ADD", CODE, "Full code")
    say("Team lead is Dr. Ode.", "ADD", "care_team_lead", "Dr. Ode")
    assert s.update_memory(1, "DNR", user_id=uid).startswith("Access denied")
    assert s.update_memory(2, "Dr. Ito", user_id=uid).startswith("Updated")
    assert _now(uid) == ["Full code", "Dr. Ito"]


def test_nobody_can_edit_a_proposal_into_a_second_current_value(uid, say):
    say("Full code.", "ADD", CODE, "Full code")
    say("She may want DNR.", "SUPERSEDE", CODE, "DNR")
    assert "not a current fact" in s.update_memory(2, "DNR", user_id=uid)       # even the local admin
    assert _now(uid) == ["Full code"] and "1 change(s)" in s.pending_changes(user_id=uid)


@pytest.mark.parametrize("key", ["pending", "why", "group", "kind", "auto_applied"])
def test_a_caller_cannot_set_engine_metadata(uid, say, key):
    assert say("Full code.", "ADD", CODE, "Full code", metadata={key: None}).startswith("Nothing stored")
    assert _now(uid) == []


def test_a_caller_cannot_untag_a_critical_fact(uid, say):
    say("Allergic to penicillin.", "ADD", "allergy", "penicillin", metadata={"category": "misc", "ward": "4B"})
    (a,) = s._store.load(uid).active()
    assert a.metadata["category"] == "critical" and a.metadata["ward"] == "4B"


def test_startup_warns_when_nothing_checks_automatic_changes(monkeypatch, caplog):
    monkeypatch.setattr(s, "configure_logging", lambda: None)
    for judge, mode, warns in (("", "", True), ("stub", "", False), ("", "review", False)):
        monkeypatch.setattr(llm_memory, "_ESCALATE", judge)
        monkeypatch.setattr(llm_memory, "_CONFIRM_MODE", mode)
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            s.startup()
        assert ("second-model check" in caplog.text) is warns


def test_a_fresh_proposal_is_not_expired_before_it_is_saved():
    m = llm_memory.LLMMemory()
    m._apply({"action": "ADD", "subject": CODE, "value": "Full code", "confidence": 0.95}, "x")
    m._apply({"action": "SUPERSEDE", "subject": CODE, "value": "DNR", "confidence": 0.95}, "may be DNR")
    assert m.pending() and not m.check(CODE, now=time.time())["ok"]
