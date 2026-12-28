"""How much of write-time reconciliation does a declared schema solve, with a real extractor?

The same messages go to the same engine under four schemas:
  free     nothing declared; the extractor names every subject itself
  names    slots declared by name and description only (no aliases, no lists)
  partial  the full declaration, for half of the attributes (which half rotates by run)
  full     names, descriptions, aliases and which slots are lists

Scored on the stored state, not on a written answer, so retrieval and an answer model play no part:
  stale    an attribute whose active facts include a value that was replaced or removed
  lost     a valid list item that is not active (over-deletion, or never extracted: see `seen`)
  missing  the current value of a single-valued attribute is not active
  names    how many subjects the extractor used for one attribute (1 = no drift)
  rule_ok  per memory, outdated single values that stopped being current when the same-slot rule replaced a
           fact the extractor had not linked
  rule_bad the same, for list items that should have stayed

    python benchmarks/evaluations/schema_live.py                       # dry run: size of the job, no calls
    python benchmarks/evaluations/schema_live.py --live --pilot        # 2 users, 1 run: check cost first
    python benchmarks/evaluations/schema_live.py --live                # 20 users, 5 runs
    python benchmarks/evaluations/schema_live.py --report FILE.jsonl   # replay the logged operations and score them

No API key? benchmarks/scripts/schema_live_local.sh runs it on a local model.
--stalebench runs the second test instead: 200 real facts from StaleBench (100 with several current values),
one memory per subject, with nothing declared, names only, and names all declared as lists.

--claude-code MODEL answers through the Claude Code command line, on your Claude plan and without an API key.
Each call is a fresh session with our prompt as the system prompt, no tools and no settings files.

Provider and model come from the usual env (LLM_PROVIDER, OPENAI_MODEL, …). Each finished user is
appended to the output file with its proposed operations, and a rerun with the same --out skips it.
Limits: the messages are templates written by the system's authors, and a value counts as present when
its name appears in an active fact that does not say it is over ("former", "no longer", "not").
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import random
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))
from vayl.memory import llm_client  # noqa: E402
from vayl.memory import llm_memory as L  # noqa: E402
from vayl.memory.reconcile import Status  # noqa: E402
from vayl.memory.schema import from_dict  # noqa: E402

CONDITIONS = ("free", "names", "partial", "full")

# attribute -> (description, aliases an operator might think of, values, opening lines, change lines).
# The change lines avoid naming the attribute the same way twice, which is what makes names drift.
SINGLE = {
    "primary_database": ("the main database", ["database", "db", "datastore", "main_database"],
        ["PostgreSQL", "MySQL", "MongoDB", "CockroachDB", "MariaDB"],
        ["We run {v} as our main database.", "All our application data lives in {v}."],
        ["The data layer is {v} now.", "We finished migrating our tables to {v}.", "Storage-wise, everything sits in {v} these days."]),
    "cloud_provider": ("where the systems are hosted", ["hosting", "cloud", "cloud_hosting", "infrastructure"],
        ["AWS", "Azure", "DigitalOcean", "Hetzner", "Linode"],
        ["We host on {v}.", "Our servers are on {v}."],
        ["All workloads run on {v} now.", "We completed the move to {v} last week.", "Infrastructure is on {v} as of today."]),
    "team_lead": ("the person leading the team", ["lead", "engineering_lead", "team_leader", "manager"],
        ["Priya", "Marcus", "Ingrid", "Tomas", "Yuki"],
        ["{v} leads our team.", "Our team lead is {v}."],
        ["{v} has taken over the team.", "We all report to {v} now.", "{v} is running the group as of Monday."]),
    "error_monitoring": ("the tool that tracks production errors", ["monitoring", "error_tracking", "error_monitoring_tool"],
        ["Sentry", "Datadog", "Rollbar", "Honeybadger", "Bugsnag"],
        ["We use {v} for error monitoring.", "Crashes are reported to {v}."],
        ["Exceptions go to {v} now.", "We track production errors in {v} these days.", "Alerts about failures come from {v} now."]),
}
MULTI = {
    "supported_language": ("a programming language the product has an SDK for", ["sdk_language", "sdk", "supported_languages", "sdks"],
        ["Kotlin", "Ruby", "Elixir", "Haskell", "Scala"],
        ["We ship an SDK for {v}."], ["There is an SDK for {v} too.", "Developers can also use our {v} SDK.", "We released a client library for {v}."],
        "We no longer ship the {v} SDK."),
    "office": ("a city where the company has an office", ["offices", "office_location", "office_locations", "location"],
        ["Lisbon", "Toronto", "Nairobi", "Osaka", "Denver"],
        ["We have an office in {v}."], ["We also have people in our {v} office.", "Our office in {v} is open.", "There is a {v} office as well."],
        "We closed the {v} office."),
}
ATTRS = [*SINGLE, *MULTI]


def build(user, run):
    """One user's messages, and what should be current afterwards. Seeded, so every schema gets the same."""
    rng = random.Random(f"{run}/{user}")
    tracks, gold = [], {}
    for a, (_d, _al, values, first, later) in SINGLE.items():
        vals, lines = rng.sample(values, 4), rng.sample(later, 3)
        msgs = [rng.choice(first).format(v=vals[0])] + [t.format(v=v) for t, v in zip(lines, vals[1:], strict=True)]
        if a == "error_monitoring":                       # a plan, which must change nothing
            unused = next(v for v in values if v not in vals)
            msgs.append(f"We might look at {unused} for crash reports next year.")
        gold[a] = {"now": [vals[-1]], "gone": vals[:-1] + [v for v in values if v not in vals]}
        tracks.append(msgs)
    for a, (_d, _al, values, first, later, remove) in MULTI.items():
        vals = rng.sample(values, 4)
        out = rng.choice(vals[:3])
        tracks.append([first[0].format(v=vals[0])] + [t.format(v=v) for t, v in zip(rng.sample(later, 3), vals[1:], strict=True)]
                      + [remove.format(v=out)])
        gold[a] = {"now": [v for v in vals if v != out], "gone": [out]}
    msgs = []
    while any(tracks):                                    # random interleaving, order kept inside a track
        msgs.append(rng.choice([t for t in tracks if t]).pop(0))
    return msgs, gold


def declared(cond, run):
    if cond == "free":
        return []
    if cond == "partial":
        return [a for i, a in enumerate(ATTRS) if (i + run) % 2 == 0]
    return ATTRS


# StaleBench relations (Wikidata properties) as slots
RELATIONS = {"P54": ("sports_team", "the team the person plays for"), "P39": ("position_held", "the office or position held"),
             "P69": ("school_attended", "where the person was educated"), "P488": ("chairperson", "who chairs it"),
             "P102": ("political_party", "the party the person belongs to"), "P108": ("employer", "who the person works for"),
             "P6": ("head_of_government", "who heads its government"), "P286": ("head_coach", "who coaches it"),
             "P127": ("owner", "who owns it")}
CONDITIONS_B = ("free", "names", "lists")
_FACTS: list[dict] = []


def facts():
    if not _FACTS:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema_live_stalebench.json"), encoding="utf-8") as f:
            _FACTS.extend(json.load(f)["facts"])
    return _FACTS


def schema_for(cond, run, data="ours"):
    if data == "stalebench":
        return from_dict({"slots": [] if cond == "free" else [
            {"name": n, "description": d, "multi": cond == "lists"} for n, d in RELATIONS.values()]})
    slots = []
    for a in declared(cond, run):
        desc, aliases = (SINGLE.get(a) or MULTI[a])[:2]
        full = cond != "names"
        slots.append({"name": a, "description": desc, "aliases": aliases if full else [], "multi": full and a in MULTI})
    return from_dict({"slots": slots})


def plain(text):
    """Lower case, no accents or punctuation: models store "Stade Rennais F.C." as stade_rennais_fc."""
    text = "".join(c for c in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^\w]|_", " ", re.sub(r"[.'\u2019]", "", text)).split())


def names_value(text, value):
    return f" {plain(value)} " in f" {plain(text)} "


# "tomas_role = former_team_lead" says the value is over, so it does not hold it as current
_OVER = re.compile(r"\b(?:former|formerly|previous|previously|no longer|not|ex|closed|ended|removed|retired)\b")


def tells(s, value):
    """Does this fact assert the value? Without a schema, models often put it in the subject
    ("org_sdk_ruby = shipped"), so both sides count."""
    text = plain(f"{s.subject} {s.value}")
    return names_value(text, value) and not _OVER.search(text)


def score(m, gold):
    rows = {}
    for a, g in gold.items():
        every = g["now"] + g["gone"]
        holding = {v: any(tells(s, v) for s in m.active()) for v in every}
        rows[a] = {"stale": sorted(v for v in g["gone"] if holding[v]),
                   "absent": sorted(v for v in g["now"] if not holding[v]),
                   "seen": sorted(v for v in every if any(tells(s, v) for s in m.statements)),
                   "names": sorted({s.subject for s in m.statements if any(tells(s, v) for v in every)
                                    and s.status is not Status.FLAGGED})}
    return rows


_log = threading.local()


def _record(extract):
    def go(text, active, **kw):
        ops = extract(text, active, **kw)
        _log.ops = json.loads(json.dumps(ops))            # before the engine edits them
        return ops
    return go


def _count_usage(http):
    effort = os.environ.get("SCHEMA_LIVE_REASONING", "")
    def go(req, timeout, *a, **kw):
        if effort:                                        # "none" stops a thinking model from thinking first
            req.data = json.dumps({**json.loads(req.data), "reasoning_effort": effort}).encode()
        data = http(req, timeout, *a, **kw)
        u = data.get("usage") or {}
        _log.tokens[0] += u.get("prompt_tokens") or u.get("input_tokens") or 0
        _log.tokens[1] += u.get("completion_tokens") or u.get("output_tokens") or 0
        _log.model = data.get("model", "")
        return data
    return go


def claude_code(model):
    """A stand-in for the HTTP call that asks `claude -p`. Claude Code adds about 630 tokens of its own to each
    prompt and does not expose the temperature. A failure that outlasts the retries stops the run."""
    empty, over = tempfile.mkdtemp(prefix="schema_live_"), []      # empty folder: no CLAUDE.md to pick up

    def go(req, timeout, *a, **kw):
        system, user = (m["content"] for m in json.loads(req.data)["messages"])
        for wait in (5, 30, 120, None):
            if over:
                raise SystemExit(over[0])
            try:
                p = subprocess.run(["claude", "-p", user, "--model", model, "--system-prompt", system, "--tools", "",
                                    "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
                                    "--output-format", "json"], cwd=empty, stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, timeout=180)
                d = json.loads(p.stdout)
                d = d[-1] if isinstance(d, list) else d
                if not d.get("is_error"):
                    u = d["usage"]
                    seen = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                    return {"model": ",".join(d.get("modelUsage") or {}) or model,
                            "usage": {"prompt_tokens": seen, "completion_tokens": u.get("output_tokens")},
                            "choices": [{"message": {"content": d["result"]}, "finish_reason": "stop"}]}
                why = str(d.get("result"))
            except (subprocess.TimeoutExpired, ValueError) as e:
                why = f"{type(e).__name__}: {e}"
            if wait is None:
                over.append(f"stopped, finished users are kept: {why[:300]}")
                raise SystemExit(over[0])
            time.sleep(wait)
    return go


def one_user(user, run, cond, data="ours"):
    about, extra = {}, {}
    if data == "stalebench":
        f = facts()[user]
        msgs, gold = f["messages"], {"fact": {"now": f["now"], "gone": f["gone"]}}
        about, extra = {"owner": f["subject"]}, {"data": data, "fact": f["id"], "kind": f["kind"], "relation": f["relation"]}
    else:
        msgs, gold = build(user, run)
    m, steps = L.LLMMemory(), []
    _log.tokens, _log.model = [0, 0], ""
    for text in msgs:
        _log.ops, err, results = [], "", []
        try:
            results = m.add(text, **about)
        except Exception as e:                            # logged and scored as is, never silently dropped
            err = f"{type(e).__name__}: {e}"[:200]
        steps.append({"text": text, "ops": _log.ops, "applied": [[a.value, s, v] for a, s, v in results], "error": err})
    return {"user": user, "run": run, "cond": cond, **extra, "declared": declared(cond, run) if not extra else [], "gold": gold, "score": score(m, gold),
            "errors": sum(bool(s["error"]) for s in steps), "tokens": _log.tokens, "model": _log.model,
            "active": [[s.subject, s.value] for s in m.active()], "steps": steps}


def unasked(step):
    """True if this message made the same-slot rule replace a value the extractor had not linked."""
    return len(step["ops"]) == len(step["applied"]) and any(
        act == "SUPERSEDE" and not (str(o.get("action")).upper() == "SUPERSEDE" and o.get("target_id"))
        for o, (act, _s, _v) in zip(step["ops"], step["applied"], strict=True))


def replay(row):
    """Score a logged memory again: the engine applies the logged operations, no model involved. So the
    scorer can be checked, or changed, from the raw log alone."""
    saved, L.llm_extract_classify = L.llm_extract_classify, None
    schema, L.SLOT_SCHEMA = L.SLOT_SCHEMA, schema_for(row["cond"], row["run"], row.get("data", "ours"))
    try:
        m, rule = L.LLMMemory(), {"ok": 0, "bad": 0}

        def held():
            return {(a, v) for a, g in row["gold"].items() for v in g["now"] + g["gone"]
                    if any(tells(s, v) for s in m.active())}
        for step in row["steps"]:
            before = held()
            if not step["error"]:
                L.llm_extract_classify = lambda *a, ops=step["ops"], **k: json.loads(json.dumps(ops))
                m.add(step["text"])
            if unasked(step):
                for a, v in before - held():
                    if a in SINGLE:
                        rule["ok"] += 1               # each update replaces the value before it
                    elif v in row["gold"][a]["now"]:
                        rule["bad"] += 1
                    elif a == "fact":
                        rule["ok"] += 1
    finally:
        L.llm_extract_classify, L.SLOT_SCHEMA = saved, schema
    if [[s.subject, s.value] for s in m.active()] != row["active"]:
        raise SystemExit(f"replay of {row['cond']} user {row['user']} run {row['run']} differs from the log: "
                         "it was made with another version of the engine")
    return {**row, "score": score(m, row["gold"]), "rule": rule}


# ── tables ───────────────────────────────────────────────────────────────────

def measures(rows):
    """Rates over a set of user rows: the unit is an attribute, or a list item for `lost`."""
    n = defaultdict(float)
    for r in rows:
        for a, s in r["score"].items():
            single = a in SINGLE
            n["attrs"] += 1; n["stale"] += bool(s["stale"]); n["names"] += len(s["names"])
            if single:
                n["single"] += 1; n["missing"] += bool(s["absent"])
            else:
                n["items"] += len(r["gold"][a]["now"]); n["lost"] += len(s["absent"])
                n["lost_seen"] += len(set(s["absent"]) & set(s["seen"]))
        n["users"] += 1; n["errors"] += r["errors"]
        n["rule_ok"] += r["rule"]["ok"]; n["rule_bad"] += r["rule"]["bad"]
    return {"stale": n["stale"] / n["attrs"], "missing": n["missing"] / n["single"], "lost": n["lost"] / n["items"],
            "lost_deleted": n["lost_seen"] / n["items"], "names": n["names"] / n["attrs"],
            "rule_ok": n["rule_ok"] / n["users"], "rule_bad": n["rule_bad"] / n["users"], "errors": n["errors"]}


def diff(rows, a, b, measure, boots=2000):
    """measure(a) - measure(b) with a 95% interval, resampling whole memories (paired by user and run)."""
    pair = defaultdict(dict)
    for r in rows:
        pair[r["user"], r["run"]][r["cond"]] = r
    both = [p for p in pair.values() if a in p and b in p]
    def d(ps):
        return measure([p[a] for p in ps]) - measure([p[b] for p in ps])
    rng = random.Random(0)
    ds = sorted(d(rng.choices(both, k=len(both))) for _ in range(boots))
    return f"{a} - {b}: {d(both):+.3f} [{ds[int(.025 * boots)]:+.3f},{ds[int(.975 * boots)]:+.3f}]  ({len(both)} pairs)"


def share(rows, side, key):
    """Of the values that are current ("now") or ended ("gone"), the share lost, or still active."""
    return sum(len(r["score"]["fact"][key]) for r in rows) / max(1, sum(len(r["gold"]["fact"][side]) for r in rows))


def report_b(rows, boots=2000):
    def lost(rs):
        return share(rs, "now", "absent")
    def kept(rs):
        return share(rs, "gone", "stale")
    for kind in ("several", "one"):
        mine = [r for r in rows if r["kind"] == kind]
        print(f"\nfacts with {kind} current value(s)")
        for cond in CONDITIONS_B:
            rs = [r for r in mine if r["cond"] == cond]
            if rs:
                print(f"  {cond:6} n={len(rs):3}  current values lost {lost(rs):.3f}   ended values still active {kept(rs):.3f}   "
                      f"rule ok/bad per fact {sum(r['rule']['ok'] for r in rs) / len(rs):.2f}/{sum(r['rule']['bad'] for r in rs) / len(rs):.2f}"
                      f"   errors {sum(r['errors'] for r in rs)}")
        if {r["cond"] for r in mine} == set(CONDITIONS_B):
            print("  lost   ", diff(mine, "names", "free", lost, boots), "|", diff(mine, "names", "lists", lost, boots))
            print("  ended  ", diff(mine, "lists", "names", kept, boots))


def report(rows, boots=2000):
    if rows and rows[0].get("data") == "stalebench":
        return report_b(rows, boots)
    keys = ("stale", "missing", "lost", "names", "rule_ok", "rule_bad")
    print(f"{'schema':9}{'runs':>5}  " + "".join(f"{k + ' mean±sd [95% CI]':>34}" for k in keys) + f"{'errors':>8}")
    for cond in CONDITIONS:
        mine = [r for r in rows if r["cond"] == cond]
        if not mine:
            continue
        by_run = defaultdict(list)
        for r in mine:
            by_run[r["run"]].append(r)
        per_run = [measures(v) for v in by_run.values()]
        # users are resampled whole, since the attributes of one memory share a prompt
        rng = random.Random(0)
        draws = [measures(rng.choices(mine, k=len(mine))) for _ in range(boots)]
        cells = []
        for k in keys:
            xs, ds = [p[k] for p in per_run], sorted(d[k] for d in draws)
            sd = statistics.stdev(xs) if len(xs) > 1 else float("nan")
            cells.append(f"{statistics.mean(xs):.3f}±{sd:.3f} [{ds[int(.025 * boots)]:.3f},{ds[int(.975 * boots)]:.3f}]")
        print(f"{cond:9}{len(per_run):>5}  " + "".join(f"{c:>34}" for c in cells) + f"{measures(mine)['errors']:>8.0f}")
    part = [r for r in rows if r["cond"] == "partial"]
    if part:
        for label, keep in (("declared", True), ("undeclared", False)):
            sub = [{**r, "score": {a: s for a, s in r["score"].items() if (a in r["declared"]) is keep}} for r in part]
            stale = [bool(s["stale"]) for r in sub for s in r["score"].values()]
            print(f"partial, {label} attributes: stale {sum(stale)}/{len(stale)}")
    have = {r["cond"] for r in rows}
    for a, b in (("names", "free"), ("full", "names"), ("full", "free")):
        if {a, b} <= have:
            print("list items lost,", diff(rows, a, b, lambda rs: measures(rs)["lost"], boots))
    print("tokens in/out:", sum(r["tokens"][0] for r in rows), "/", sum(r["tokens"][1] for r in rows))


def environment():
    def sh(*c):
        return subprocess.run(c, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    provider = llm_client._provider()
    return {"meta": True, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "commit": sh("git", "rev-parse", "HEAD") or os.environ.get("VAYL_COMMIT", ""),   # a zip has no git
            "src_modified": bool(sh("git", "status", "--porcelain", "src", "benchmarks/evaluations/schema_live.py")),
            "script_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
            "prompt_sha256": hashlib.sha256(L.SYS.encode()).hexdigest(), "provider": provider,
            "model": os.environ.get({"anthropic": "ANTHROPIC_MODEL", "groq": "GROQ_MODEL", "openai": "OPENAI_MODEL"}[provider], "(default)"),
            "settings": {k: v for k, v in os.environ.items() if k.startswith(("SCHEMA_LIVE_", "VAYL_", "OPENAI_", "ANTHROPIC_", "GROQ_", "LLM_"))
                         and not re.search("KEY|TOKEN|SECRET|LICENSE|URL", k)},
            "python": platform.python_version(), "platform": platform.platform(),
            "packages": {d.metadata["Name"]: d.version for d in importlib.metadata.distributions()}}


def run_all(out, users, runs, conds, workers, data="ours", first=0):
    done = set()
    if os.path.exists(out):
        done = {(r["user"], r["run"], r["cond"]) for r in map(json.loads, open(out)) if "user" in r}
    # extra model passes would differ between schemas; this measures extraction plus rules only
    L._VERDICT, L._ESCALATE, L._DEDUP_PREFILTER = False, "", False
    extract, http = L.llm_extract_classify, llm_client._http_json
    L.llm_extract_classify, llm_client._http_json = _record(extract), _count_usage(http)
    try:
        with open(out, "a") as f:
            f.write(json.dumps(environment()) + "\n"); f.flush()
            held = []       # memories where every call failed: one is bad luck, three in a row is a bad setup
            for run in range(first, first + runs):
                for cond in conds:                        # the schema is module-wide: one at a time
                    L.SLOT_SCHEMA = schema_for(cond, run, data)
                    todo = [u for u in range(users) if (u, run, cond) not in done]
                    with ThreadPoolExecutor(workers) as ex:
                        for row in ex.map(lambda u: one_user(u, run, cond, data), todo):  # noqa: B023 (consumed in the loop)
                            held.append(row)
                            if row["errors"] == len(row["steps"]):
                                if len(held) == 3:           # bad key, no credit, wrong model: not a result
                                    ex.shutdown(wait=False, cancel_futures=True)
                                    raise SystemExit(f"stopped: every call failed for three users in a row "
                                                     f"({row['steps'][0]['error']}). Fix it and rerun; finished users are kept in {out}")
                                continue
                            f.writelines(json.dumps(r) + "\n" for r in held); f.flush(); held = []
                    print(f"run {run} {cond}: {len(todo)} users", file=sys.stderr)
            f.writelines(json.dumps(r) + "\n" for r in held)
    finally:
        L.llm_extract_classify, llm_client._http_json = extract, http
        L.SLOT_SCHEMA = from_dict({"slots": []})
    return [replay(r) for r in map(json.loads, open(out)) if "user" in r]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--live", action="store_true", help="call the model (costs money)")
    p.add_argument("--pilot", action="store_true", help="2 users, 1 run")
    p.add_argument("--users", type=int, default=20)
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--conditions", default="")
    p.add_argument("--stalebench", action="store_true", help="the StaleBench facts instead of our conversations")
    p.add_argument("--out", default="")
    p.add_argument("--report", default="")
    p.add_argument("--claude-code", metavar="MODEL", default="", help="answer with the claude command line")
    a = p.parse_args()
    if a.report:
        L._VERDICT, L._ESCALATE, L._DEDUP_PREFILTER = False, "", False      # as in the run
        return report([replay(r) for r in map(json.loads, open(a.report)) if "user" in r])
    users, runs = (2, 1) if a.pilot else (a.users, a.runs)
    data = "stalebench" if a.stalebench else "ours"
    known = CONDITIONS_B if a.stalebench else CONDITIONS
    if a.stalebench:
        users, runs = (4 if a.pilot else len(facts())), 1
    conds = a.conditions.split(",") if a.conditions else list(known)
    if set(conds) - set(known):
        p.error(f"--conditions must be from {', '.join(known)}")
    calls = len(conds) * (sum(len(f["messages"]) for f in facts()[:users]) if a.stalebench
                          else sum(len(build(u, r)[0]) for r in range(1, runs + 1) for u in range(users)))
    prompt = len(L.SYS) + statistics.mean(len(schema_for(c, 0, data).prompt_fragment()) for c in conds) + 1200
    print(f"{users} users x {runs} runs x {len(conds)} schemas = {calls} extraction calls, "
          f"roughly {calls * prompt / 4 / 1e6:.1f}M input tokens (4 characters a token). Retries add to this.")
    if not a.live:
        return print("Dry run: nothing was called. Add --live --pilot to measure the real cost on a small sample.")
    if a.claude_code:
        version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
        os.environ.update(LLM_PROVIDER="openai", OPENAI_API_KEY="unused", OPENAI_MODEL=a.claude_code,
                          SCHEMA_LIVE_CLAUDE_CODE=version)
        llm_client._http_json = claude_code(a.claude_code)
    out = a.out or os.path.join(ROOT, "benchmarks", "results", f"schema_live-{'pilot' if a.pilot else 'full'}{'-stalebench' if a.stalebench else ''}.jsonl")
    # run 0 is the pilots' conversations; results use new ones
    report(run_all(out, users, runs, conds, a.workers, data, first=0 if a.pilot or a.stalebench else 1))
    print("raw log:", out)


if __name__ == "__main__":
    main()
