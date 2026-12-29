"""Plain contradictions, schemas that do not say what is a list, and an owner's name in front of a slot."""
import json
import logging

import pytest

from vayl.memory import llm_memory as L
from vayl.memory.reconcile import Status
from vayl.memory.schema import from_dict, load


def flag(subject, value, target=None, **kw):
    return {"action": "FLAG", "subject": subject, "value": value, "confidence": 0.9, "time_ref": "current", "target_id": target, **kw}


@pytest.fixture
def say(monkeypatch):
    m = L.LLMMemory()

    def go(text, op, owner="", source=""):
        monkeypatch.setattr(L, "llm_extract_classify", lambda *a, **k: [dict(op)])
        m.add(text, owner=owner, source=source)
        return sorted((s.subject, s.value) for s in m.active())
    go.m = m
    monkeypatch.setattr(L, "SLOT_SCHEMA", from_dict({"slots": []}))
    monkeypatch.setattr(L, "_CONTRADICTION", "newest")
    go("The coach is Ann.", {**flag("coach", "Ann"), "action": "ADD"})
    return go


def test_a_plain_contradiction_replaces_and_keeps_history(say):
    assert say("The coach is Bo.", flag("coach", "Bo")) == [("coach", "Bo")]
    assert [s.value for s in say.m.statements if s.status is Status.SUPERSEDED] == ["Ann"]


def test_the_same_fact_under_another_name_is_replaced_through_the_flags_target(say):
    assert say("Bo runs the bench.", flag("head_coach", "Bo", target=say.m.active()[0].id)) == [("head_coach", "Bo")]


@pytest.mark.parametrize("text, change", [
    ("The coach might be Bo.", {}), ("Someone said the coach is Bo.", {}), ("Apparently the coach is Bo.", {}),
    ("The coach is Bo.", {"confidence": 0.6}), ("The coach will be Bo.", {"time_ref": "future"}),
    ("Bo came to practice.", {"kind": "event"}), ("The coach is Bo.", {"action": "PONDER"})])
def test_anything_less_than_a_firm_statement_still_waits(say, text, change):
    assert ("coach", "Ann") in say(text, {**flag("coach", "Bo"), **change})


def test_pasted_text_and_the_hold_setting_still_wait(say, monkeypatch):
    assert say("The coach is Bo.", flag("coach", "Bo"), source="pasted") == [("coach", "Ann")]
    monkeypatch.setattr(L, "_CONTRADICTION", "hold")
    assert say("The coach is Bo.", flag("coach", "Bo")) == [("coach", "Ann")]


@pytest.mark.parametrize("slot", [{"category": "critical"}, {"confirm": True}, {"confirm": "auto"}, {"confirm": "removal"}])
def test_gated_and_critical_slots_are_never_overwritten_by_a_flag(say, monkeypatch, slot):
    monkeypatch.setattr(L, "SLOT_SCHEMA", from_dict({"slots": [{"name": "coach", "multi": False, **slot}]}))
    assert say("The coach is Bo.", flag("coach", "Bo")) == [("coach", "Ann")]
    assert ("coach", "Ann") in say("Bo runs the bench.", flag("bench_boss", "Bo", target=say.m.active()[0].id))


def test_a_flag_on_a_list_joins_it(say, monkeypatch):
    monkeypatch.setattr(L, "SLOT_SCHEMA", from_dict({"slots": [{"name": "coach", "multi": True}]}))
    assert say("The coach is Bo.", flag("coach", "Bo")) == [("coach", "Ann"), ("coach", "Bo")]


def test_only_the_owners_own_name_is_dropped_from_a_declared_slot():
    s = from_dict({"slots": [{"name": "sports_team", "multi": True}, {"name": "kyc_status", "confirm": True}]})
    for name in ("mohamed_salah_sports_team", "salah_sports_team", "Salah Mohamed sports team"):
        assert s.resolve_owned(name, "Mohamed Salah").name == "sports_team"
    assert s.resolve_owned("sjogran_sports_team", "Therese Sjögran").name == "sports_team"
    assert not s.resolve_owned("omar_salah_sports_team", "Mohamed Salah")      # his brother
    assert not s.resolve_owned("youth_sports_team", "Mohamed Salah") and not s.resolve_owned("salah_sports_team", "")
    assert not s.resolve_owned("salah_kyc_status", "Mohamed Salah")            # gated: goes to a person instead


def test_a_slot_that_does_not_say_list_or_not_is_reported(tmp_path, caplog):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"slots": [{"name": "office"}, {"name": "plan", "multi": False}, {"name": "sdk", "multi": True}]}))
    with caplog.at_level(logging.WARNING):
        assert len(load(str(f))) == 3
    assert "office" in caplog.text and "plan" not in caplog.text and "sdk" not in caplog.text
