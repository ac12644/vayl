"""Several processes on one SQLite file: two MCP clients sharing a VAYL_DB. The space lock has to hold
across them, or ids collide and the audit chain forks."""
import os
import subprocess
import sys
import textwrap
import time

import pytest

pytest.importorskip("fcntl")
from vayl.security.audit import Audit  # noqa: E402
from vayl.storage.db import Database  # noqa: E402
from vayl.storage.store import Store  # noqa: E402


def _spawn(code, *args):
    # default settings, whatever other tests in this run have put in the environment
    env = {k: v for k, v in os.environ.items() if not k.startswith("VAYL_")}
    return subprocess.Popen([sys.executable, "-c", textwrap.dedent(code), *map(str, args)],
                            stdout=subprocess.PIPE, text=True, env={**env, "VAYL_ENCRYPT": "off"})


WRITER = """
    import sys, time
    from vayl.security.audit import Audit
    from vayl.storage import store as S
    S._embed = lambda ts: [[0.1, 0.2] for _ in ts]
    path, n = sys.argv[1:]
    st = S.Store(path); audit = Audit(st.db)
    print("ready", flush=True)
    for i in range(20):
        with st.db.space_lock("u"):
            m = st.load("u")
            m._apply({"action": "ADD", "subject": f"p{n}_{i}", "value": "v", "confidence": .95}, "t")
            time.sleep(0.002)                 # widen the load -> save window
            st.save("u", m)
        audit.record("remember", "u")
"""

HOLDER = """
    import sys, time
    from vayl.storage.db import Database
    with Database(sys.argv[1]).space_lock("a"):
        print("held", flush=True); time.sleep(30)
"""


def test_two_processes_never_share_an_id_or_fork_the_audit_chain(tmp_path, monkeypatch):
    monkeypatch.setenv("VAYL_ENCRYPT", "off")
    path = str(tmp_path / "vayl.db")
    st = Store(path)
    procs = [_spawn(WRITER, path, n) for n in range(2)]
    assert [p.wait(60) for p in procs] == [0, 0]
    assert st.db.execute("SELECT COUNT(*), COUNT(DISTINCT id) FROM statements").fetchone() == (40, 40)
    report = Audit(st.db).verify_chain()
    assert report["ok"] and report["verified"] == 40


def test_a_held_space_does_not_block_another_and_a_dead_holder_lets_go(tmp_path):
    path = str(tmp_path / "vayl.db")
    db = Database(path)
    holder = _spawn(HOLDER, path)
    try:
        assert holder.stdout.readline().strip() == "held"
        t0 = time.monotonic()
        with db.space_lock("b"):              # another space, while "a" waits on a slow model call
            db.execute("CREATE TABLE t(x)"); db.commit()
        assert time.monotonic() - t0 < 2
    finally:
        holder.kill(); holder.wait()
    with db.space_lock("a"):                  # the OS released the dead process's lock
        pass


def test_nested_space_and_audit_locks_never_deadlock(tmp_path):
    """confirm_change records its audit entry while holding the space lock."""
    db = Database(str(tmp_path / "vayl.db"))
    audit = Audit(db)
    for i in range(600):                      # more keys than lock files, so every bucket is used
        with db.space_lock(f"space-{i}"):
            if i % 10 == 0:
                audit.record("x")
    assert audit.verify_chain()["ok"]
