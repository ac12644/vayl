"""The zero-setup `vayl-demo` must always tell the clean reconciliation story in offline mode —
no model, no network — so a first-time user's 30-second impression can't break."""
import sys

import pytest

from vayl import demo


@pytest.fixture(autouse=True)
def _no_local_llm(monkeypatch):
    # the offline demo ends by probing for a local LLM; pin the answer so the test never touches the network
    monkeypatch.setattr(demo, "_llm_reachable", lambda timeout=1.0: False)


def test_demo_suggests_live_mode_only_when_a_local_llm_is_reachable(monkeypatch, capsys):
    demo.run(live=False)
    assert "--live" not in capsys.readouterr().out
    monkeypatch.setattr(demo, "_llm_reachable", lambda timeout=1.0: True)
    demo.run(live=False)
    assert "vayl-demo --live" in capsys.readouterr().out


def test_demo_offline_reconciles_and_keeps_history(capsys):
    demo.run(live=False)
    out = capsys.readouterr().out
    # current truth is the superseding value, not the stale one
    assert "Paris" in out
    # the old value and the removal are both preserved as history
    assert "Berlin" in out
    assert "SUPERSEDED" in out
    assert "retracted" in out.lower()
    assert "getting-started/quickstart" in out
    assert "pip install vayl-mcp" not in out


def test_demo_main_offline_flag(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["vayl-demo", "--offline"])
    demo.main()
    assert "reconciling memory" in capsys.readouterr().out.lower()


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_demo_help_does_not_run(flag, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(demo, "run", lambda **kw: calls.append(kw))
    monkeypatch.setattr(sys, "argv", ["vayl-demo", flag])
    with pytest.raises(SystemExit) as exc:
        demo.main()
    assert exc.value.code == 0
    assert calls == []
    out = capsys.readouterr().out
    assert "--live" in out and "--offline" in out


@pytest.mark.parametrize("args", [["--unknown"], ["--liv"], ["--live", "--offline"]])
def test_demo_invalid_args_do_not_run(args, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(demo, "run", lambda **kw: calls.append(kw))
    monkeypatch.setattr(sys, "argv", ["vayl-demo", *args])
    with pytest.raises(SystemExit) as exc:
        demo.main()
    assert exc.value.code == 2
    assert calls == []
    assert "error" in capsys.readouterr().err


@pytest.mark.parametrize("args,live", [([], None), (["--offline"], False), (["--live"], True)])
def test_demo_modes_preserved(args, live, monkeypatch):
    calls = []
    monkeypatch.setattr(demo, "run", lambda **kw: calls.append(kw["live"]))
    monkeypatch.setattr(sys, "argv", ["vayl-demo", *args])
    demo.main()
    assert calls == [live]


def test_demo_version_does_not_run(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(demo, "run", lambda **kw: calls.append(kw))
    with pytest.raises(SystemExit) as exc:
        demo.main(["--version"])
    assert exc.value.code == 0
    assert calls == []
    assert f"vayl-demo {demo.__version__}" in capsys.readouterr().out
